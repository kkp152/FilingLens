from __future__ import annotations

import json
import re
import time
import gzip
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

import pandas as pd


SEC_HEADERS = {
    "User-Agent": "CustomerInsightsAI intern project contact: example@example.com",
    "Accept-Encoding": "gzip, deflate",
    "Host": "data.sec.gov",
}

ARCHIVES_HEADERS = {
    "User-Agent": "CustomerInsightsAI intern project contact: example@example.com",
    "Accept-Encoding": "gzip, deflate",
}


COMPANIES = {
    "NVDA": {"name": "NVIDIA Corporation", "cik": "0001045810"},
    "AMD": {"name": "Advanced Micro Devices, Inc.", "cik": "0000002488"},
    "INTC": {"name": "Intel Corporation", "cik": "0000050863"},
    "QCOM": {"name": "QUALCOMM Incorporated", "cik": "0000804328"},
    "TXN": {"name": "Texas Instruments Incorporated", "cik": "0000097476"},
}


CONCEPTS = {
    "revenue": [
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
    ],
    "gross_profit": ["GrossProfit"],
    "operating_income": ["OperatingIncomeLoss"],
    "net_income": ["NetIncomeLoss"],
    "cash_from_ops": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": [
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "PaymentsToAcquireProductiveAssets",
    ],
    "assets": ["Assets"],
    "liabilities": ["Liabilities"],
    "equity": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "long_term_debt": ["LongTermDebtAndFinanceLeaseObligations", "LongTermDebt"],
}


NARRATIVE_KEYWORDS = [
    "revenue",
    "gross margin",
    "operating income",
    "operating margin",
    "net income",
    "cash flow",
    "inventory",
    "demand",
    "data center",
    "client",
    "automotive",
    "segment",
]


@dataclass(frozen=True)
class Filing:
    accession: str
    form: str
    fiscal_year: int
    filing_date: str
    report_date: str
    primary_document: str

    def url(self, cik: str) -> str:
        compact = self.accession.replace("-", "")
        cik_int = str(int(cik))
        return f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{compact}/{self.primary_document}"


def _get_json(url: str, headers: dict[str, str]) -> dict[str, Any]:
    request = Request(url, headers=headers)
    with urlopen(request, timeout=30) as response:
        raw = response.read()
        if response.headers.get("Content-Encoding") == "gzip" or raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        payload = raw.decode("utf-8")
    time.sleep(0.12)
    return json.loads(payload)


def _get_text(url: str) -> str:
    request = Request(url, headers=ARCHIVES_HEADERS)
    with urlopen(request, timeout=45) as response:
        raw = response.read()
        if response.headers.get("Content-Encoding") == "gzip" or raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        payload = raw.decode("utf-8", errors="ignore")
    time.sleep(0.12)
    return payload


def _annual_10ks(cik: str, min_year: int = 2021, max_year: int = 2024) -> dict[int, Filing]:
    submissions = _get_json(f"https://data.sec.gov/submissions/CIK{cik}.json", SEC_HEADERS)
    recent = submissions["filings"]["recent"]
    out: dict[int, Filing] = {}
    for idx, form in enumerate(recent["form"]):
        if form not in {"10-K", "10-K/A"}:
            continue
        fy = int(recent["reportDate"][idx][:4])
        if min_year <= fy <= max_year and fy not in out:
            out[fy] = Filing(
                accession=recent["accessionNumber"][idx],
                form=form,
                fiscal_year=fy,
                filing_date=recent["filingDate"][idx],
                report_date=recent["reportDate"][idx],
                primary_document=recent["primaryDocument"][idx],
            )
    return out


def _facts_by_concept(companyfacts: dict[str, Any], concept_names: list[str]) -> dict[str, list[dict[str, Any]]]:
    us_gaap = companyfacts.get("facts", {}).get("us-gaap", {})
    result = {}
    for concept in concept_names:
        if concept in us_gaap:
            result[concept] = us_gaap[concept].get("units", {})
    return result


def _choose_annual_fact(
    companyfacts: dict[str, Any],
    concept_names: list[str],
    fiscal_year: int,
    accession: str,
) -> dict[str, Any] | None:
    candidates = []
    for concept, units in _facts_by_concept(companyfacts, concept_names).items():
        for unit, facts in units.items():
            if unit not in {"USD", "USD/shares"}:
                continue
            for fact in facts:
                if fact.get("fy") != fiscal_year or fact.get("form") not in {"10-K", "10-K/A"}:
                    continue
                if fact.get("accn") != accession:
                    continue
                if fact.get("fp") != "FY":
                    continue
                candidates.append({**fact, "concept": concept, "unit": unit})
    if not candidates:
        return None
    candidates.sort(key=lambda f: (f.get("filed", ""), f.get("end", "")), reverse=True)
    return candidates[0]


