from __future__ import annotations

import os

import pandas as pd
import plotly.express as px
import streamlit as st

from src.data_model import (
    METRIC_LABELS,
    format_money,
    format_percent,
    load_documents,
    load_metrics,
    load_sources,
    material_changes,
    metric_display_value,
    metric_source,
)
from src.rag import answer_question


st.set_page_config(page_title="Comparative Financial Analysis Dashboard", layout="wide")


@st.cache_data
def cached_data():
    return load_metrics(), load_documents(), load_sources()


def find_narrative(documents: list[dict], ticker: str, fiscal_year: int, query_terms: list[str]) -> dict | None:
    candidates = [doc for doc in documents if doc["ticker"] == ticker and doc["fiscal_year"] == fiscal_year]
    scored = []
    for doc in candidates:
        lower = doc["text"].lower()
        score = sum(term in lower for term in query_terms)
        scored.append((score, doc))
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[0][1] if scored and scored[0][0] > 0 else (candidates[0] if candidates else None)


def metric_chart(df: pd.DataFrame, metric: str, title: str):
    plot_df = df.dropna(subset=[metric]).copy()
    if metric in {"gross_margin", "operating_margin", "net_margin", "revenue_growth_yoy"}:
        plot_df[metric] = plot_df[metric] * 100
        labels = {metric: f"{title} (%)", "fiscal_year": "Fiscal year"}
    elif metric in {"revenue", "gross_profit", "operating_income", "net_income", "free_cash_flow"}:
        plot_df[metric] = plot_df[metric] / 1_000_000_000
        labels = {metric: f"{title} ($B)", "fiscal_year": "Fiscal year"}
    else:
        labels = {metric: title, "fiscal_year": "Fiscal year"}
    return px.line(
        plot_df,
        x="fiscal_year",
        y=metric,
        color="ticker",
        markers=True,
        labels=labels,
        title=title,
    )


metrics, documents, sources = cached_data()

st.title("Comparative Financial Analysis Dashboard")
st.caption("SEC 10-K filings and XBRL facts for NVDA, AMD, INTC, QCOM, and TXN, fiscal 2021-2024.")

with st.sidebar:
    st.header("Filters")
    selected_tickers = st.multiselect(
        "Companies",
        sorted(metrics["ticker"].unique()),
        default=sorted(metrics["ticker"].unique()),
    )
    selected_years = st.multiselect(
        "Fiscal years",
        sorted(metrics["fiscal_year"].unique()),
        default=sorted(metrics["fiscal_year"].unique()),
    )
    selected_metric = st.selectbox(
        "Primary metric",
        [
            "revenue",
            "revenue_growth_yoy",
            "operating_margin",
            "net_margin",
            "free_cash_flow",
            "debt_to_equity",
        ],
        format_func=lambda value: METRIC_LABELS[value],
    )

filtered = metrics[metrics["ticker"].isin(selected_tickers) & metrics["fiscal_year"].isin(selected_years)]

tab_overview, tab_changes, tab_qa, tab_sources, tab_eval = st.tabs(
    ["Overview", "Narrative Linkage", "Ask Filings", "Sources", "Evaluation"]
)

with tab_overview:
    latest_year = int(filtered["fiscal_year"].max())
    latest = filtered[filtered["fiscal_year"] == latest_year]
    c1, c2, c3, c4 = st.columns(4)
    revenue_leader = latest.dropna(subset=["revenue"]).sort_values("revenue", ascending=False).iloc[0]
    margin_leader = latest.dropna(subset=["operating_margin"]).sort_values("operating_margin", ascending=False).iloc[0]
    fcf_leader = latest.dropna(subset=["free_cash_flow"]).sort_values("free_cash_flow", ascending=False).iloc[0]
    leverage_high = latest.dropna(subset=["debt_to_equity"]).sort_values("debt_to_equity", ascending=False).iloc[0]
    c1.metric("Revenue leader", revenue_leader["ticker"], format_money(revenue_leader["revenue"]))
    c2.metric("Operating margin leader", margin_leader["ticker"], format_percent(margin_leader["operating_margin"]))
    c3.metric("FCF leader", fcf_leader["ticker"], format_money(fcf_leader["free_cash_flow"]))
    c4.metric("Highest debt/equity", leverage_high["ticker"], f"{leverage_high['debt_to_equity']:.2f}x")

    st.plotly_chart(metric_chart(filtered, selected_metric, METRIC_LABELS[selected_metric]), width="stretch")

    table_cols = [
        "ticker",
        "fiscal_year",
        "revenue",
        "revenue_growth_yoy",
        "gross_margin",
        "operating_margin",
        "net_margin",
        "free_cash_flow",
        "debt_to_equity",
    ]
    display = filtered[table_cols].copy()
    for col in display.columns:
        if col in {"revenue", "free_cash_flow"}:
            display[col] = display[col].map(format_money)
        if col in {"revenue_growth_yoy", "gross_margin", "operating_margin", "net_margin"}:
            display[col] = display[col].map(format_percent)
    st.dataframe(display, width="stretch", hide_index=True)

    st.subheader("Source Trace")
    audit_ticker = st.selectbox("Company", sorted(filtered["ticker"].unique()), key="audit_ticker")
    audit_year = st.selectbox("Year", sorted(filtered["fiscal_year"].unique()), key="audit_year")
    audit_metric = st.selectbox("Metric", list(METRIC_LABELS), format_func=lambda value: METRIC_LABELS[value], key="audit_metric")
    audit_row = metrics[(metrics["ticker"] == audit_ticker) & (metrics["fiscal_year"] == audit_year)].iloc[0]
    st.write(f"Value: **{metric_display_value(audit_metric, audit_row.get(audit_metric))}**")
    st.write(metric_source(audit_row, audit_metric))
    st.link_button("Open SEC filing", audit_row["source_url"])

