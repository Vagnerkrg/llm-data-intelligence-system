"""Image lifecycle API (issue #124). Integration pending: register
router in app.py and add get_image_lifecycle_platform to
dependencies.py. Declared policy only; no registry is contacted."""
from __future__ import annotations
from fastapi import APIRouter,Depends
from pydantic import BaseModel
from src.api.auth import require_execute_scope,verify_api_key
from src.api.dependencies import get_image_lifecycle_platform
from src.api.rate_limit import check_rate_limit
from src.image_lifecycle.platform import ImageLifecyclePlatform
from src.image_lifecycle.reports import build_report

router=APIRouter()
_READ=[Depends(verify_api_key),Depends(check_rate_limit)]
_WRITE=[Depends(require_execute_scope),Depends(check_rate_limit)]

class ImagePayload(BaseModel):
    image: dict

class PromotePayload(BaseModel):
    image: dict
    target: str

@router.get("/api/v1/image-lifecycle/dashboard",dependencies=_READ)
def dashboard(platform:ImageLifecyclePlatform=Depends(get_image_lifecycle_platform)):
    return platform.dashboard()

@router.get("/api/v1/image-lifecycle/report/{kind}",dependencies=_READ)
def report(kind:str,platform:ImageLifecyclePlatform=Depends(get_image_lifecycle_platform)):
    return build_report(kind,platform)

@router.get("/api/v1/image-lifecycle/rollback/{repository:path}",dependencies=_READ)
def rollback(repository:str,platform:ImageLifecyclePlatform=Depends(get_image_lifecycle_platform)):
    return platform.rollback(repository)

@router.post("/api/v1/image-lifecycle/validate",dependencies=_WRITE)
def validate(body:ImagePayload,platform:ImageLifecyclePlatform=Depends(get_image_lifecycle_platform)):
    return platform.validate(body.image)

@router.post("/api/v1/image-lifecycle/declare",dependencies=_WRITE)
def declare(body:ImagePayload,platform:ImageLifecyclePlatform=Depends(get_image_lifecycle_platform)):
    return platform.declare_image(body.image)

@router.post("/api/v1/image-lifecycle/promote",dependencies=_WRITE)
def promote(body:PromotePayload,platform:ImageLifecyclePlatform=Depends(get_image_lifecycle_platform)):
    return platform.promote(body.image,body.target)
