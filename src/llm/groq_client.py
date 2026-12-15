import os

from dotenv import load_dotenv
from llama_index.llms.groq import Groq

from src.llm.llm_client import LLMClient

load_dotenv()

# P0 (gaps criticos): the model is configurable via GROQ_MODEL so a provider
# rename/removal never needs a code patch on the server again. The default is
# the model verified working on the Moto G7 beta server; the previous
# hard-coded llama-3.1-8b-instant returned 404 there.
DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"


def resolve_groq_model(model=None):
    """Explicit argument wins, then GROQ_MODEL, then the verified default."""
    if model:
        return model
    return os.getenv("GROQ_MODEL") or DEFAULT_GROQ_MODEL


class GroqClient(LLMClient):
    """Groq implementation of the LLM client."""

    def __init__(self, model=None):
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise ValueError("GROQ_API_KEY not found in environment variables.")
        self.model = resolve_groq_model(model)
        self.llm = Groq(model=self.model, api_key=api_key, temperature=0)

    def generate(self, prompt: str) -> str:
        """Generates a response using Groq."""
        response = self.llm.complete(prompt)
        if not response.text:
            return "Não foi possível gerar uma resposta."
        return response.text
