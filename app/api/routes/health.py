"""
Health check route.
GET /health → {"status": "ok"}

Equivalent to Express:
    router.get('/health', (req, res) => res.json({ status: 'ok' }))
"""
from fastapi import APIRouter

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check():
    return {"status": "ok", "service": "AI News Aggregator"}

