from __future__ import annotations

from typing import Any

import streamlit as st

from pipeline.artifacts import to_json
from pipeline.runner import PipelineResult


def render_scope_card(scope: Any) -> None:
    st.markdown(
        f"""
        <div class="note-card">
            <b>{scope.scope_id}</b><br/>
            Type: {scope.scope_type}<br/>
            Start marker: {scope.start_marker}<br/>
            End marker: {scope.end_marker}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_lo_table(lo_output: Any) -> None:
    rows = [
        {
            "outcome": lo.outcome,
            "bloom_category": lo.bloom_category,
            "bloom_level": lo.bloom_level,
            "concept": lo.concept,
            "learner_action": lo.learner_action,
            "skill_type": lo.skill_type,
        }
        for lo in lo_output.micro_learning_outcomes
    ]
    st.dataframe(rows, use_container_width=True, hide_index=True)


def render_results(results: PipelineResult) -> None:
    cleaned = results.cleaned
    ws_los = results.whole_session_los
    ws_rm = results.whole_session_rm
    quizzes = results.quiz_results
    output_files = results.output_files

    st.subheader("Pipeline Summary")
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Session title", cleaned.session_metadata.session_title or "N/A")
    col2.metric("Quiz markers", cleaned.session_metadata.detected_markers.quiz_time_count)
    col3.metric("Quiz scopes", len(cleaned.classroom_quiz_scopes))
    col4.metric("Whole-session LOs", ws_los.coverage_summary.total_outcomes)
    col5.metric("Runtime", f"{results.total_runtime_sec}s")

    st.dataframe(results.trace_rows, use_container_width=True, hide_index=True)

    tabs = st.tabs(["Cleaning", "Whole Session", "Classroom Quizzes", "Raw JSON"])

    with tabs[0]:
        st.markdown("#### Session metadata")
        st.json(cleaned.session_metadata.model_dump())

        st.markdown("#### Whole-session scope")
        render_scope_card(cleaned.whole_session_scope)

        with st.expander("Whole-session cleaned content", expanded=True):
            st.markdown(cleaned.whole_session_scope.cleaned_content)

        with st.expander("Whole-session extracted details"):
            c1, c2 = st.columns(2)
            c1.write("Concepts detected")
            c1.write(cleaned.whole_session_scope.concepts_detected)
            c2.write("Commands detected")
            c2.write(cleaned.whole_session_scope.commands_detected)
            st.write("Code blocks detected")
            st.write(cleaned.whole_session_scope.code_blocks_detected)

        with st.expander("Global removals and flags"):
            st.write("Global removed items")
            st.write(cleaned.global_removed_items)
            st.write("Global flagged items")
            st.write(cleaned.global_flagged_items)

    with tabs[1]:
        st.markdown("#### Whole-session micro learning outcomes")
        st.json(ws_los.coverage_summary.model_dump())
        render_lo_table(ws_los)

        st.markdown("#### Whole-session reading material")
        st.markdown(f"**Title:** {ws_rm.title}")
        with st.expander("Reading material", expanded=True):
            st.markdown(ws_rm.reading_material)
        with st.expander("Validation"):
            st.json(ws_rm.validation.model_dump())

    with tabs[2]:
        if not quizzes:
            st.info("No classroom quiz scopes were generated from this input.")
        for index, item in enumerate(quizzes, start=1):
            with st.expander(f"{index}. {item.scope.quiz_label}", expanded=(index == 1)):
                render_scope_card(item.scope)
                st.markdown("**Coverage summary**")
                st.json(item.los.coverage_summary.model_dump())
                render_lo_table(item.los)
                st.markdown(f"**Reading title:** {item.rm.title}")
                st.markdown(item.rm.reading_material)

    with tabs[3]:
        st.markdown("#### Output files")
        st.code("\n".join(output_files), language="text")

        with st.expander("cleaned_ppt.json"):
            st.code(to_json(cleaned.model_dump()), language="json")
        with st.expander("whole_session_micro_los.json"):
            st.code(to_json(ws_los.model_dump()), language="json")
        with st.expander("whole_session_reading_material.json"):
            st.code(to_json(ws_rm.model_dump()), language="json")

        for quiz_item in quizzes:
            scope_id = quiz_item.scope.scope_id
            with st.expander(f"{scope_id}_micro_los.json"):
                st.code(to_json(quiz_item.los.model_dump()), language="json")
            with st.expander(f"{scope_id}_reading_material.json"):
                st.code(to_json(quiz_item.rm.model_dump()), language="json")

