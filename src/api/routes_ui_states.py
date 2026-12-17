"""UI States gate API (issue #111). Reads use read key; mutations
execute. State rendering stays in the frontend layer."""
from __future__ import annotations
from fastapi import APIRouter,Depends
from pydantic import BaseModel
from src.api.auth import require_execute_scope,verify_api_key
from src.api.dependencies import get_ui_states_platform
from src.api.rate_limit import check_rate_limit
from src.ui_states.platform import UiStatesPlatform
from src.ui_states.reports import catalog_report,summary_report
router=APIRouter();_READ=[Depends(verify_api_key),Depends(check_rate_limit)];_WRITE=[Depends(require_execute_scope),Depends(check_rate_limit)]
class Payload(BaseModel):payload:dict|None=None
@router.get("/api/v1/ui-states/summary",dependencies=_READ)
def summary(platform:UiStatesPlatform=Depends(get_ui_states_platform)):return summary_report(platform)
@router.get("/api/v1/ui-states/catalog",dependencies=_READ)
def catalog():return catalog_report()
@router.post("/api/v1/ui-states/declarations",dependencies=_WRITE)
def declare(body:Payload,platform:UiStatesPlatform=Depends(get_ui_states_platform)):return {"gate":platform.declare(body.payload or {})}
