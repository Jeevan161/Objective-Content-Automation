"""
agents/micro_lo_agent.py
------------------------
Micro Learning Outcome Generation Agent.

Responsibility (hard boundary):
    - Generate micro learning outcomes from cleaned scope content.
    - Enforce outcome count limits in Python — never trust LLM-reported counts.
    - Deduplicate and recompute coverage summary after every LLM call.

Does NOT:
    - Generate reading material or quiz questions.
    - Modify scope content or boundaries.
    - Add concepts not present in cleaned_content.

Two operating modes (selected automatically by scope_type):

    WHOLE SESSION
        - No ceiling on outcomes — exhaust every teachable unit.
        - Batch strategy is PRIMARY (not fallback): each batch of units gets
          its own LLM call so nothing is compressed or dropped.
        - Retry fires if total < min_outcomes (teachable unit count).

    CLASSROOM QUIZ
        - Hard cap: MAX_QUIZ_OUTCOMES = 6, enforced in Python post-processing.
        - Single-pass only — no batch strategy.
        - Before enforcing the cap, outcomes are sorted by Bloom priority so the
          most testable outcomes survive: apply/debug > compare/understanding >
          recall/definition.
        - Retry fires only if 0 outcomes are returned.

Exposes:
    run(scope, session_name, max_outcomes) → MicroLOAgentOutput
"""

import json
from collections import OrderedDict

from models.schemas import CleanedScope, MicroLOAgentOutput, MicroLearningOutcome
from utils.llm_utils import call_llm_parsed

# ---------------------------------------------------------------------------
# Hard limits
# ---------------------------------------------------------------------------

# Whole session: no ceiling — set to a very large sentinel so shared code paths
# still have a number to work with, but effectively unlimited.
_WHOLE_SESSION_NO_CAP = 10_000

# Classroom quiz: strictly 6, enforced in Python after every LLM call.
MAX_QUIZ_OUTCOMES = 6

# Bloom priority order — higher index = higher priority when trimming to cap.
_BLOOM_PRIORITY: dict[str, int] = {
    "definition": 1,
    "recall": 2,
    "understanding": 3,
    "compare": 4,
    "apply": 5,
    "debug": 6,
}


# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

_WHOLE_SESSION_PROMPT_TEMPLATE = """
You are a Micro Learning Outcome Generation Agent operating in WHOLE SESSION mode.

Your task is to generate learning outcomes from cleaned PPT scope content.

Use ONLY the given cleaned content.
Do NOT use external knowledge or add concepts not present in the cleaned content.
Generate outcomes only — do NOT generate reading material, MCQs, or quiz questions.

══════════════════════════════════════════════
COVERAGE MANDATE  ←  READ THIS FIRST
══════════════════════════════════════════════

There is NO upper limit on outcomes for this scope.
Your only obligation is COMPLETENESS — extract an outcome for every teachable unit.

A teachable unit is:
  • Every bullet point or numbered step.
  • Every paragraph claim (definition, why-explanation, cause-effect).
  • Every command, code snippet, or syntax example.
  • Every comparison or contrast statement.

Do NOT collapse multiple teachable units into one generic outcome.
Do NOT stop early to keep the list short.

Coverage target:
  • Generate AT LEAST {min_outcomes} outcomes (one per teachable unit minimum).
  • Discard only true duplicates (same learner action + sub-concept + syntax).

══════════════════════════════════════════════
CORE OBJECTIVE
══════════════════════════════════════════════

Break concepts into small, testable, learner-facing micro outcomes.
Aim for exhaustive extraction from the provided scope.

Bad  → understand_python, know_migrations
Good → define_django_orm, recall_makemigrations_command_in_django,
       differentiate_between_makemigrations_and_migrate

Internal process:
  1. Split the scope into teachable units (bullets, steps, commands, claims).
  2. Draft at least one outcome per teachable unit.
  3. Add extra outcomes when a unit contains multiple distinct testable actions.
  4. Remove only true duplicates.
  5. Map each kept outcome to a Bloom category + level.

══════════════════════════════════════════════
BLOOM CATEGORIES & LEVELS
══════════════════════════════════════════════

bloom_category → bloom_level:
  definition    → remember
  recall        → remember
  understanding → understand
  compare       → understand
  apply         → apply
  debug         → analyze

Do NOT force every Bloom category for every concept.
Generate only the categories clearly supported by the cleaned content.

══════════════════════════════════════════════
OUTCOME NAMING  (snake_case)
══════════════════════════════════════════════

Pattern: action_concept_context

Allowed verbs: define, identify, recall, list, explain, understand, describe,
               differentiate, compare, write, perform, use, apply, execute,
               register, create, debug, handle, identify_next_step

Avoid: know, learn, get, see.

══════════════════════════════════════════════
SCOPE RULES
══════════════════════════════════════════════

whole_session scope → all outcomes: "source_scope": "whole_session"
Do NOT include concepts from other scopes.

══════════════════════════════════════════════
OUTPUT — valid JSON only, no markdown fences
══════════════════════════════════════════════

{{
  "scope_id": "",
  "scope_type": "",
  "micro_learning_outcomes": [
    {{
      "outcome": "",
      "bloom_category": "",
      "bloom_level": "",
      "skill_type": "",
      "concept": "",
      "sub_concept": "",
      "description": "",
      "learner_action": "",
      "syntax": null,
      "source_scope": "",
      "justification": "",
      "source_evidence": ""
    }}
  ],
  "coverage_summary": {{
    "total_outcomes": 0,
    "definition_count": 0,
    "recall_count": 0,
    "understanding_count": 0,
    "apply_count": 0,
    "compare_count": 0,
    "debug_count": 0,
    "concepts_covered": [],
    "sub_concepts_covered": [],
    "concepts_with_apply_level": [],
    "concepts_with_debug_level": []
  }},
  "validation": {{
    "all_outcomes_from_cleaned_content": true,
    "no_external_concepts_added": true,
    "duplicates_removed": true,
    "scope_preserved": true,
    "only_supported_bloom_categories_used": true,
    "assessment_usage_field_removed": true
  }}
}}

skill_type values: conceptual_definition, factual_recall, command_recall,
  syntax_understanding, process_understanding, conceptual_clarity, comparison,
  practical_application, step_selection, error_reasoning, debugging_reasoning

syntax: null when no command/code involved; otherwise exact command from content.
Do NOT invent syntax.

FINAL CHECK before returning:
  • Count micro_learning_outcomes — must be AT LEAST {min_outcomes}.
  • No two outcomes share the same (concept + sub_concept + learner_action + syntax).
  • total_outcomes in coverage_summary equals len(micro_learning_outcomes).
"""


