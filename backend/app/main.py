from fastapi import FastAPI

from app.api.router import api_router
from app.config import get_settings

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
)

app.include_router(api_router)


@app.get("/api/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Confirm that the API is responding."""
    return {"status": "ok"}


from anyio.to_thread import current_default_thread_limiter

@app.get("/api/debug/thread-pool")
async def debug_thread_pool():
    """Report the API thread-pool capacity, busy slots, and waiting calls."""
    stats = current_default_thread_limiter().statistics()
    return {
        "busy": stats.borrowed_tokens,
        "capacity": stats.total_tokens,
        "waiting": stats.tasks_waiting,
    }