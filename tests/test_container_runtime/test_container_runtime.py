import copy, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__),"..",".."))
from src.container_runtime import ContainerRuntimePlatform, ContainerRuntimeConfig
from src.container_runtime.models import analyze_dockerfile, analyze_compose

GOOD={
 "service":"api","environment":"production","declared_by":"owner",
 "user":"10001",
 "healthcheck":{"path":"/health","interval_seconds":30,"timeout_seconds":5,"retries":3,"start_period_seconds":20},
 "resources":{"memory_mb":2048,"cpus":1.5,"pids_limit":256},
 "signals":{"entrypoint_exec_form":True,"stop_signal":"SIGTERM","stop_grace_seconds":30},
 "filesystem":{"read_only_root":True,"writable_paths":["/home/appuser/.cache/huggingface"],"tmpfs_paths":["/tmp"]},
 "security":{"privileged":False,"cap_drop":["ALL"],"no_new_privileges":True,"secrets_baked_in_image":False},
 "image":{"base":"python:3.12-slim","multi_stage":True,"exposed_port":8000,"dockerignore_present":True},
}
DOCKERFILE="""FROM python:3.12-slim AS builder
FROM python:3.12-slim AS runtime
USER appuser
HEALTHCHECK CMD python -c "pass"
ENTRYPOINT ["./docker/entrypoint.sh"]
"""
COMPOSE="""services:
  api:
    healthcheck: {test: ["CMD","true"]}
    restart: unless-stopped
"""

class T(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.mkdtemp()
        self.p=ContainerRuntimePlatform(ContainerRuntimeConfig(store_path=os.path.join(self.tmp,"s.jsonl")))
    def test_compliant_contract_allows_gate(self):
        r=self.p.validate(copy.deepcopy(GOOD))
        self.assertEqual(r["verdict"],"compliant"); self.assertEqual(self.p.gate()["gate"],"allowed")
    def test_root_user_fails(self):
        p=copy.deepcopy(GOOD); p["user"]="root"
        self.assertEqual(self.p.validate(p)["verdict"],"non_compliant")
    def test_missing_declaration_is_insufficient_data(self):
        p=copy.deepcopy(GOOD); del p["resources"]
        self.assertEqual(self.p.validate(p)["verdict"],"insufficient data")
        self.assertEqual(self.p.gate()["gate"],"blocked")
    def test_no_limits_and_privileged_fail(self):
        p=copy.deepcopy(GOOD); p["resources"]={}; p["security"]["privileged"]=True
        checks={f["check"]:f["status"] for f in self.p.validate(p)["findings"]}
        self.assertEqual(checks["resource_limits"],"fail"); self.assertEqual(checks["security_options"],"fail")
    def test_strict_requires_read_only_root(self):
        p=copy.deepcopy(GOOD); p["filesystem"]={"read_only_root":False,"writable_paths":["/data"]}
        checks={f["check"]:f["status"] for f in self.p.validate(p)["findings"]}
        self.assertEqual(checks["filesystem"],"fail")
    def test_shell_entrypoint_and_short_grace_fail(self):
        p=copy.deepcopy(GOOD); p["signals"]={"entrypoint_exec_form":False,"stop_grace_seconds":2}
        checks={f["check"]:f["status"] for f in self.p.validate(p)["findings"]}
        self.assertEqual(checks["signal_handling"],"fail")
    def test_latest_base_and_privileged_port_fail(self):
        p=copy.deepcopy(GOOD); p["image"]["base"]="python:latest"; p["image"]["exposed_port"]=80
        checks={f["check"]:f["status"] for f in self.p.validate(p)["findings"]}
        self.assertEqual(checks["image"],"fail")
    def test_secret_field_rejected(self):
        p=copy.deepcopy(GOOD); p["api_key"]="x"
        with self.assertRaises(ValueError): self.p.validate(p)
    def test_declared_by_required(self):
        p=copy.deepcopy(GOOD); del p["declared_by"]
        with self.assertRaises(ValueError): self.p.validate(p)
    def test_dockerfile_analysis_current_shape(self):
        checks={f["check"]:f["status"] for f in analyze_dockerfile(DOCKERFILE)}
        self.assertEqual(checks["dockerfile_non_root_user"],"pass")
        self.assertEqual(checks["dockerfile_healthcheck"],"pass")
        self.assertEqual(checks["dockerfile_exec_entrypoint"],"pass")
        self.assertEqual(checks["dockerfile_pinned_base"],"pass")
    def test_compose_analysis_flags_missing_hardening(self):
        checks={f["check"]:f["status"] for f in analyze_compose(COMPOSE)}
        self.assertEqual(checks["compose_healthcheck"],"pass")
        self.assertEqual(checks["compose_resource_limits"],"fail")
        self.assertEqual(checks["compose_read_only"],"fail")
        self.assertEqual(checks["compose_cap_drop"],"fail")
        self.assertEqual(checks["compose_not_privileged"],"pass")
    def test_analyze_empty_is_insufficient_data(self):
        self.assertEqual(self.p.analyze({})["verdict"],"insufficient data")
    def test_summary_empty(self):
        self.assertEqual(self.p.summary()["status"],"insufficient data")
if __name__=="__main__": unittest.main()