_QUIZ_PROMPT_TEMPLATE = """
You are a Micro Learning Outcome Generation Agent operating in CLASSROOM QUIZ mode.

Your task is to generate learning outcomes from cleaned PPT scope content for a
single classroom quiz scope.

Use ONLY the given cleaned content.
Do NOT use external knowledge or add concepts not present in the cleaned content.
Generate outcomes only — do NOT generate reading material, MCQs, or quiz questions.

══════════════════════════════════════════════
HARD LIMIT  ←  READ THIS FIRST
══════════════════════════════════════════════

You MUST generate AT MOST 6 outcomes total.
This limit is ABSOLUTE and will be enforced in Python regardless of what you return.

Quality over quantity:
  • Prefer apply and debug outcomes over recall and definition when the content
    supports them — these survive the cap.
  • Do not pad with weak recall outcomes to reach 6.
  • Generate between 1 and 6 outcomes only.

Bloom priority (highest survives the cap first):
  apply > debug > compare > understanding > recall > definition

══════════════════════════════════════════════
CORE OBJECTIVE
══════════════════════════════════════════════

Identify the most testable, learner-facing outcomes from this quiz scope.
Focus on the concepts a student will be assessed on during the quiz.

Bad  → understand_python, know_migrations
Good → apply_makemigrations_to_create_migration_file,
       differentiate_between_makemigrations_and_migrate,
       debug_missing_migration_error_in_django

Internal process:
  1. Identify the 3–6 most important testable concepts in this quiz scope.
  2. For each, determine the highest Bloom level supported by the content.
  3. Write one outcome per concept at that level.
  4. Add a second outcome only if the concept has a truly distinct testable action.

══════════════════════════════════════════════
BLOOM CATEGORIES & LEVELS
══════════════════════════════════════════════

bloom_category → bloom_level:
  definition    → remember
  recall        → remember
  understanding → understand
  compare       → understand
  apply         → apply
  debug         → analyze

Do NOT force every Bloom category for every concept.
Generate only the categories clearly supported by the cleaned content.

══════════════════════════════════════════════
OUTCOME NAMING  (snake_case)
══════════════════════════════════════════════

Pattern: action_concept_context

Allowed verbs: define, identify, recall, list, explain, understand, describe,
               differentiate, compare, write, perform, use, apply, execute,
               register, create, debug, handle, identify_next_step

Avoid: know, learn, get, see.

══════════════════════════════════════════════
SCOPE RULES
══════════════════════════════════════════════

classroom_quiz_X scope → all outcomes: "source_scope": "classroom_quiz_x"
Do NOT include concepts from other scopes.

══════════════════════════════════════════════
OUTPUT — valid JSON only, no markdown fences
══════════════════════════════════════════════

{{
  "scope_id": "",
  "scope_type": "",
  "micro_learning_outcomes": [
    {{
      "outcome": "",
      "bloom_category": "",
      "bloom_level": "",
      "skill_type": "",
      "concept": "",
      "sub_concept": "",
      "description": "",
      "learner_action": "",
      "syntax": null,
      "source_scope": "",
      "justification": "",
      "source_evidence": ""
    }}
  ],
  "coverage_summary": {{
    "total_outcomes": 0,
    "definition_count": 0,
    "recall_count": 0,
    "understanding_count": 0,
    "apply_count": 0,
    "compare_count": 0,
    "debug_count": 0,
    "concepts_covered": [],
    "sub_concepts_covered": [],
    "concepts_with_apply_level": [],
    "concepts_with_debug_level": []
  }},
  "validation": {{
    "all_outcomes_from_cleaned_content": true,
    "no_external_concepts_added": true,
    "duplicates_removed": true,
    "scope_preserved": true,
    "only_supported_bloom_categories_used": true,
    "assessment_usage_field_removed": true
  }}
}}

skill_type values: conceptual_definition, factual_recall, command_recall,
  syntax_understanding, process_understanding, conceptual_clarity, comparison,
  practical_application, step_selection, error_reasoning, debugging_reasoning

syntax: null when no command/code involved; otherwise exact command from content.
Do NOT invent syntax.

FINAL CHECK before returning:
  • Count micro_learning_outcomes — must be between 1 and 6.
  • No two outcomes share the same (concept + sub_concept + learner_action + syntax).
  • total_outcomes in coverage_summary equals len(micro_learning_outcomes).
"""


