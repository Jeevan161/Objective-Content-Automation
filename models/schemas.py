"""
models/schemas.py
-----------------
Pydantic v2 output models for every agent in the pipeline.

Agent 1 – PPT Cleaning Agent      → CleaningAgentOutput
Agent 2 – Micro LO Agent          → MicroLOAgentOutput
Agent 3 – Reading Material Agent  → ReadingMaterialAgentOutput
"""

from __future__ import annotations

from typing import Any, List, Optional
from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Shared primitives
# ---------------------------------------------------------------------------

class DetectedMarkers(BaseModel):
    agenda_marker_found: bool
    after_agenda_marker_found: bool
    quiz_time_count: int


class SessionMetadata(BaseModel):
    session_title: str
    detected_markers: DetectedMarkers
    cleaning_status: str  # "success" | "failed"


# ---------------------------------------------------------------------------
# Agent 1 – Cleaning Agent
# ---------------------------------------------------------------------------

class CleanedScope(BaseModel):
    scope_id: str
    scope_type: str  # "whole_session" | "classroom_quiz"
    start_marker: str
    end_marker: str
    raw_scope_summary: str
    cleaned_content: str
    concepts_detected: List[str] = Field(default_factory=list)
    commands_detected: List[str] = Field(default_factory=list)
    code_blocks_detected: List[str] = Field(default_factory=list)
    removed_items: List[str] = Field(default_factory=list)
    flagged_items: List[str] = Field(default_factory=list)

    @field_validator("code_blocks_detected", mode="before")
    @classmethod
    def normalize_code_blocks_detected(cls, value: Any) -> List[str]:
        """
        Allow LLM outputs that return structured code blocks (dicts) instead of strings.
        """
        if value is None:
            return []

        items = value if isinstance(value, list) else [value]
        normalized: List[str] = []

        for item in items:
            if isinstance(item, str):
                normalized.append(item)
                continue

            if isinstance(item, dict):
                language = item.get("code_language") or item.get("language")
                snippet = (
                    item.get("code_snippet")
                    or item.get("code")
                    or item.get("snippet")
                    or item.get("content")
                )
                if isinstance(snippet, str) and snippet.strip():
                    normalized.append(f"[{language}]\\n{snippet}" if language else snippet)
                else:
                    normalized.append(str(item))
                continue

            normalized.append(str(item))

        return normalized


class ClassroomQuizScope(CleanedScope):
    quiz_label: str  # e.g. "Classroom Quiz A"


class ScopeValidation(BaseModel):
    whole_session_ends_at_last_quiz_time: bool
    classroom_quiz_scopes_created: bool
    content_after_last_quiz_removed: bool
    no_cross_scope_content_movement: bool


class CleaningAgentOutput(BaseModel):
    session_metadata: SessionMetadata
    whole_session_scope: CleanedScope
    classroom_quiz_scopes: List[ClassroomQuizScope] = Field(default_factory=list)
    global_removed_items: List[str] = Field(default_factory=list)
    global_flagged_items: List[str] = Field(default_factory=list)
    scope_validation: ScopeValidation


# ---------------------------------------------------------------------------
# Agent 2 – Micro Learning Outcome Agent
# ---------------------------------------------------------------------------

BloomCategory = str   # definition | recall | understanding | apply | compare | debug
BloomLevel    = str   # remember | understand | apply | analyze
SkillType     = str   # conceptual_definition | factual_recall | command_recall | …


class MicroLearningOutcome(BaseModel):
    outcome: str
    bloom_category: BloomCategory
    bloom_level: BloomLevel
    skill_type: SkillType
    concept: str
    sub_concept: Optional[str] = None        # LLM occasionally returns null
    description: str
    learner_action: str
    syntax: Optional[str] = None
    source_scope: str
    justification: Optional[str] = None      # LLM occasionally returns null
    source_evidence: Optional[str] = None    # LLM occasionally returns null


class CoverageSummary(BaseModel):
    total_outcomes: int
    definition_count: int
    recall_count: int
    understanding_count: int
    apply_count: int
    compare_count: int
    debug_count: int
    concepts_covered: List[str] = Field(default_factory=list)
    sub_concepts_covered: List[str] = Field(default_factory=list)
    concepts_with_apply_level: List[str] = Field(default_factory=list)
    concepts_with_debug_level: List[str] = Field(default_factory=list)


class LOValidation(BaseModel):
    all_outcomes_from_cleaned_content: bool
    no_external_concepts_added: bool
    duplicates_removed: bool
    scope_preserved: bool
    only_supported_bloom_categories_used: bool
    assessment_usage_field_removed: bool


class MicroLOAgentOutput(BaseModel):
    scope_id: str
    scope_type: str
    micro_learning_outcomes: List[MicroLearningOutcome] = Field(default_factory=list)
    coverage_summary: CoverageSummary
    validation: LOValidation


# ---------------------------------------------------------------------------
# Agent 3 – Reading Material Agent
# ---------------------------------------------------------------------------

class RMValidation(BaseModel):
    only_used_given_scope: bool
    no_external_concepts_added: bool
    all_major_concepts_covered: bool


class ReadingMaterialAgentOutput(BaseModel):
    scope_id: str
    title: str
    reading_material: str
    covered_learning_outcomes: List[str] = Field(default_factory=list)
    validation: RMValidation
