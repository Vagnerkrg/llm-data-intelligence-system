import json, os
class JsonlStore:
    def __init__(self,path): self.path=path
    def append(self,record):
        d=os.path.dirname(self.path)
        if d: os.makedirs(d,exist_ok=True)
        with open(self.path,"a",encoding="utf-8") as fh: fh.write(json.dumps(record,ensure_ascii=False)+"\n")
    def load(self):
        if not os.path.exists(self.path): return []
        out=[]
        with open(self.path,encoding="utf-8") as fh:
            for line in fh:
                line=line.strip()
                if line: out.append(json.loads(line))
        return out
