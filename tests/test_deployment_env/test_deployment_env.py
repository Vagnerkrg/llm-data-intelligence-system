import copy, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__),"..",".."))
from src.deployment_env.config import DeploymentEnvConfig
from src.deployment_env.platform import DeploymentEnvPlatform
from src.deployment_env.reports import build_report

DIGEST="registry.example/app@sha256:"+"a"*64
def spec(env="staging"):
    svc={"health_path":"/health","readiness_path":"/ready","liveness_path":"/health",
         "restart_policy":"unless-stopped","replicas":2,
         "resources":{"cpu_request":0.25,"cpu_limit":1,"memory_request_mb":256,"memory_limit_mb":1024},
         "depends_on":["persistence"]}
    return {"environment":env,"target":"kubernetes","declared_by":"vagner","image":DIGEST,
      "rollback_image":DIGEST,"env_var_names":["ENVIRONMENT","DEBUG"],
      "secret_refs":[{"name":"LLM_API_KEY","reference":"secret-store/llm-api-key"}],
      "components":{"network":{"isolation":"private","public_ingress":True,"tls":True,"dns_name":"app.example"},
        "api":copy.deepcopy(svc),"ui":copy.deepcopy(svc),
        "persistence":{"volume":"data","backup_strategy":"daily","lifecycle":"retain-30d"},
        "storage":{"volume":"artifacts","backup_strategy":"weekly","lifecycle":"retain-90d"},
        "observability":{"logging":True,"metrics":True,"tracing":True}}}

class T(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        cfg=DeploymentEnvConfig(store_path=os.path.join(self.tmp.name,"s.jsonl"))
        self.p=DeploymentEnvPlatform(config=cfg)
    def tearDown(self): self.tmp.cleanup()
    def test_undeclared_is_insufficient(self):
        self.assertEqual(self.p.evaluate("production")["verdict"],"insufficient data")
    def test_valid_staging_ready(self):
        self.assertEqual(self.p.declare_environment(spec())["verdict"],"ready")
    def test_missing_component_blocked(self):
        s=spec(); del s["components"]["ui"]
        r=self.p.declare_environment(s); self.assertEqual(r["verdict"],"blocked")
        self.assertIn("ui",r["missing_components"])
    def test_strict_requires_digest(self):
        s=spec(); s["image"]="registry.example/app:v1"
        codes=[f["code"] for f in self.p.declare_environment(s)["findings"]]
        self.assertIn("image_not_pinned",codes)
    def test_dev_allows_tag(self):
        s=spec("development"); s["image"]="app:dev"; s["secret_refs"]=[]; s["rollback_image"]=None
        self.assertEqual(self.p.declare_environment(s)["verdict"],"ready")
    def test_tls_required_strict(self):
        s=spec(); s["components"]["network"]["tls"]=False
        codes=[f["code"] for f in self.p.declare_environment(s)["findings"]]
        self.assertIn("tls_required",codes)
    def test_secret_value_rejected(self):
        s=spec(); s["secret_value"]="x"
        with self.assertRaises(ValueError): self.p.declare_environment(s)
    def test_secret_ref_assignment_rejected_as_finding(self):
        s=spec(); s["secret_refs"]=[{"name":"K","reference":"K=value"}]
        codes=[f["code"] for f in self.p.declare_environment(s)["findings"]]
        self.assertIn("secret_ref_value",codes)
    def test_resources_order(self):
        s=spec(); s["components"]["api"]["resources"]["cpu_request"]=2
        codes=[f["code"] for f in self.p.declare_environment(s)["findings"]]
        self.assertIn("resources_order",codes)
    def test_ephemeral_persistence_blocked_strict(self):
        s=spec(); s["components"]["persistence"]["ephemeral_only"]=True
        codes=[f["code"] for f in self.p.declare_environment(s)["findings"]]
        self.assertIn("ephemeral_persistence",codes)
    def test_unknown_environment(self):
        with self.assertRaises(ValueError): self.p.declare_environment(spec("qa"))
    def test_dashboard_and_report(self):
        self.p.declare_environment(spec())
        d=self.p.dashboard(); self.assertEqual(d["ready"],["staging"]); self.assertEqual(d["cost"],0.0)
        self.assertIn("environments",build_report("environments",self.p))
    def test_replay_from_store(self):
        self.p.declare_environment(spec())
        p2=DeploymentEnvPlatform(config=self.p.config)
        self.assertEqual(p2.evaluate("staging")["verdict"],"ready")
if __name__=="__main__": unittest.main()
