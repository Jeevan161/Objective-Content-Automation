# PPT Content Pipeline

End-to-end pipeline that turns raw PPT text into structured learning content.

```
PPT text
  │
  ▼
[1] cleaning_agent      →  CleaningAgentOutput      (cleaned_ppt.json)
  │
  ├─ whole_session_scope ──▶ [2] micro_lo_agent  →  MicroLOAgentOutput
  │                                   │
  │                                   ▼
  │                          [3] reading_material_agent  →  ReadingMaterialAgentOutput
  │
  └─ classroom_quiz_scopes (A, B, …)
           │
           └─ repeat steps 2 + 3 per quiz scope
```

---

## Project Layout

```
ppt_pipeline/
├── main.py                          # CLI entrypoint
├── streamlit_app.py                 # Streamlit app entrypoint
├── requirements.txt
│
├── pipeline/
│   ├── __init__.py
│   ├── artifacts.py                 # JSON output helpers
│   └── runner.py                    # Shared pipeline orchestration
│
├── config/
│   ├── __init__.py
│   └── llm_client.py                # OpenAI-compatible proxy client
│
├── models/
│   ├── __init__.py
│   └── schemas.py                   # Pydantic v2 output models (all agents)
│
├── utils/
│   ├── __init__.py
│   └── llm_utils.py                 # call_llm, call_llm_parsed, extract_json
│
├── agents/
│   ├── __init__.py
│   ├── cleaning_agent.py            # Agent 1 – PPT cleaning
│   ├── micro_lo_agent.py            # Agent 2 – Micro learning outcomes
│   └── reading_material_agent.py   # Agent 3 – Reading material
│
├── ui/
│   ├── __init__.py
│   ├── streamlit_theme.py           # Streamlit styles and hero banner
│   └── streamlit_renderers.py       # Streamlit result rendering helpers
│
├── samples/
│   └── default_ppt_text.txt         # Example PPT text used by `main.py`
│
└── outputs/                         # Created at runtime
    ├── cleaned_ppt.json
    ├── whole_session_micro_los.json
    ├── whole_session_reading_material.json
    ├── classroom_quiz_a_micro_los.json
    ├── classroom_quiz_a_reading_material.json
    └── …
```

---

## Key Design Decisions

### Pydantic v2 output models (`models/schemas.py`)
Every agent call is validated against a typed Pydantic model via `call_llm_parsed()`.
This means:
- The pipeline will **raise a `ValidationError`** immediately if the LLM drifts from
  the expected schema, rather than propagating bad data silently.
- Downstream agents receive `.model_dump()` dicts that are guaranteed to match the schema.
- IDE auto-complete and type hints work across the whole codebase.

### Prompt → schema alignment
Each agent's system prompt mirrors its Pydantic model exactly.
If you add a field to `MicroLearningOutcome`, update `MICRO_LO_AGENT_PROMPT` too.

---

## Quick Start

```bash
pip install -r requirements.txt
python main.py
```
`main.py` uses `samples/default_ppt_text.txt` by default.

To run the interactive Streamlit UI:

```bash
streamlit run streamlit_app.py
```

To run on a different PPT text, pass it to `run_pipeline()`:

```python
from main import run_pipeline

run_pipeline(ppt_text=my_ppt_string, session_name="My_Session")
```

---

## Running Individual Agents

```python
from agents.cleaning_agent import run as clean_ppt

result = clean_ppt(ppt_text="...", session_name="demo")
print(result.session_metadata.session_title)
print(result.whole_session_scope.concepts_detected)
```

```python
from agents.micro_lo_agent import run as generate_los

los = generate_los(scope=result.whole_session_scope, session_name="demo")
print(los.coverage_summary.total_outcomes)
for lo in los.micro_learning_outcomes:
    print(lo.outcome, "→", lo.bloom_level)
```

```python
from agents.reading_material_agent import run as generate_rm

rm = generate_rm(scope=result.whole_session_scope, lo_output=los, session_name="demo")
print(rm.reading_material)
```
