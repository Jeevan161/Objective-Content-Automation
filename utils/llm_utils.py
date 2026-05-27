"""
utils/llm_utils.py
------------------
Helpers for:
  - Building proxy metadata bodies
  - Making typed LLM calls
  - Extracting / validating JSON → Pydantic models
"""

from __future__ import annotations

import json
import re
from typing import Type, TypeVar

from pydantic import BaseModel, ValidationError

from config.llm_client import get_client, DEFAULT_MODEL

T = TypeVar("T", bound=BaseModel)


# ---------------------------------------------------------------------------
# Metadata builder
# ---------------------------------------------------------------------------

def build_metadata(session_name: str, step: str = "Generate Reading Material") -> dict:
    return {
        "metadata": {
            "project_name": "READING_MATERIAL_GENERATION",
            "feature": "READING_MATERIAL",
            "step": step,
            "team": "CONTENT",
            "meta": {"course": "JS_TO_PYTHON"},
            "unit": session_name,
        }
    }


# ---------------------------------------------------------------------------
# Core LLM call
# ---------------------------------------------------------------------------

def call_llm(
    messages: list[dict],
    session_name: str,
    model: str = DEFAULT_MODEL,
    temperature: float = 0.2,
    step: str = "Generate Reading Material",
) -> str:
    client = get_client()
    meta_body = build_metadata(session_name=session_name, step=step)

    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
        extra_body=meta_body,
    )
    return response.choices[0].message.content


# ---------------------------------------------------------------------------
# JSON extraction
# ---------------------------------------------------------------------------

def extract_json(text: str) -> dict:
    """
    Strip markdown fences and parse the first JSON object found in *text*.
    Raises ValueError or json.JSONDecodeError on failure.
    """
    if not text or not text.strip():
        raise ValueError("LLM returned empty output.")

    text = text.strip()
    text = re.sub(r"^```json\s*", "", text)
    text = re.sub(r"^```\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    # Fast path
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Extract first {...} block
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError(
            f"No JSON object found in LLM output. Preview:\n{text[:500]}"
        )
    return json.loads(text[start : end + 1])


# ---------------------------------------------------------------------------
# Pydantic-validated call
# ---------------------------------------------------------------------------

def call_llm_parsed(
    messages: list[dict],
    session_name: str,
    output_model: Type[T],
    step: str = "LLM Call",
    model: str = DEFAULT_MODEL,
    temperature: float = 0.2,
) -> T:
    """
    Call the LLM, extract JSON, validate against *output_model*, and return
    a fully typed Pydantic instance.

    Raises:
        ValueError  – if the raw output cannot be parsed as JSON.
        ValidationError – if the JSON does not match the Pydantic schema.
    """
    raw = call_llm(
        messages=messages,
        session_name=session_name,
        model=model,
        temperature=temperature,
        step=step,
    )
    data = extract_json(raw)
    return output_model.model_validate(data)
