from __future__ import annotations

import streamlit as st


def apply_styles() -> None:
    st.markdown(
        """
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap');

            :root {
                --ink: #1f2937;
                --muted: #5b6472;
                --brand: #0f766e;
                --brand-soft: #e6fffa;
                --accent: #f59e0b;
                --surface: #ffffff;
                --surface-alt: #f8fafc;
                --border: #d1d5db;
            }

            .stApp {
                background:
                    radial-gradient(circle at 10% 10%, #eefaf6 0%, transparent 35%),
                    radial-gradient(circle at 90% 0%, #fff7e6 0%, transparent 30%),
                    linear-gradient(180deg, #f7fafc 0%, #edf3f7 100%);
            }

            .hero-card {
                background: linear-gradient(125deg, #0f766e 0%, #155e75 55%, #0b3d4f 100%);
                border-radius: 18px;
                padding: 1.1rem 1.25rem;
                color: #ffffff;
                border: 1px solid rgba(255, 255, 255, 0.18);
                box-shadow: 0 10px 28px rgba(8, 47, 73, 0.18);
                margin-bottom: 1rem;
            }

            .hero-title {
                font-family: 'Space Grotesk', sans-serif;
                font-size: 1.5rem;
                font-weight: 700;
                margin: 0;
                letter-spacing: 0.2px;
            }

            .hero-subtitle {
                font-family: 'IBM Plex Sans', sans-serif;
                margin-top: 0.35rem;
                margin-bottom: 0;
                opacity: 0.94;
                font-size: 0.95rem;
            }

            div[data-testid="stMetric"] {
                border: 1px solid var(--border);
                border-radius: 12px;
                padding: 0.65rem 0.8rem;
                background: var(--surface);
                box-shadow: 0 2px 12px rgba(15, 23, 42, 0.05);
            }

            div[data-testid="stExpander"] {
                border: 1px solid var(--border);
                border-radius: 12px;
                background: var(--surface);
            }

            .note-card {
                border: 1px solid var(--border);
                border-radius: 10px;
                background: var(--surface-alt);
                padding: 0.75rem 0.9rem;
                color: var(--ink);
                font-family: 'IBM Plex Sans', sans-serif;
                margin-bottom: 0.65rem;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_hero() -> None:
    st.markdown(
        """
        <div class="hero-card">
            <p class="hero-title">PPT Content Pipeline Studio</p>
            <p class="hero-subtitle">Paste or upload PPT text, run the 3-agent pipeline, and inspect every step with clear, structured details.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

