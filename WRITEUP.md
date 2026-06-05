# Writeup

## Architecture

The app uses a compact SEC-first pipeline. `scripts/fetch_sec_data.py` downloads public EDGAR submissions, SEC XBRL company facts, and filing HTML for NVDA, AMD, INTC, QCOM, and TXN. `src/sec_fetch.py` builds three cached files: extracted numeric facts, filing source inventory, and narrative chunks. `src/data_model.py` computes derived metrics from the extracted facts: revenue growth, margins, free cash flow, and debt-to-equity. `src/rag.py` handles query rewriting, lexical retrieval, refusal checks, metric-tool answers, and optional LangChain/OpenAI synthesis. `app.py` presents charts, source audits, narrative linkage, Q&A, and evaluation results.

The design intentionally separates metric answers from narrative retrieval. If a user asks “highest revenue in 2024,” the system calculates from the table instead of hoping retrieval ranks the right row. Retrieval is then used for supporting narrative context and broader filing questions.

## Evaluation And Trust

The current labeled set has 6 questions: 4 answerable and 2 intentionally unanswerable. Current results are 100% answer correctness, 100% citation presence/accuracy proxy, and 0% hallucination rate on the unanswerable subset. I would not yet put this in front of an executive without caveats. The first fix would be expanding evaluation with hand-checked filing-page evidence, conflict/restatement cases, and more unit-normalization tests.

## Most Interesting Insight

The biggest separation is NVIDIA’s fiscal 2024 breakout: revenue reached $60.9B, up about 126% year over year, with operating margin around 54.1%. Over fiscal 2021-2024, NVIDIA’s revenue CAGR in this dataset is about 54.0%, while Intel’s is about -12.4%. I am confident in the direction and magnitude because the revenue inputs come directly from SEC XBRL facts and link back to each company’s 10-K accession.

## Failure Found

The first evaluation run exposed two issues. First, plain lexical retrieval ranked irrelevant metric rows for some analytical questions, so I added a metric-analysis tool before narrative retrieval. Second, I initially labeled Qualcomm as the expected 2024 debt-to-equity leader, but the extracted data showed Texas Instruments at about 0.80x. I corrected the evaluation label rather than forcing the answer to fit the expectation.

## AI Tooling

I used AI coding assistance to scaffold the Streamlit app, data loader, and evaluation loop, but I overrode it where traceability mattered. One specific override was replacing generic RAG-only answers with deterministic metric calculations for comparison questions, because the first evaluation showed retrieval alone could cite the wrong row.

## Framework Help And Friction

LangChain helps in the optional LLM synthesis path by making the prompt/model chain explicit. For the core metric calculations, I deliberately dropped down to raw pandas and local retrieval because financial comparisons need reproducible formulas, not opaque model reasoning. The main friction was that framework abstractions are useful for text synthesis but less helpful for exact SEC fact selection, source lineage, and formula audits.
