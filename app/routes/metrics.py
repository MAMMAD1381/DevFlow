from fastapi import APIRouter, Depends
from fastapi.responses import Response

from app.database import sync_pool_metrics
from app.deps.metrics import verify_metrics_token
from app.metrics import metrics_output

router = APIRouter(tags=["metrics"])


@router.get("/metrics", dependencies=[Depends(verify_metrics_token)])
async def metrics():
    sync_pool_metrics()
    return Response(
        content=metrics_output(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
