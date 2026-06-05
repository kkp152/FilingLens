from __future__ import annotations

import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from typing import Iterable

import pandas as pd

from src.data_model import METRIC_LABELS, format_percent, metric_display_value, metric_source


STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how", "in", "is", "it",
    "of", "on", "or", "over", "show", "that", "the", "their", "to", "was", "were", "what",
    "when", "which", "who", "with",
}

UNANSWERABLE_PATTERNS = [
    r"\bstock price\b",
    r"\bshare price\b",
    r"\bnext year\b",
    r"\bforecast\b",
    r"\bguidance\b",
    r"\bmarket cap\b",
    r"\bpage number\b",
]

COMPANY_ALIASES = {
    "nvidia": "NVDA",
    "nvda": "NVDA",
    "advanced micro devices": "AMD",
    "amd": "AMD",
    "intel": "INTC",
    "intc": "INTC",
    "qualcomm": "QCOM",
    "qcom": "QCOM",
    "texas instruments": "TXN",
    "txn": "TXN",
}

METRIC_ALIASES = {
    "revenue growth": "revenue_growth_yoy",
    "sales": "revenue",
    "revenue": "revenue",
    "gross profit": "gross_profit",
    "operating income": "operating_income",
    "net income": "net_income",
    "operating cash flow": "cash_from_ops",
    "cash from operations": "cash_from_ops",
    "capital expenditures": "capex",
    "capex": "capex",
    "free cash flow": "free_cash_flow",
    "fcf": "free_cash_flow",
    "gross margin": "gross_margin",
    "operating margin": "operating_margin",
    "net margin": "net_margin",
    "debt to equity": "debt_to_equity",
    "leverage": "debt_to_equity",
}


@dataclass
class RetrievedContext:
    id: str
    text: str
    source_label: str
    source_url: str
    score: float
    kind: str


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS and len(t) > 1]


def rewrite_query(question: str) -> str:
    lower = question.lower()
    expansions = []
    if "margin" in lower:
        expansions.extend(["gross margin operating margin net margin profitability"])
    if "cash" in lower or "fcf" in lower:
        expansions.extend(["operating cash flow capital expenditures free cash flow"])
    if "debt" in lower or "leverage" in lower:
        expansions.extend(["long term debt stockholders equity debt to equity"])
    if "nvidia" in lower:
        expansions.append("NVDA data center accelerated computing")
    if "intel" in lower:
        expansions.append("INTC client data center foundry")
    return " ".join([question, *expansions])


def _metric_contexts(metrics: pd.DataFrame) -> list[dict]:
    contexts = []
    core_metrics = [
        "revenue",
        "gross_profit",
        "operating_income",
        "net_income",
        "cash_from_ops",
        "capex",
        "free_cash_flow",
        "gross_margin",
        "operating_margin",
        "net_margin",
        "revenue_growth_yoy",
        "debt_to_equity",
    ]
    for _, row in metrics.iterrows():
        values = []
        for metric in core_metrics:
            value = row.get(metric)
            if value is not None and not pd.isna(value):
                values.append(f"{METRIC_LABELS[metric]}: {metric_display_value(metric, value)}")
        text = (
            f"{row['ticker']} {int(row['fiscal_year'])} financial metrics. "
            + "; ".join(values)
            + ". Figures are from SEC XBRL company facts or computed from those facts."
        )
        contexts.append(
            {
                "id": f"{row['ticker']}-{int(row['fiscal_year'])}-metrics",
                "text": text,
                "source_label": f"{row['ticker']} FY{int(row['fiscal_year'])} 10-K metrics",
                "source_url": row["source_url"],
                "kind": "metric",
                "row": row,
            }
        )
    return contexts


def build_corpus(metrics: pd.DataFrame, documents: list[dict]) -> list[dict]:
    narrative = [
        {
            "id": doc["id"],
            "text": doc["text"],
            "source_label": doc["source_label"],
            "source_url": doc["source_url"],
            "kind": "narrative",
            "row": None,
        }
        for doc in documents
    ]
    return _metric_contexts(metrics) + narrative


def _find_ticker(question: str) -> str | None:
    lower = question.lower()
    for alias, ticker in sorted(COMPANY_ALIASES.items(), key=lambda item: len(item[0]), reverse=True):
        if alias in lower:
            return ticker
    return None