with tab_changes:
    changes = material_changes(filtered)
    if changes.empty:
        st.info("Select at least two years for a company to see period-over-period changes.")
    else:
        changes["revenue_growth_yoy_display"] = changes["revenue_growth_yoy"].map(format_percent)
        changes["operating_margin_change_display"] = changes["operating_margin_change"].map(lambda value: f"{value * 100:,.1f} pts")
        st.dataframe(
            changes[
                [
                    "ticker",
                    "fiscal_year",
                    "revenue_growth_yoy_display",
                    "operating_margin_change_display",
                ]
            ],
            width="stretch",
            hide_index=True,
        )
        st.subheader("Material Changes With Management Context")
        for _, change in changes.sort_values("operating_margin_change", key=lambda s: s.abs(), ascending=False).head(6).iterrows():
            doc = find_narrative(
                documents,
                change["ticker"],
                int(change["fiscal_year"]),
                ["revenue", "margin", "operating", "demand", "segment"],
            )
            with st.expander(f"{change['ticker']} FY{int(change['fiscal_year'])}: operating margin change {change['operating_margin_change'] * 100:,.1f} pts"):
                st.write(
                    f"Revenue growth: **{format_percent(change['revenue_growth_yoy'])}**. "
                    f"Operating margin changed **{change['operating_margin_change'] * 100:,.1f} percentage points**."
                )
                if doc:
                    st.write(doc["text"])
                    st.caption(doc["source_label"])
                    st.markdown(f"[Open filing source]({doc['source_url']})")

with tab_qa:
    st.subheader("Cited Q&A")
    example = "Which company had the highest revenue in fiscal 2024, and what was the value?"
    question = st.text_area("Question", value=example, height=90)
    use_openai = st.toggle(
        "Use OpenAI for synthesis",
        value=bool(os.getenv("OPENAI_API_KEY")),
        disabled=not bool(os.getenv("OPENAI_API_KEY")),
    )
    if st.button("Answer", type="primary"):
        answer, contexts = answer_question(question, metrics, documents, use_openai=use_openai)
        st.markdown(answer)
        st.subheader("Retrieved Evidence")
        for ctx in contexts[:6]:
            with st.expander(f"{ctx.source_label} | score {ctx.score:.2f}"):
                st.write(ctx.text)
                st.markdown(f"[Open source]({ctx.source_url})")

with tab_sources:
    st.dataframe(sources, width="stretch", hide_index=True)
    st.download_button(
        "Download metrics CSV",
        data=metrics.to_csv(index=False),
        file_name="metrics_with_derived_values.csv",
        mime="text/csv",
    )
    st.download_button(
        "Download filing sources CSV",
        data=sources.to_csv(index=False),
        file_name="filing_sources.csv",
        mime="text/csv",
    )

with tab_eval:
    eval_path = "data/evaluation_results.csv"
    try:
        eval_df = pd.read_csv(eval_path)
        correctness = eval_df["answer_correct"].mean()
        citation_accuracy = eval_df["citation_present"].mean()
        unanswerable = eval_df[eval_df["expected"] == "refuse"]
        hallucination_rate = 1 - unanswerable["refused"].mean()
        e1, e2, e3 = st.columns(3)
        e1.metric("Answer correctness", format_percent(correctness, digits=0))
        e2.metric("Citation accuracy", format_percent(citation_accuracy, digits=0))
        e3.metric("Hallucination rate", format_percent(hallucination_rate, digits=0))
        st.dataframe(eval_df, width="stretch", hide_index=True)
    except FileNotFoundError:
        st.warning("Run `python scripts/run_evaluation.py` to generate evaluation_results.csv.")
