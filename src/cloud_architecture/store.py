import json, os
class JsonlStore:
    def __init__(self,path): self.path=path
    def append(self,record):
        os.makedirs(os.path.dirname(self.path) or ".",exist_ok=True)
        with open(self.path,"a",encoding="utf-8") as f: f.write(json.dumps(record,ensure_ascii=False)+"\n")
    def load(self):
        if not os.path.exists(self.path): return []
        return [json.loads(l) for l in open(self.path,encoding="utf-8") if l.strip()]
