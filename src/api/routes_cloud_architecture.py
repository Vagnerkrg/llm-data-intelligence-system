"""API routes for cloud architecture decisions (issue #119).

Wiring into app.py/dependencies.py is pending integration; see
INTEGRACAO-PENDENTE.md in the staging area.
"""
try:
    from fastapi import APIRouter, Depends, HTTPException
except ImportError:  # pragma: no cover
    APIRouter = None

if APIRouter is not None:
    router = APIRouter(prefix="/api/v1/cloud-architecture", tags=["cloud-architecture"])
    _platform = None
    def get_platform():
        global _platform
        if _platform is None:
            from src.cloud_architecture import CloudArchitecturePlatform
            _platform = CloudArchitecturePlatform()
        return _platform
    @router.get("/summary")
    def summary(platform=Depends(get_platform)): return platform.summary()
    @router.get("/completeness")
    def completeness(platform=Depends(get_platform)): return platform.completeness()
    @router.get("/gate")
    def gate(platform=Depends(get_platform)): return platform.gate()
    @router.post("/decisions")
    def register(payload: dict, platform=Depends(get_platform)):
        try: return platform.register_decision(payload)
        except ValueError as e: raise HTTPException(status_code=422, detail=str(e))
