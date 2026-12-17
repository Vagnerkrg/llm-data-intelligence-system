import json,subprocess,sys,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from src.ui_memory_knowledge.catalog import ALL_TOPICS
from src.ui_memory_knowledge.config import UiMemoryKnowledgeConfig
from src.ui_memory_knowledge.platform import VALIDATIONS,UiMemoryKnowledgePlatform
from src.ui_memory_knowledge.store import JsonlStore
class GateTests(unittest.TestCase):
    def platform(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        return UiMemoryKnowledgePlatform(UiMemoryKnowledgeConfig(store_path=str(Path(tmp.name)/"s.jsonl")),JsonlStore(str(Path(tmp.name)/"s.jsonl")))
    def test_empty_insufficient(self):
        gate=self.platform().gate();self.assertFalse(gate["ready"]);self.assertEqual(gate["status"],"insufficient data")
    def test_ready_requires_independent_fresh_evidence(self):
        p=self.platform();payload={"declared_by":"a","approved_by":"b","declared_at":datetime.now(timezone.utc).isoformat(),"topics":{t:"docs/ui/memory-knowledge.md" for t in ALL_TOPICS}}
        payload.update({v:True for v in VALIDATIONS});self.assertTrue(p.declare(payload)["ready"])
    def test_secret_rejected(self):
        with self.assertRaises(ValueError):self.platform().declare({"topics":{},"api_key":"x"})
class FrontendTests(unittest.TestCase):
    def run_node(self,script):
        result=subprocess.run(["node","-e",script],cwd=ROOT,text=True,capture_output=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr+result.stdout);return json.loads(result.stdout)
    def test_memory_knowledge_states_content_pagination(self):
        script=r"""
const m=require('./frontend/memory-knowledge.js');
const items=Array.from({length:12},(_,i)=>({id:'m'+i,content:'texto '+i+' pessoa@example.com sk-1234567890abcdef',relevance:i/20,source:{name:i%2?'A':'B'},metadata:{retrieved_at:'2026-12-06T00:00:00Z',token:'hidden'}}));
const api={getMemory:async id=>({executionId:id,items,total:12,metadata:{query:'q'},meta:{correlationId:'c1'}}),getKnowledge:async id=>({executionId:id,items:[],total:0,metadata:{},meta:{}})};
(async()=>{const c=m.createMemoryController({apiClient:api,auth:{hasScope:()=>true},config:{retrievalPageSize:5}});let s=await c.load('exec-1');const first={state:s.viewState,page:s.pageItems.length,pages:s.pageCount,groups:s.groups.length,preview:s.items[0].preview,meta:s.items[0].metadataEntries};
c.setSort('relevance');s=c.getState();const sorted=s.pageItems[0].relevance;c.nextPage();const page=c.getState().page;
const k=m.createKnowledgeController({apiClient:api,auth:{hasScope:()=>true}});const empty=await k.load('exec-1');
const denied=m.createMemoryController({apiClient:api,auth:{hasScope:()=>false}});const forbidden=await denied.load('exec-1');
const down=m.createMemoryController({apiClient:{getMemory:async()=>{throw {status:503,kind:'infrastructure'}}},auth:{hasScope:()=>true}});const unavailable=await down.load('exec-1');
console.log(JSON.stringify({first,sorted,page,empty:empty.viewState,forbidden:forbidden.error.key,unavailable:unavailable.viewState}));})();
"""
        out=self.run_node(script);self.assertEqual(out["first"]["state"],"ready");self.assertEqual(out["first"]["pages"],3);self.assertNotIn("example.com",out["first"]["preview"]);self.assertNotIn("sk-",out["first"]["preview"]);self.assertEqual(out["empty"],"empty");self.assertEqual(out["forbidden"],"authorization");self.assertEqual(out["unavailable"],"unavailable")
    def test_static_accessibility_and_no_storage(self):
        app=(ROOT/"frontend/app.js").read_text();index=(ROOT/"frontend/index.html").read_text();js=(ROOT/"frontend/memory-knowledge.js").read_text()
        self.assertIn("memory-knowledge.js",index);self.assertIn("aria-expanded",app);self.assertIn("renderRetrievalPage",app)
        for forbidden in ["localStorage","sessionStorage","innerHTML","fetch("]:self.assertNotIn(forbidden,js)
if __name__=="__main__":unittest.main()
