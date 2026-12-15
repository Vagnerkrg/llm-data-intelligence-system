"""P0: Groq model must be configurable (GROQ_MODEL), never hard-coded."""

import os
import sys
import types
import unittest
from unittest.mock import patch


def _install_stubs():
    dotenv = types.ModuleType("dotenv")
    dotenv.load_dotenv = lambda *a, **k: None
    sys.modules.setdefault("dotenv", dotenv)
    groq_mod = types.ModuleType("llama_index.llms.groq")

    class FakeGroq:
        def __init__(self, model=None, api_key=None, temperature=None):
            self.model = model

        def complete(self, prompt):
            return types.SimpleNamespace(text="ok")

    groq_mod.Groq = FakeGroq
    for name in ("llama_index", "llama_index.llms"):
        sys.modules.setdefault(name, types.ModuleType(name))
    sys.modules["llama_index.llms.groq"] = groq_mod
    client_mod = types.ModuleType("src.llm.llm_client")

    class LLMClient:
        pass

    client_mod.LLMClient = LLMClient
    sys.modules["src.llm.llm_client"] = client_mod


_install_stubs()
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "groq_client_under_test",
    Path(__file__).resolve().parents[2] / "src" / "llm" / "groq_client.py",
)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
DEFAULT_GROQ_MODEL = _mod.DEFAULT_GROQ_MODEL
GroqClient = _mod.GroqClient
resolve_groq_model = _mod.resolve_groq_model


class TestGroqModelConfig(unittest.TestCase):
    def test_default_is_verified_model_not_404_one(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(resolve_groq_model(), DEFAULT_GROQ_MODEL)
            self.assertNotEqual(DEFAULT_GROQ_MODEL, "llama-3.1-8b-instant")

    def test_env_var_wins_over_default(self):
        with patch.dict(os.environ, {"GROQ_MODEL": "custom/model-x"}):
            self.assertEqual(resolve_groq_model(), "custom/model-x")

    def test_explicit_argument_wins_over_env(self):
        with patch.dict(os.environ, {"GROQ_MODEL": "custom/model-x"}):
            self.assertEqual(resolve_groq_model("explicit/model"), "explicit/model")

    def test_client_uses_env_model(self):
        env = {"GROQ_API_KEY": "test-key", "GROQ_MODEL": "custom/model-x"}
        with patch.dict(os.environ, env, clear=True):
            client = GroqClient()
            self.assertEqual(client.model, "custom/model-x")
            self.assertEqual(client.llm.model, "custom/model-x")

    def test_client_without_key_fails_closed(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError):
                GroqClient()


if __name__ == "__main__":
    unittest.main()
