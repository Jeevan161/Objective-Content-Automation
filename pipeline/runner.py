from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Callable

import agents.cleaning_agent as cleaning_agent
import agents.micro_lo_agent as micro_lo_agent
import agents.reading_material_agent as reading_material_agent
from models.schemas import (
    ClassroomQuizScope,
    CleaningAgentOutput,
    MicroLOAgentOutput,
    ReadingMaterialAgentOutput,
)
from pipeline.artifacts import DEFAULT_OUTPUT_DIR, save_json

StatusCallback = Callable[[str], None]


@dataclass
class StepTrace:
    step: str
    status: str
    duration_sec: float
    error: str | None = None

    def as_dict(self) -> dict[str, str | float]:
        payload: dict[str, str | float] = {
            "step": self.step,
            "status": self.status,
            "duration_sec": self.duration_sec,
        }
        if self.error:
            payload["error"] = self.error
        return payload


@dataclass
class QuizPipelineResult:
    scope: ClassroomQuizScope
    los: MicroLOAgentOutput
    rm: ReadingMaterialAgentOutput


@dataclass
class PipelineResult:
    cleaned: CleaningAgentOutput
    whole_session_los: MicroLOAgentOutput
    whole_session_rm: ReadingMaterialAgentOutput
    quiz_results: list[QuizPipelineResult]
    trace: list[StepTrace]
    output_files: list[str]

    @property
    def trace_rows(self) -> list[dict[str, str | float]]:
        return [item.as_dict() for item in self.trace]

    @property
    def total_runtime_sec(self) -> float:
        return round(sum(item.duration_sec for item in self.trace), 2)


def run_pipeline(
    ppt_text: str,
    session_name: str,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    persist_outputs: bool = True,
    status_callback: StatusCallback | None = None,
) -> PipelineResult:
    trace: list[StepTrace] = []
    output_files: list[str] = []

    def emit(message: str) -> None:
        if status_callback:
            status_callback(message)

    def timed_step(step_label: str, fn):
        start = perf_counter()
        emit(f"Running: **{step_label}**")
        try:
            result = fn()
            elapsed = round(perf_counter() - start, 2)
            trace.append(
                StepTrace(
                    step=step_label,
                    status="success",
                    duration_sec=elapsed,
                )
            )
            emit(f"Completed: **{step_label}** ({elapsed:.2f}s)")
            return result
        except Exception as exc:
            elapsed = round(perf_counter() - start, 2)
            trace.append(
                StepTrace(
                    step=step_label,
                    status="failed",
                    duration_sec=elapsed,
                    error=str(exc),
                )
            )
            raise

    def persist(data: dict, filename: str) -> None:
        if not persist_outputs:
            return
        path = save_json(data=data, filename=filename, output_dir=output_dir)
        output_files.append(str(path))

    cleaned = timed_step(
        "Step 1/3 - Clean PPT scope",
        lambda: cleaning_agent.run(ppt_text, session_name),
    )
    persist(cleaned.model_dump(), "cleaned_ppt.json")

    ws_los = timed_step(
        "Step 2/3 - Generate whole-session micro learning outcomes",
        lambda: micro_lo_agent.run(cleaned.whole_session_scope, session_name),
    )
    persist(ws_los.model_dump(), "whole_session_micro_los.json")

    ws_rm = timed_step(
        "Step 3/3 - Generate whole-session reading material",
        lambda: reading_material_agent.run(cleaned.whole_session_scope, ws_los, session_name),
    )
    persist(ws_rm.model_dump(), "whole_session_reading_material.json")

    quiz_results: list[QuizPipelineResult] = []
    for quiz_scope in cleaned.classroom_quiz_scopes:
        scope_id = quiz_scope.scope_id

        quiz_los = timed_step(
            f"Quiz scope - {quiz_scope.quiz_label} - Micro LOs",
            lambda q=quiz_scope: micro_lo_agent.run(q, session_name),
        )
        persist(quiz_los.model_dump(), f"{scope_id}_micro_los.json")

        quiz_rm = timed_step(
            f"Quiz scope - {quiz_scope.quiz_label} - Reading material",
            lambda q=quiz_scope, l=quiz_los: reading_material_agent.run(q, l, session_name),
        )
        persist(quiz_rm.model_dump(), f"{scope_id}_reading_material.json")

        quiz_results.append(
            QuizPipelineResult(scope=quiz_scope, los=quiz_los, rm=quiz_rm)
        )

    return PipelineResult(
        cleaned=cleaned,
        whole_session_los=ws_los,
        whole_session_rm=ws_rm,
        quiz_results=quiz_results,
        trace=trace,
        output_files=output_files,
    )

