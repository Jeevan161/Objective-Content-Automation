from __future__ import annotations

import streamlit as st

from pipeline.runner import run_pipeline
from ui.streamlit_renderers import render_results
from ui.streamlit_theme import apply_styles, render_hero


def main() -> None:
    st.set_page_config(
        page_title="PPT Content Pipeline Studio",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    apply_styles()
    render_hero()

    st.sidebar.header("How It Works")
    st.sidebar.write("1. Clean the PPT text into validated scopes.")
    st.sidebar.write("2. Generate micro learning outcomes per scope.")
    st.sidebar.write("3. Generate reading material using scope + LOs.")
    st.sidebar.write("4. Save each artifact as JSON in `outputs/`.")

    if "ppt_text" not in st.session_state:
        st.session_state.ppt_text = ""

    st.subheader("Input")
    left, right = st.columns([2, 1])

    with left:
        session_name = st.text_input("Session name", value="Introduction_to_Django_ORM")

    with right:
        uploaded_file = st.file_uploader("Upload PPT text file (.txt)", type=["txt"])

    if uploaded_file is not None:
        st.session_state.ppt_text = uploaded_file.getvalue().decode("utf-8", errors="ignore")
        st.success("Loaded text from uploaded file.")

    st.text_area(
        "Paste PPT text",
        key="ppt_text",
        height=310,
        placeholder="Paste the raw text extracted from PPT slides...",
    )

    run_clicked = st.button("Run Pipeline", type="primary", use_container_width=True)

    if run_clicked:
        if not st.session_state.ppt_text.strip():
            st.error("Please provide PPT text using paste or file upload before running.")
            return

        with st.status("Executing content pipeline...", expanded=True) as status_box:
            try:
                result = run_pipeline(
                    ppt_text=st.session_state.ppt_text,
                    session_name=session_name.strip() or "Session",
                    status_callback=status_box.write,
                )
                status_box.update(
                    label="Pipeline completed successfully",
                    state="complete",
                    expanded=False,
                )
                st.session_state.last_results = result
            except Exception as exc:
                status_box.update(label="Pipeline failed", state="error", expanded=True)
                st.error("The pipeline stopped due to an error.")
                st.exception(exc)
                return

    last_results = st.session_state.get("last_results")
    if last_results is not None:
        render_results(last_results)


if __name__ == "__main__":
    main()
