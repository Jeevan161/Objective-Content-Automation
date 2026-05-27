"""
main.py
-------
CLI entrypoint for the PPT content pipeline.

Usage:
    python main.py
"""

from __future__ import annotations

from pathlib import Path

from pipeline.runner import PipelineResult, run_pipeline as execute_pipeline

SESSION_NAME = "Introduction_to_Django_ORM"
SAMPLE_PPT_PATH = Path(__file__).resolve().parent / "samples" / "default_ppt_text.txt"


def load_sample_ppt_text(path: Path = SAMPLE_PPT_PATH) -> str:
    return path.read_text(encoding="utf-8")


def run_pipeline(
    ppt_text: str | None = None,
    session_name: str = SESSION_NAME,
) -> PipelineResult:
    source_text = ppt_text if ppt_text is not None else load_sample_ppt_text()

    def log_status(message: str) -> None:
        print(message.replace("**", ""))

    result = execute_pipeline(
        ppt_text=source_text,
        session_name=session_name,
        status_callback=log_status,
    )

    cleaned = result.cleaned
    print(f"\nSession title: {cleaned.session_metadata.session_title}")
    print(f"Quiz markers: {cleaned.session_metadata.detected_markers.quiz_time_count}")
    print(f"Quiz scopes: {[scope.scope_id for scope in cleaned.classroom_quiz_scopes]}")

    print("Whole-session outcomes:", result.whole_session_los.coverage_summary.total_outcomes)
    print("Whole-session reading title:", result.whole_session_rm.title)

    for quiz_result in result.quiz_results:
        print(f"\n{quiz_result.scope.quiz_label}")
        print("  outcomes:", quiz_result.los.coverage_summary.total_outcomes)
        print("  reading title:", quiz_result.rm.title)

    print("\n✅ Pipeline complete. All outputs in ./outputs/")
    return result


if __name__ == "__main__":
    run_pipeline()