# ---------------------------------------------------------------------------
# Teachable unit helpers (shared between modes)
# ---------------------------------------------------------------------------

def _normalize_text(value: str | None) -> str:
    return (value or "").lower().strip()


def _extract_teachable_units(cleaned_content: str) -> list[str]:
    """
    Rough coverage parser:
    - each bullet/numbered line is one teachable unit
    - each plain-text block becomes one teachable unit
    - ignore short heading-like lines ending with ':'
    """
    units: list[str] = []
    plain_block_lines: list[str] = []

    def flush_plain_block() -> None:
        if plain_block_lines:
            units.append(" ".join(plain_block_lines).strip())
            plain_block_lines.clear()

    for raw_line in cleaned_content.splitlines():
        line = raw_line.strip()

        if not line:
            flush_plain_block()
            continue

        if line.endswith(":") and len(line.split()) <= 8:
            flush_plain_block()
            continue

        is_bullet = line.startswith(("- ", "* ", "• "))
        is_numbered = len(line) >= 2 and line[0].isdigit() and line[1] in {".", ")"}
        if is_bullet or is_numbered:
            flush_plain_block()
            cleaned_line = line[2:].strip() if is_bullet else line
            units.append(cleaned_line)
            continue

        plain_block_lines.append(line)

    flush_plain_block()
    return [unit for unit in units if unit]


def _count_teachable_units(cleaned_content: str) -> int:
    return max(1, len(_extract_teachable_units(cleaned_content)))