def _find_metric(question: str) -> str | None:
    lower = question.lower()
    for alias, metric in sorted(METRIC_ALIASES.items(), key=lambda item: len(item[0]), reverse=True):
        if alias in lower:
            return metric
    return None


def _years(question: str) -> list[int]:
    return [int(year) for year in re.findall(r"\b20[0-9]{2}\b", question)]


def analytical_answer(question: str, metrics: pd.DataFrame) -> str | None:
    lower = question.lower()
    metric = _find_metric(question)
    years = _years(question)
    ticker = _find_ticker(question)
    if metric is None:
        return None

    if ("highest" in lower or "largest" in lower or "best" in lower) and years:
        year = years[-1]
        subset = metrics[metrics["fiscal_year"] == year].dropna(subset=[metric])
        if subset.empty:
            return f"I cannot answer that because {METRIC_LABELS.get(metric, metric)} is missing for fiscal {year}."
        winner = subset.sort_values(metric, ascending=False).iloc[0]
        return (
            f"{winner['ticker']} had the highest {METRIC_LABELS.get(metric, metric).lower()} in fiscal {year}: "
            f"{metric_display_value(metric, winner[metric])}. "
            f"Citation: {winner['ticker']} FY{year} 10-K metrics ({winner['source_url']}). "
            f"Source detail: {metric_source(winner, metric)}"
        )

    if ("lowest" in lower or "smallest" in lower or "worst" in lower) and years:
        year = years[-1]
        subset = metrics[metrics["fiscal_year"] == year].dropna(subset=[metric])
        if subset.empty:
            return f"I cannot answer that because {METRIC_LABELS.get(metric, metric)} is missing for fiscal {year}."
        loser = subset.sort_values(metric, ascending=True).iloc[0]
        return (
            f"{loser['ticker']} had the lowest {METRIC_LABELS.get(metric, metric).lower()} in fiscal {year}: "
            f"{metric_display_value(metric, loser[metric])}. "
            f"Citation: {loser['ticker']} FY{year} 10-K metrics ({loser['source_url']}). "
            f"Source detail: {metric_source(loser, metric)}"
        )

    if ticker and len(years) >= 2 and any(word in lower for word in ["change", "changed", "increase", "decrease", "from"]):
        start_year, end_year = years[0], years[-1]
        start = metrics[(metrics["ticker"] == ticker) & (metrics["fiscal_year"] == start_year)]
        end = metrics[(metrics["ticker"] == ticker) & (metrics["fiscal_year"] == end_year)]
        if start.empty or end.empty:
            return "I cannot answer that because one of the requested years is missing."
        start_row, end_row = start.iloc[0], end.iloc[0]
        delta = end_row[metric] - start_row[metric]
        if pd.isna(delta):
            return f"I cannot answer that because {METRIC_LABELS.get(metric, metric)} is missing for one of those years."
        delta_text = format_percent(delta) + " points" if "margin" in metric or metric == "revenue_growth_yoy" else metric_display_value(metric, delta)
        return (
            f"{ticker}'s {METRIC_LABELS.get(metric, metric).lower()} changed from "
            f"{metric_display_value(metric, start_row[metric])} in fiscal {start_year} to "
            f"{metric_display_value(metric, end_row[metric])} in fiscal {end_year}, a change of {delta_text}. "
            f"Citations: {ticker} FY{start_year} and FY{end_year} 10-K metrics "
            f"({start_row['source_url']}; {end_row['source_url']}). "
            f"Source detail: {metric_source(end_row, metric)}"
        )

    if ticker and years:
        year = years[-1]
        row = metrics[(metrics["ticker"] == ticker) & (metrics["fiscal_year"] == year)]
        if row.empty:
            return "I cannot answer that because the requested company-year is missing."
        row = row.iloc[0]
        if pd.isna(row[metric]):
            return f"I cannot answer that because {METRIC_LABELS.get(metric, metric)} is missing for {ticker} fiscal {year}."
        return (
            f"{ticker}'s fiscal {year} {METRIC_LABELS.get(metric, metric).lower()} was "
            f"{metric_display_value(metric, row[metric])}. "
            f"Citation: {ticker} FY{year} 10-K metrics ({row['source_url']}). "
            f"Source detail: {metric_source(row, metric)}"
        )

    return None


