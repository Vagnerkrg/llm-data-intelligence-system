import json, os
FORBIDDEN={"secret_value","password","token","api_key","credential","private_key"}
def reject_secrets(obj):
    if isinstance(obj,dict):
        for k,v in obj.items():
            if str(k).lower() in FORBIDDEN: raise ValueError(f"secret field rejected: {k}")
            reject_secrets(v)
    elif isinstance(obj,list):
        for v in obj: reject_secrets(v)
class JsonlStore:
    def __init__(self,path): self.path=path
    def append(self,record):
        reject_secrets(record)
        os.makedirs(os.path.dirname(self.path) or ".",exist_ok=True)
        with open(self.path,"a",encoding="utf-8") as f: f.write(json.dumps(record,ensure_ascii=False)+"\n")
    def load(self):
        if not os.path.exists(self.path): return []
        return [json.loads(l) for l in open(self.path,encoding="utf-8") if l.strip()]
