"""API routes for container runtime contract (issue #120). Wiring pending integration."""
try:
    from fastapi import APIRouter, Depends, HTTPException
except ImportError:  # pragma: no cover
    APIRouter=None
if APIRouter is not None:
    router=APIRouter(prefix="/api/v1/container-runtime",tags=["container-runtime"])
    _platform=None
    def get_platform():
        global _platform
        if _platform is None:
            from src.container_runtime import ContainerRuntimePlatform
            _platform=ContainerRuntimePlatform()
        return _platform
    @router.get("/summary")
    def summary(platform=Depends(get_platform)): return platform.summary()
    @router.get("/gate")
    def gate(platform=Depends(get_platform)): return platform.gate()
    @router.post("/validate")
    def validate(payload: dict, platform=Depends(get_platform)):
        try: return platform.validate(payload)
        except ValueError as e: raise HTTPException(status_code=422,detail=str(e))
    @router.post("/analyze")
    def analyze(payload: dict, platform=Depends(get_platform)):
        try: return platform.analyze(payload)
        except ValueError as e: raise HTTPException(status_code=422,detail=str(e))
