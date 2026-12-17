"""Learning & Evolution Views gate API (issue #109). Reads use read key;
mutations execute. Retrieval data remains on existing execution
learning/evolution endpoints through the API Client."""
from __future__ import annotations
from fastapi import APIRouter,Depends
from pydantic import BaseModel
from src.api.auth import require_execute_scope,verify_api_key
from src.api.dependencies import get_ui_learning_evolution_platform
from src.api.rate_limit import check_rate_limit
from src.ui_learning_evolution.platform import UiLearningEvolutionPlatform
from src.ui_learning_evolution.reports import catalog_report,summary_report
router=APIRouter();_READ=[Depends(verify_api_key),Depends(check_rate_limit)];_WRITE=[Depends(require_execute_scope),Depends(check_rate_limit)]
class Payload(BaseModel):payload:dict|None=None
@router.get("/api/v1/ui-memory-knowledge/summary",dependencies=_READ)
def summary(platform:UiLearningEvolutionPlatform=Depends(get_ui_learning_evolution_platform)):return summary_report(platform)
@router.get("/api/v1/ui-memory-knowledge/catalog",dependencies=_READ)
def catalog():return catalog_report()
@router.post("/api/v1/ui-memory-knowledge/declarations",dependencies=_WRITE)
def declare(body:Payload,platform:UiLearningEvolutionPlatform=Depends(get_ui_learning_evolution_platform)):return {"gate":platform.declare(body.payload or {})}
