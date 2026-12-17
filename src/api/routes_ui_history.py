"""Execution History gate API (issue #110). Reads use read key;
mutations execute. History data remains on the API Client list
contract when the backend publishes it."""
from __future__ import annotations
from fastapi import APIRouter,Depends
from pydantic import BaseModel
from src.api.auth import require_execute_scope,verify_api_key
from src.api.dependencies import get_ui_history_platform
from src.api.rate_limit import check_rate_limit
from src.ui_history.platform import UiHistoryPlatform
from src.ui_history.reports import catalog_report,summary_report
router=APIRouter();_READ=[Depends(verify_api_key),Depends(check_rate_limit)];_WRITE=[Depends(require_execute_scope),Depends(check_rate_limit)]
class Payload(BaseModel):payload:dict|None=None
@router.get("/api/v1/ui-history/summary",dependencies=_READ)
def summary(platform:UiHistoryPlatform=Depends(get_ui_history_platform)):return summary_report(platform)
@router.get("/api/v1/ui-history/catalog",dependencies=_READ)
def catalog():return catalog_report()
@router.post("/api/v1/ui-history/declarations",dependencies=_WRITE)
def declare(body:Payload,platform:UiHistoryPlatform=Depends(get_ui_history_platform)):return {"gate":platform.declare(body.payload or {})}