def retrieve(question: str, corpus: list[dict], top_k: int = 6) -> list[RetrievedContext]:
    rewritten = rewrite_query(question)
    q_counts = Counter(tokenize(rewritten))
    scored = []
    for item in corpus:
        d_counts = Counter(tokenize(item["text"]))
        overlap = sum(q_counts[t] * d_counts.get(t, 0) for t in q_counts)
        norm = math.sqrt(sum(v * v for v in q_counts.values())) * math.sqrt(sum(v * v for v in d_counts.values()))
        score = overlap / norm if norm else 0.0
        ticker_boost = 0.05 if any(ticker.lower() in question.lower() for ticker in ["nvda", "amd", "intc", "qcom", "txn"]) else 0
        scored.append((score + ticker_boost, item))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [
        RetrievedContext(
            id=item["id"],
            text=item["text"],
            source_label=item["source_label"],
            source_url=item["source_url"],
            score=score,
            kind=item["kind"],
        )
        for score, item in scored[:top_k]
        if score > 0
    ]


def should_refuse(question: str, contexts: Iterable[RetrievedContext]) -> tuple[bool, str]:
    lower = question.lower()
    if any(re.search(pattern, lower) for pattern in UNANSWERABLE_PATTERNS):
        return True, "That question requires data outside the cached 10-K filings and SEC XBRL facts."
    contexts = list(contexts)
    if not contexts or contexts[0].score < 0.04:
        return True, "I could not find enough support in the filing corpus to answer without guessing."
    return False, ""


def deterministic_answer(question: str, contexts: list[RetrievedContext]) -> str:
    refuse, reason = should_refuse(question, contexts)
    if refuse:
        return f"I cannot answer that from the loaded filings. {reason}"

    metric_contexts = [ctx for ctx in contexts if ctx.kind == "metric"]
    narrative_contexts = [ctx for ctx in contexts if ctx.kind == "narrative"]
    lines = ["Based on the retrieved filing evidence:"]
    for ctx in metric_contexts[:3]:
        lines.append(f"- {ctx.text}")
    for ctx in narrative_contexts[:2]:
        snippet = ctx.text[:420].rsplit(" ", 1)[0]
        lines.append(f"- Management context from {ctx.source_label}: {snippet}.")
    lines.append("Citations: " + "; ".join(f"{ctx.source_label}" for ctx in contexts[:4]))
    return "\n".join(lines)


def openai_answer(question: str, contexts: list[RetrievedContext]) -> str:
    refuse, reason = should_refuse(question, contexts)
    if refuse:
        return f"I cannot answer that from the loaded filings. {reason}"
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return deterministic_answer(question, contexts)

    context_text = "\n\n".join(
        f"[{idx}] {ctx.source_label}\nURL: {ctx.source_url}\n{ctx.text}"
        for idx, ctx in enumerate(contexts, start=1)
    )
    system_prompt = (
        "You answer financial-analysis questions using only the supplied SEC filing context. "
        "Every numerical claim must cite bracketed source numbers. Refuse if the context is insufficient."
    )
    user_prompt = f"Question: {question}\n\nContext:\n{context_text}"
    try:
        from langchain_core.prompts import ChatPromptTemplate
        from langchain_openai import ChatOpenAI

        prompt = ChatPromptTemplate.from_messages([("system", system_prompt), ("user", "{input}")])
        model = ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"), api_key=api_key, temperature=0)
        response = (prompt | model).invoke({"input": user_prompt})
        return response.content
    except Exception:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        response = client.responses.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
            input=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.output_text


def answer_question(question: str, metrics: pd.DataFrame, documents: list[dict], use_openai: bool = False) -> tuple[str, list[RetrievedContext]]:
    corpus = build_corpus(metrics, documents)
    contexts = retrieve(question, corpus, top_k=6)
    refused, reason = should_refuse(question, contexts)
    if refused:
        return f"I cannot answer that from the loaded filings. {reason}", contexts

    analytical = analytical_answer(question, metrics)
    if analytical:
        return analytical, contexts
    if use_openai:
        return openai_answer(question, contexts), contexts
    return deterministic_answer(question, contexts), contexts


def source_audit(metrics: pd.DataFrame, ticker: str, fiscal_year: int, metric: str) -> str:
    row = metrics[(metrics["ticker"] == ticker) & (metrics["fiscal_year"] == fiscal_year)]
    if row.empty:
        return "No matching row."
    return metric_source(row.iloc[0], metric)