def _extract_narrative_chunks(html: str, ticker: str, company_name: str, filing: Filing, filing_url: str) -> list[dict[str, Any]]:
    html = re.sub(r"(?is)<(script|style|table).*?</\1>", " ", html)
    html = re.sub(r"(?is)<br\s*/?>", "\n", html)
    html = re.sub(r"(?is)</(p|div|section|li|tr|h[1-6])>", "\n", html)
    plain = re.sub(r"(?is)<[^>]+>", " ", html)
    plain = (
        plain.replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
    )
    text_blocks = []
    for raw_block in re.split(r"\n+", plain):
        text = re.sub(r"\s+", " ", raw_block).strip()
        if 180 <= len(text) <= 1600:
            lower = text.lower()
            if any(keyword in lower for keyword in NARRATIVE_KEYWORDS):
                text_blocks.append(text)

    deduped: list[str] = []
    seen = set()
    for block in text_blocks:
        key = block[:220]
        if key in seen:
            continue
        seen.add(key)
        deduped.append(block)

    chunks = []
    for idx, block in enumerate(deduped[:10], start=1):
        chunks.append(
            {
                "id": f"{ticker}-{filing.fiscal_year}-10K-mdna-{idx}",
                "ticker": ticker,
                "company": company_name,
                "fiscal_year": filing.fiscal_year,
                "filing": filing.form,
                "accession": filing.accession,
                "source_url": filing_url,
                "source_label": f"{ticker} {filing.fiscal_year} {filing.form} ({filing.accession})",
                "text": block,
            }
        )
    return chunks


def build_dataset(data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    metric_rows: list[dict[str, Any]] = []
    documents: list[dict[str, Any]] = []
    source_rows: list[dict[str, Any]] = []

    for ticker, meta in COMPANIES.items():
        cik = meta["cik"]
        filings = _annual_10ks(cik)
        companyfacts = _get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", SEC_HEADERS)

        for fiscal_year, filing in sorted(filings.items()):
            filing_url = filing.url(cik)
            source_rows.append(
                {
                    "ticker": ticker,
                    "company": meta["name"],
                    "fiscal_year": fiscal_year,
                    "form": filing.form,
                    "accession": filing.accession,
                    "filing_date": filing.filing_date,
                    "report_date": filing.report_date,
                    "source_url": filing_url,
                }
            )

            row = {
                "ticker": ticker,
                "company": meta["name"],
                "cik": cik,
                "fiscal_year": fiscal_year,
                "form": filing.form,
                "accession": filing.accession,
                "filing_date": filing.filing_date,
                "report_date": filing.report_date,
                "source_url": filing_url,
            }
            for metric, concepts in CONCEPTS.items():
                fact = _choose_annual_fact(companyfacts, concepts, fiscal_year, filing.accession)
                row[metric] = None if fact is None else fact.get("val")
                row[f"{metric}_concept"] = None if fact is None else fact.get("concept")
                row[f"{metric}_unit"] = None if fact is None else fact.get("unit")
                row[f"{metric}_source"] = None if fact is None else (
                    f"{ticker} FY{fiscal_year} {filing.form}, XBRL concept "
                    f"{fact.get('concept')}, accession {filing.accession}"
                )
            metric_rows.append(row)

            try:
                html = _get_text(filing_url)
                documents.extend(_extract_narrative_chunks(html, ticker, meta["name"], filing, filing_url))
            except Exception as exc:
                documents.append(
                    {
                        "id": f"{ticker}-{fiscal_year}-fetch-error",
                        "ticker": ticker,
                        "company": meta["name"],
                        "fiscal_year": fiscal_year,
                        "filing": filing.form,
                        "accession": filing.accession,
                        "source_url": filing_url,
                        "source_label": f"{ticker} {fiscal_year} {filing.form}",
                        "text": f"Filing narrative fetch failed during dataset build: {exc}",
                    }
                )

    metrics = pd.DataFrame(metric_rows)
    metrics.to_csv(data_dir / "metrics_raw.csv", index=False)
    pd.DataFrame(source_rows).to_csv(data_dir / "filing_sources.csv", index=False)
    with (data_dir / "documents.jsonl").open("w", encoding="utf-8") as handle:
        for doc in documents:
            handle.write(json.dumps(doc) + "\n")


if __name__ == "__main__":
    build_dataset(Path("data"))