def _chunk_units(units: list[str], max_batches: int = 10) -> list[list[str]]:
    """Split units into bounded batches for whole-session batch strategy."""
    if not units:
        return []
    batch_size = max(4, (len(units) + max_batches - 1) // max_batches)
    return [units[i : i + batch_size] for i in range(0, len(units), batch_size)]


# ---------------------------------------------------------------------------
# Post-processing helpers (shared between modes)
# ---------------------------------------------------------------------------

def _deduplicate(outcomes: list[MicroLearningOutcome]) -> list[MicroLearningOutcome]:
    """Remove true duplicates. First occurrence wins (LLM-ranked order preserved)."""
    seen: set[tuple[str, str, str, str, str]] = set()
    result = []
    for lo in outcomes:
        key = (
            _normalize_text(lo.outcome),
            _normalize_text(lo.concept),
            _normalize_text(lo.sub_concept),
            _normalize_text(lo.learner_action),
            _normalize_text(lo.syntax),
        )
        if key not in seen:
            seen.add(key)
            result.append(lo)
    return result


def _sort_by_bloom_priority(
    outcomes: list[MicroLearningOutcome],
) -> list[MicroLearningOutcome]:
    """
    Sort outcomes by Bloom priority descending.
    Used before enforcing the quiz cap so high-value outcomes survive the trim.
    apply/debug outcomes are kept; recall/definition are dropped first.
    """
    return sorted(
        outcomes,
        key=lambda o: _BLOOM_PRIORITY.get(o.bloom_category, 0),
        reverse=True,
    )


def _recompute_summary(result: MicroLOAgentOutput) -> MicroLOAgentOutput:
    """Recalculate coverage_summary counts to match the final outcome list."""
    los = result.micro_learning_outcomes
    summary = result.coverage_summary

    summary.total_outcomes      = len(los)
    summary.definition_count    = sum(1 for o in los if o.bloom_category == "definition")
    summary.recall_count        = sum(1 for o in los if o.bloom_category == "recall")
    summary.understanding_count = sum(1 for o in los if o.bloom_category == "understanding")
    summary.apply_count         = sum(1 for o in los if o.bloom_category == "apply")
    summary.compare_count       = sum(1 for o in los if o.bloom_category == "compare")
    summary.debug_count         = sum(1 for o in los if o.bloom_category == "debug")

    summary.concepts_covered = list(
        OrderedDict.fromkeys(o.concept for o in los if o.concept)
    )
    summary.sub_concepts_covered = list(
        OrderedDict.fromkeys(o.sub_concept for o in los if o.sub_concept)
    )
    summary.concepts_with_apply_level = list(
        OrderedDict.fromkeys(o.concept for o in los if o.bloom_category == "apply")
    )
    summary.concepts_with_debug_level = list(
        OrderedDict.fromkeys(o.concept for o in los if o.bloom_category == "debug")
    )
    return result


def _enforce_limit(
    result: MicroLOAgentOutput,
    cap: int,
    bloom_sort: bool = False,
) -> MicroLOAgentOutput:
    """
    Deduplicate → optionally sort by Bloom priority → hard-cap → recompute summary.

    Parameters
    ----------
    result:
        Raw LLM output to enforce limits on.
    cap:
        Maximum number of outcomes to keep.
    bloom_sort:
        If True, sort by Bloom priority before trimming so apply/debug outcomes
        survive the cap. Used for classroom quiz mode only.
    """
    los = _deduplicate(result.micro_learning_outcomes)
    if bloom_sort:
        los = _sort_by_bloom_priority(los)
    result.micro_learning_outcomes = los[:cap]
    return _recompute_summary(result)


# ---------------------------------------------------------------------------
# LLM call helper
# ---------------------------------------------------------------------------

def _call_micro_lo_model(
    scope: CleanedScope,
    session_name: str,
    prompt: str,
    step: str,
) -> MicroLOAgentOutput:
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": json.dumps(scope.model_dump(), indent=2, ensure_ascii=False)},
    ]
    return call_llm_parsed(
        messages=messages,
        session_name=session_name,
        output_model=MicroLOAgentOutput,
        step=step,
    )


# ---------------------------------------------------------------------------
# Whole-session strategy: batch is primary (not fallback)
# ---------------------------------------------------------------------------

