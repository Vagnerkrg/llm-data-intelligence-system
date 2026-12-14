import os,sys,tempfile,unittest
sys.path.insert(0,os.path.join(os.path.dirname(__file__),"..",".."))
from src.compose_local.config import ComposeConfig
from src.compose_local.models import analyze_compose_text, validate_spec
from src.compose_local.platform import ComposeLocalPlatform
from src.compose_local.store import ComposeStore
GOOD={"services":{"api":{"build":".","image":"${LLM_IMAGE_TAG:-app:latest}",
 "env_file":[".env"],"environment":["ENVIRONMENT=${ENVIRONMENT:-development}"],
 "ports":["${PORT:-8000}:8000"],"volumes":["hf-cache:/home/appuser/.cache"],
 "healthcheck":{"test":["CMD","python","-c","pass"],"interval":"30s","timeout":"5s","retries":3},
 "restart":"unless-stopped"}},"volumes":{"hf-cache":None}}
class T(unittest.TestCase):
    def setUp(self):
        self.cfg=ComposeConfig()
        self.tmp=tempfile.mkdtemp()
        self.plat=ComposeLocalPlatform(self.cfg,ComposeStore(os.path.join(self.tmp,"a.jsonl")))
    def codes(self,spec): return {f["code"] for f in validate_spec(spec,self.cfg)}
    def test_good_spec_ready(self):
        r=self.plat.validate({"spec":GOOD}); self.assertEqual(r["verdict"],"ready"); self.assertEqual(r["published_ports"],1)
    def test_no_declaration_insufficient(self):
        r=self.plat.validate({}); self.assertEqual(r["status"],"insufficient data"); self.assertEqual(r["verdict"],"blocked")
    def test_no_services(self): self.assertIn("no_services",self.codes({}))
    def test_missing_healthcheck(self):
        s={"services":{"api":{"image":"app:1"}}}; self.assertIn("no_healthcheck",self.codes(s))
    def test_undeclared_volume(self):
        s={"services":{"api":{"image":"app:1","volumes":["data:/data"],"healthcheck":{"test":["CMD","true"],"interval":"1s","timeout":"1s","retries":1}}}}
        self.assertIn("undeclared_volume",self.codes(s))
    def test_inline_secret_rejected_as_finding(self):
        s={"services":{"api":{"image":"app:1","environment":["LLM_API_KEY=abc123"],"healthcheck":{"test":["CMD","true"],"interval":"1s","timeout":"1s","retries":1}}}}
        self.assertIn("inline_secret",self.codes(s))
    def test_secret_value_field_raises(self):
        with self.assertRaises(ValueError): validate_spec({"services":{"api":{"secret_value":"x"}}},self.cfg)
    def test_bad_port_and_privileged_and_host_network(self):
        s={"services":{"api":{"image":"app:1","ports":["abc"],"privileged":True,"network_mode":"host","healthcheck":{"test":["CMD","true"],"interval":"1s","timeout":"1s","retries":1}}}}
        c=self.codes(s); self.assertTrue({"bad_port","privileged","host_network"}<=c)
    def test_unknown_dependency(self):
        s={"services":{"api":{"image":"app:1","depends_on":{"db":{"condition":"service_healthy"}},"healthcheck":{"test":["CMD","true"],"interval":"1s","timeout":"1s","retries":1}}}}
        self.assertIn("unknown_dependency",self.codes(s))
    def test_text_analysis(self):
        bad=analyze_compose_text("services:\n  api:\n    privileged: true\n")
        self.assertTrue({"no_healthcheck_text","privileged_text"}<={f["code"] for f in bad})
        good=analyze_compose_text("services:\n  api:\n    healthcheck:\n      test: ['CMD','true']\nvolumes:\n  hf-cache:\n")
        self.assertEqual([f for f in good if f["level"]=="error"],[])
    def test_store_replay(self):
        self.plat.validate({"spec":GOOD})
        again=ComposeLocalPlatform(self.cfg,ComposeStore(os.path.join(self.tmp,"a.jsonl")))
        self.assertEqual(again.dashboard()["validations"],1)
if __name__=="__main__": unittest.main()
