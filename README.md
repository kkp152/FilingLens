# Comparative Financial Analysis Dashboard

Streamlit dashboard for comparing five US semiconductor companies using public SEC EDGAR 10-K filings and XBRL company facts:

- NVIDIA (`NVDA`)
- Advanced Micro Devices (`AMD`)
- Intel (`INTC`)
- Qualcomm (`QCOM`)
- Texas Instruments (`TXN`)

The cached dataset covers fiscal 2021-2024, giving 20 annual 10-K filings. The app extracts/source-links core financial facts, computes derived metrics, compares companies over time, connects material metric changes to filing narrative, and answers natural-language questions with citations and refusal behavior.

## What Is Included

- `app.py` - Streamlit dashboard.
- `src/sec_fetch.py` - SEC EDGAR/XBRL fetcher.
- `src/data_model.py` - metric loading, formatting, source tracing, derived calculations.
- `src/rag.py` - query rewriting, retrieval verification, refusal logic, optional LangChain/OpenAI answer synthesis.
- `scripts/fetch_sec_data.py` - rebuilds the cached SEC dataset.
- `scripts/run_evaluation.py` - runs the labeled Q&A/refusal evaluation.
- `data/metrics_raw.csv` - source-backed extracted financial facts.
- `data/documents.jsonl` - narrative chunks from filing HTML.
- `data/filing_sources.csv` - document source inventory.
- `data/evaluation_results.csv` - current evaluation output.
- `WRITEUP.md` - judgment writeup for the assignment.
- `EVALUATION.md` - evaluation summary.

## Run Locally

```bash
cd "/Users/kkp_12/Documents/New project"
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Then open the local URL Streamlit prints, usually `http://localhost:8501`.

## API Key

No API key is required for the dashboard to run. SEC EDGAR data is public and the default Q&A path uses local retrieval plus deterministic metric calculations.

An OpenAI API key is optional. If you set `OPENAI_API_KEY`, the Q&A tab enables LLM synthesis through LangChain with the retrieved filing context. Without the key, the app still answers supported analytical questions and refuses unsupported ones.

```bash
export OPENAI_API_KEY="your_key_here"
export OPENAI_MODEL="gpt-4.1-mini"  # optional
streamlit run app.py
```

Do not commit API keys to GitHub. Use environment variables locally and Streamlit secrets in deployment.

## Refresh SEC Data

The repo already includes cached data. To rebuild it:

```bash
python scripts/fetch_sec_data.py
python scripts/run_evaluation.py
```

SEC requests use a descriptive `User-Agent` in `src/sec_fetch.py`. For a real deployment, replace the placeholder contact string with your email or project contact.

## Deploy On Streamlit Community Cloud

1. Push this folder to a GitHub repository.
2. Go to [share.streamlit.io](https://share.streamlit.io/).
3. Choose the repository, branch, and `app.py` as the main file.
4. Deploy.
5. Optional: in the app settings, add a secret named `OPENAI_API_KEY` if you want LLM synthesis.

Root-level Streamlit secrets are exposed as environment variables, so the current app will read `OPENAI_API_KEY` automatically.

## Design Choices

I chose semiconductor peers because comparisons are meaningful and the filings have consistent XBRL coverage. The app favors a smaller verified metric set over broad extraction: revenue, gross profit, operating income, net income, operating cash flow, capex, free cash flow, margins, revenue growth, and debt/equity.

All raw numbers come from SEC XBRL company facts and every displayed computed metric includes formula/source detail. Narrative linkage is intentionally conservative: it surfaces relevant management text near material changes rather than asking the model to invent causal claims.
