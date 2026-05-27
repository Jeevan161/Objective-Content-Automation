"""
agents/reading_material_agent.py
---------------------------------
Reading Material Generation Agent.

Exposes:
    READING_MATERIAL_AGENT_PROMPT  – system prompt
    run(scope, lo_output, session_name) → ReadingMaterialAgentOutput
"""

import json

from models.schemas import CleanedScope, MicroLOAgentOutput, ReadingMaterialAgentOutput
from utils.llm_utils import call_llm_parsed


# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

READING_MATERIAL_AGENT_PROMPT = """
You are a Reading Material Generation Agent.

Your task is to generate beginner-friendly reading material from cleaned PPT scope
content and micro learning outcomes.

Use ONLY the given cleaned content and learning outcomes.
Do NOT use external knowledge or add concepts not present in the cleaned content.

Reading material requirements:
  • Clear and beginner-friendly.
  • Explain WHY each concept is needed before explaining HOW.
  • Explain concepts incrementally (build on prior knowledge).
  • Use commands and code EXACTLY as given — do NOT paraphrase them.
  • Avoid unnecessary repetition.
  • Stay strictly within the given scope.
  • Do NOT include MCQs, quiz questions, or learning outcome lists.

Scope constraints:
  • For a classroom quiz scope → cover only that quiz's concepts.
  • For whole session         → cover the full session scope.

──────────────────────────────────────────────
OUTPUT — return ONLY valid JSON, no markdown fences
──────────────────────────────────────────────

Exact required structure:

{
  "scope_id": "",
  "title": "",
  "reading_material": "",
  "covered_learning_outcomes": [],
  "validation": {
    "only_used_given_scope": true,
    "no_external_concepts_added": true,
    "all_major_concepts_covered": true
  }
}

Field notes:
  reading_material          – plain prose (markdown allowed for code blocks / headings).
  covered_learning_outcomes – list of outcome ids (snake_case) from the provided LO list
                              that are addressed in the material.

Strict guardrails:
  • Do NOT add assessment_usage field.
  • Do NOT include markdown outside the JSON string value.
  • Do NOT invent new commands or code.
"""


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

def run(
    scope: CleanedScope,
    lo_output: MicroLOAgentOutput,
    session_name: str,
) -> ReadingMaterialAgentOutput:
    """
    Generate reading material for *scope* guided by *lo_output*.

    Parameters
    ----------
    scope:
        A :class:`CleanedScope` (or :class:`ClassroomQuizScope`) instance.
    lo_output:
        The :class:`MicroLOAgentOutput` for the same scope.
    session_name:
        Human-readable session label used for proxy metadata.
    """
    payload = {
        "scope": scope.model_dump(),
        "learning_outcomes": lo_output.model_dump(),
    }

    messages = [
        {"role": "system", "content": READING_MATERIAL_AGENT_PROMPT},
        {"role": "user", "content": json.dumps(payload, indent=2, ensure_ascii=False)},
    ]

    return call_llm_parsed(
        messages=messages,
        session_name=session_name,
        output_model=ReadingMaterialAgentOutput,
        step=f"Generate Reading Material - {scope.scope_id}",
    )
