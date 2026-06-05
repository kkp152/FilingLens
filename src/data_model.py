from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


MONEY_COLUMNS = [
    "revenue",
    "gross_profit",
    "operating_income",
    "net_income",
    "cash_from_ops",
    "capex",
    "assets",
    "liabilities",
    "equity",
    "long_term_debt",
]


METRIC_LABELS = {
    "revenue": "Revenue",
    "gross_profit": "Gross profit",
    "operating_income": "Operating income",
    "net_income": "Net income",
    "cash_from_ops": "Operating cash flow",
    "capex": "Capital expenditures",
    "free_cash_flow": "Free cash flow",
    "gross_margin": "Gross margin",
    "operating_margin": "Operating margin",
    "net_margin": "Net margin",
    "revenue_growth_yoy": "Revenue growth YoY",
    "debt_to_equity": "Debt to equity",
}


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def load_metrics(data_dir: Path | None = None) -> pd.DataFrame:
    data_dir = data_dir or project_root() / "data"
    df = pd.read_csv(data_dir / "metrics_raw.csv")
    for col in MONEY_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.sort_values(["ticker", "fiscal_year"]).reset_index(drop=True)
    df["free_cash_flow"] = df["cash_from_ops"] - df["capex"]
    df["gross_margin"] = df["gross_profit"] / df["revenue"]
    df["operating_margin"] = df["operating_income"] / df["revenue"]
    df["net_margin"] = df["net_income"] / df["revenue"]
    df["debt_to_equity"] = df["long_term_debt"] / df["equity"]
    df["revenue_growth_yoy"] = df.groupby("ticker")["revenue"].pct_change()
    return df


def load_documents(data_dir: Path | None = None) -> list[dict]:
    data_dir = data_dir or project_root() / "data"
    docs = []
    with (data_dir / "documents.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                docs.append(json.loads(line))
    return docs


def load_sources(data_dir: Path | None = None) -> pd.DataFrame:
    data_dir = data_dir or project_root() / "data"
    return pd.read_csv(data_dir / "filing_sources.csv")


def format_money(value: float | int | None) -> str:
    if value is None or pd.isna(value):
        return "n/a"
    sign = "-" if value < 0 else ""
    value = abs(float(value))
    if value >= 1_000_000_000:
        return f"{sign}${value / 1_000_000_000:,.1f}B"
    if value >= 1_000_000:
        return f"{sign}${value / 1_000_000:,.1f}M"
    return f"{sign}${value:,.0f}"


def format_percent(value: float | None, digits: int = 1) -> str:
    if value is None or pd.isna(value):
        return "n/a"
    return f"{value * 100:,.{digits}f}%"


def format_ratio(value: float | None) -> str:
    if value is None or pd.isna(value):
        return "n/a"
    return f"{value:,.2f}x"


def metric_source(row: pd.Series, metric: str) -> str:
    if metric == "free_cash_flow":
        return (
            f"Computed as operating cash flow minus capex. Inputs: "
            f"{row.get('cash_from_ops_source', 'n/a')}; {row.get('capex_source', 'n/a')}."
        )
    if metric == "revenue_growth_yoy":
        return "Computed from current and prior-year revenue in the SEC XBRL facts."
    if metric in {"gross_margin", "operating_margin", "net_margin"}:
        numerator = {
            "gross_margin": "gross_profit",
            "operating_margin": "operating_income",
            "net_margin": "net_income",
        }[metric]
        return (
            f"Computed as {METRIC_LABELS[numerator]} divided by revenue. Inputs: "
            f"{row.get(f'{numerator}_source', 'n/a')}; {row.get('revenue_source', 'n/a')}."
        )
    if metric == "debt_to_equity":
        return (
            f"Computed as long-term debt divided by stockholders' equity. Inputs: "
            f"{row.get('long_term_debt_source', 'n/a')}; {row.get('equity_source', 'n/a')}."
        )
    return str(row.get(f"{metric}_source", "n/a"))


def metric_display_value(metric: str, value: float | None) -> str:
    if metric in MONEY_COLUMNS or metric == "free_cash_flow":
        return format_money(value)
    if metric in {"gross_margin", "operating_margin", "net_margin", "revenue_growth_yoy"}:
        return format_percent(value)
    if metric == "debt_to_equity":
        return format_ratio(value)
    if value is None or pd.isna(value):
        return "n/a"
    return f"{value:,.2f}"


def material_changes(metrics: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for ticker, group in metrics.groupby("ticker"):
        group = group.sort_values("fiscal_year")
        for _, row in group.iterrows():
            if pd.isna(row["revenue_growth_yoy"]):
                continue
            prior = group[group["fiscal_year"] == row["fiscal_year"] - 1]
            if prior.empty:
                continue
            prior_row = prior.iloc[0]
            operating_margin_change = row["operating_margin"] - prior_row["operating_margin"]
            rows.append(
                {
                    "ticker": ticker,
                    "company": row["company"],
                    "fiscal_year": int(row["fiscal_year"]),
                    "revenue_growth_yoy": row["revenue_growth_yoy"],
                    "operating_margin_change": operating_margin_change,
                    "net_margin_change": row["net_margin"] - prior_row["net_margin"],
                    "source_url": row["source_url"],
                }
            )
    return pd.DataFrame(rows)
