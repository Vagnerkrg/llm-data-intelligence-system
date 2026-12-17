"""Memory & Knowledge Views gate API (issue #108). Reads use read key;
mutations execute. Retrieval data remains on existing execution
memory/knowledge endpoints through the API Client."""
from __future__ import annotations
from fastapi import APIRouter,Depends
from pydantic import BaseModel
from src.api.auth import require_execute_scope,verify_api_key
from src.api.dependencies import get_ui_memory_knowledge_platform
from src.api.rate_limit import check_rate_limit
from src.ui_memory_knowledge.platform import UiMemoryKnowledgePlatform
from src.ui_memory_knowledge.reports import catalog_report,summary_report
router=APIRouter();_READ=[Depends(verify_api_key),Depends(check_rate_limit)];_WRITE=[Depends(require_execute_scope),Depends(check_rate_limit)]
class Payload(BaseModel):payload:dict|None=None
@router.get("/api/v1/ui-memory-knowledge/summary",dependencies=_READ)
def summary(platform:UiMemoryKnowledgePlatform=Depends(get_ui_memory_knowledge_platform)):return summary_report(platform)
@router.get("/api/v1/ui-memory-knowledge/catalog",dependencies=_READ)
def catalog():return catalog_report()
@router.post("/api/v1/ui-memory-knowledge/declarations",dependencies=_WRITE)
def declare(body:Payload,platform:UiMemoryKnowledgePlatform=Depends(get_ui_memory_knowledge_platform)):return {"gate":platform.declare(body.payload or {})}