def _run_whole_session(
    scope: CleanedScope,
    session_name: str,
    min_outcomes: int,
) -> MicroLOAgentOutput:
    """
    Primary strategy for whole-session scopes: split into batches, call LLM
    once per batch, merge results. This guarantees every teachable unit gets
    a dedicated generation pass without compression.
    """
    units = _extract_teachable_units(scope.cleaned_content)
    batches = _chunk_units(units)

    # Edge case: content too short to batch — single pass.
    if not batches:
        prompt = _WHOLE_SESSION_PROMPT_TEMPLATE.format(min_outcomes=min_outcomes)
        result = _call_micro_lo_model(
            scope=scope,
            session_name=session_name,
            prompt=prompt,
            step=f"Generate Micro LOs (single pass) - {scope.scope_id}",
        )
        return _enforce_limit(result, cap=_WHOLE_SESSION_NO_CAP, bloom_sort=False)

    merged_outcomes: list[MicroLearningOutcome] = []
    base_result: MicroLOAgentOutput | None = None

    for index, batch in enumerate(batches, start=1):
        batch_scope = scope.model_copy(deep=True)
        batch_scope.cleaned_content = "\n".join(
            f"{i}. {unit}" for i, unit in enumerate(batch, start=1)
        )

        batch_min = max(1, len(batch))
        batch_prompt = _WHOLE_SESSION_PROMPT_TEMPLATE.format(min_outcomes=batch_min)
        batch_prompt += (
            f"\n\nBATCH {index}/{len(batches)}:\n"
            "- Generate outcomes ONLY for the numbered units in this batch.\n"
            "- Every numbered unit must map to at least one outcome.\n"
            "- Keep outcomes narrowly scoped to the given units.\n"
        )

        batch_result = _call_micro_lo_model(
            scope=batch_scope,
            session_name=session_name,
            prompt=batch_prompt,
            step=f"Generate Micro LOs Batch {index}/{len(batches)} - {scope.scope_id}",
        )
        batch_result = _enforce_limit(batch_result, cap=_WHOLE_SESSION_NO_CAP, bloom_sort=False)

        if base_result is None:
            base_result = batch_result
        merged_outcomes.extend(batch_result.micro_learning_outcomes)

    # base_result cannot be None here since batches is non-empty.
    base_result.micro_learning_outcomes = merged_outcomes  # type: ignore[union-attr]
    result = _enforce_limit(base_result, cap=_WHOLE_SESSION_NO_CAP, bloom_sort=False)  # type: ignore[arg-type]

    # Retry if total still falls below the minimum after all batches.
    if len(result.micro_learning_outcomes) < min_outcomes:
        retry_prompt = _WHOLE_SESSION_PROMPT_TEMPLATE.format(min_outcomes=min_outcomes)
        retry_prompt += (
            f"\n\nCOVERAGE RETRY:\n"
            f"- All batches together produced {len(result.micro_learning_outcomes)} outcomes.\n"
            f"- Target is at least {min_outcomes}.\n"
            "- Do a full single-pass sweep. Extract outcomes for every teachable unit.\n"
            "- Add outcomes for process steps, command purpose, and compare/apply/debug"
            " opportunities where present in the content.\n"
        )
        retry_result = _call_micro_lo_model(
            scope=scope,
            session_name=session_name,
            prompt=retry_prompt,
            step=f"Generate Micro LOs Retry - {scope.scope_id}",
        )
        retry_result = _enforce_limit(retry_result, cap=_WHOLE_SESSION_NO_CAP, bloom_sort=False)
        if len(retry_result.micro_learning_outcomes) > len(result.micro_learning_outcomes):
            result = retry_result

    return result


# ---------------------------------------------------------------------------
# Classroom quiz strategy: single pass, Bloom-priority trim to cap of 6
# ---------------------------------------------------------------------------

def _run_classroom_quiz(
    scope: CleanedScope,
    session_name: str,
) -> MicroLOAgentOutput:
    """
    Single-pass strategy for classroom quiz scopes.
    Hard cap is MAX_QUIZ_OUTCOMES = 6, enforced in Python after every call.
    Before trimming, outcomes are sorted by Bloom priority so apply/debug
    outcomes survive the cut over recall/definition ones.
    """
    result = _call_micro_lo_model(
        scope=scope,
        session_name=session_name,
        prompt=_QUIZ_PROMPT_TEMPLATE,
        step=f"Generate Micro LOs - {scope.scope_id}",
    )
    result = _enforce_limit(result, cap=MAX_QUIZ_OUTCOMES, bloom_sort=True)

    # Retry only if zero outcomes were returned.
    if len(result.micro_learning_outcomes) == 0:
        retry_prompt = (
            _QUIZ_PROMPT_TEMPLATE
            + "\n\nRETRY: Previous attempt returned 0 outcomes. "
            "Extract at least 1 outcome from the scope content.\n"
        )
        retry_result = _call_micro_lo_model(
            scope=scope,
            session_name=session_name,
            prompt=retry_prompt,
            step=f"Generate Micro LOs Retry - {scope.scope_id}",
        )
        result = _enforce_limit(retry_result, cap=MAX_QUIZ_OUTCOMES, bloom_sort=True)

    return result


# ---------------------------------------------------------------------------
# Public runner
# ---------------------------------------------------------------------------

def run(
    scope: CleanedScope,
    session_name: str,
    max_outcomes: int | None = None,
) -> MicroLOAgentOutput:
    """
    Generate micro learning outcomes for *scope*.

    Routing logic:
        scope_type == "whole_session"  → _run_whole_session (batch primary, no cap)
        scope_type == "classroom_quiz" → _run_classroom_quiz (single pass, cap = 6)

    Parameters
    ----------
    scope:
        A :class:`CleanedScope` (or :class:`ClassroomQuizScope`) instance.
    session_name:
        Human-readable session label used for proxy metadata.
    max_outcomes:
        Ignored for classroom_quiz (always 6).
        For whole_session, ignored — there is no cap.
        Parameter kept for interface compatibility.
    """
    if scope.scope_type == "whole_session":
        min_outcomes = _count_teachable_units(scope.cleaned_content)
        return _run_whole_session(scope, session_name, min_outcomes)

    # classroom_quiz (and any unrecognised type defaults to quiz behaviour)
    return _run_classroom_quiz(scope, session_name)