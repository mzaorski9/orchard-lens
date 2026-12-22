from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from kombu.exceptions import OperationalError as BrokerOperationalError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_database_session
from app.schemas.search import BatchSearchResponse, ParsedSearchQuery, ParseSearchRequest
from app.services.batch_service import BatchNotFoundError, get_batch
from app.services.color_analysis import (
    ColorAnalysisFailedError,
    release_color_reservation,
    reserve_color_analysis,
)
from app.services.image_service import search_batch_images_by_count
from app.services.search_service import (
    SearchNotConfiguredError,
    SearchProviderError,
    parse_search_query,
)
from app.services.task_dispatcher import enqueue_color_tasks


router = APIRouter(tags=["search"])


def _parse_search_or_http_error(query: str, settings: Settings) -> ParsedSearchQuery:
    """Parse the user's search and translate provider errors into API responses."""
    try:
        return parse_search_query(query, settings)
    except SearchNotConfiguredError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    except SearchProviderError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(error),
        ) from error


@router.post("/search/parse", response_model=ParsedSearchQuery)
def parse_search_route(
    request: ParseSearchRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ParsedSearchQuery:
    """Return the interpreted search filters for a plain-language query."""
    return _parse_search_or_http_error(request.query, settings)


@router.post("/batches/{batch_id}/search", response_model=BatchSearchResponse)
def search_batch_route(
    batch_id: UUID,
    request: ParseSearchRequest,
    response: Response,
    session: Annotated[Session, Depends(get_database_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    """Parse a new search and return matches or queue the missing color analysis."""

    try:
        # Release the database connection before waiting for Groq.
        with session.begin():
            get_batch(session, batch_id)
    except BatchNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error

    parsed_query = _parse_search_or_http_error(request.query, settings)
    return _search_results(batch_id, parsed_query, response, session, retry_failed=True)


@router.post("/batches/{batch_id}/search/results", response_model=BatchSearchResponse)
def search_batch_results_route(
    batch_id: UUID,
    parsed_query: ParsedSearchQuery,
    response: Response,  # automatic response supplied by FastAPI (to provide status codes)
    session: Annotated[Session, Depends(get_database_session)],
) -> dict[str, object]:
    """Check an existing search using the filters that were already parsed."""

    return _search_results(batch_id, parsed_query, response, session, retry_failed=False)


def _search_results(
    batch_id: UUID,
    parsed_query: ParsedSearchQuery,
    response: Response,
    session: Session,
    *,
    retry_failed: bool,
) -> dict[str, object]:
    """Apply the filters and report whether the results are waiting for CLIP."""
    comparisons = parsed_query.count_filters()
    # ParsedSearchQuery.color_filters as a list because query can contain more than one color condition, 
    # e.g: "green and red apples” means the photo must contain at least one green apple and at least one red apple 
    color_filters = parsed_query.color_filters
    images = None
    reservation = None
    try:
        with session.begin():
            get_batch(session, batch_id)
            if not parsed_query.unsupported_constraints and (comparisons or color_filters):
                # if there is any color filter - call reserve_color_analysis that returns ColorAnalysisReservation obj
                if color_filters: 
                    reservation = reserve_color_analysis(
                        session, batch_id, comparisons, retry_failed=retry_failed,
                    )
                # if no color filters at all - reservation stays None so this part is being executed,
                # and if color detection has finished
                if reservation is None or not reservation.pending:
                    images = search_batch_images_by_count(session, batch_id, comparisons, color_filters)
    except BatchNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error
    except ColorAnalysisFailedError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Color analysis failed for some photos. Run the search again to retry.",
        ) from error

    pending = reservation is not None and reservation.pending

    # if color detection and there are any images to process
    if reservation is not None and reservation.image_ids:
        try:
            enqueue_color_tasks(reservation.image_ids, reservation.token)
        except BrokerOperationalError as error:
            with session.begin():
                release_color_reservation(session, reservation.token)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Could not queue color analysis. Try again when Redis is available.",
            ) from error

    if pending:
        response.status_code = status.HTTP_202_ACCEPTED


    return {
        "batch_id": batch_id,
        **parsed_query.model_dump(exclude={"color_filter"}),
        "color_analysis_pending": pending,
        "image_count": None if images is None else len(images),
        "images": [] if images is None else images,
    }



