"""
config/llm_client.py
--------------------
OpenAI-compatible client setup pointing at the internal proxy.
"""

import os

from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

OPENAI_API_BASE = "http://43.204.71.128:4000"
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
DEFAULT_MODEL = "gpt-4o"


def get_client() -> OpenAI:
    """Return a configured OpenAI-compatible client."""
    return OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_API_BASE)
