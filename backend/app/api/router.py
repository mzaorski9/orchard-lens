from fastapi import APIRouter

from app.api.routes.batches import router as batches_router
from app.api.routes.images import router as images_router
from app.api.routes.search import router as search_router


api_router = APIRouter(prefix="/api")

api_router.include_router(batches_router)
api_router.include_router(images_router)
api_router.include_router(search_router)
