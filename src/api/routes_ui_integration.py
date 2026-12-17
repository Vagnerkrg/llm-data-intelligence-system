"""UI Integration gate API (issue #112). Reads use read key;
mutations execute. The test suite itself runs offline under Node."""
from __future__ import annotations
from fastapi import APIRouter,Depends
from pydantic import BaseModel
from src.api.auth import require_execute_scope,verify_api_key
from src.api.dependencies import get_ui_integration_platform
from src.api.rate_limit import check_rate_limit
from src.ui_integration.platform import UiIntegrationPlatform
from src.ui_integration.reports import catalog_report,summary_report
router=APIRouter();_READ=[Depends(verify_api_key),Depends(check_rate_limit)];_WRITE=[Depends(require_execute_scope),Depends(check_rate_limit)]
class Payload(BaseModel):payload:dict|None=None
@router.get("/api/v1/ui-integration/summary",dependencies=_READ)
def summary(platform:UiIntegrationPlatform=Depends(get_ui_integration_platform)):return summary_report(platform)
@router.get("/api/v1/ui-integration/catalog",dependencies=_READ)
def catalog():return catalog_report()
@router.post("/api/v1/ui-integration/declarations",dependencies=_WRITE)
def declare(body:Payload,platform:UiIntegrationPlatform=Depends(get_ui_integration_platform)):return {"gate":platform.declare(body.payload or {})}
