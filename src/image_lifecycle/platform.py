"""Facade over declared images (issue #124)."""
from __future__ import annotations
from datetime import datetime,timezone
from .config import ImageLifecycleConfig
from .policy import (parse_reference,promotion_decision,reject_secret_fields,
                     validate_image)
from .retention import retention_plan,rollback_candidates
from .store import ImageStore

class ImageLifecyclePlatform:
    """Declared-policy layer. No registry, credential or network use;
    cost is 0.0 local and every number comes from a declaration."""
    def __init__(self,config=None):
        self.config=config or ImageLifecycleConfig.from_env()
        self.store=ImageStore(self.config.store_path)
        self.images=[]
        for rec in self.store.load():
            if rec.get("kind")=="image": self.images.append(rec["image"])

    def declare_image(self,image):
        reject_secret_fields(image)
        findings=validate_image(image,self.config)
        record={"kind":"image","image":image,
                "declared_at":datetime.now(timezone.utc).isoformat()}
        self.store.append(record); self.images.append(image)
        return {"declared":True,"findings":findings,
                "publishable":not any(f["severity"]=="blocker" for f in findings)}

    def validate(self,image):
        reject_secret_fields(image)
        findings=validate_image(image,self.config)
        return {"findings":findings,
                "publishable":not any(f["severity"]=="blocker" for f in findings)}

    def promote(self,image,target):
        reject_secret_fields(image)
        return promotion_decision(image,target,self.config)

    def retention(self):
        return retention_plan(self.images,self.config)

    def rollback(self,repository):
        return rollback_candidates(self.images,repository)

    def dashboard(self):
        if not self.images:
            return {"status":"insufficient data","images":0,"cost":0.0,
                    "note":"no declared images; nothing is assumed clean"}
        blocked=sum(1 for i in self.images
                    if any(f["severity"]=="blocker"
                           for f in validate_image(i,self.config)))
        return {"status":"ok","images":len(self.images),
                "blocked":blocked,"publishable":len(self.images)-blocked,
                "cost":0.0}
