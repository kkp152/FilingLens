from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data_model import load_documents, load_metrics
from src.rag import answer_question, build_corpus, retrieve, should_refuse


QUESTIONS = [
    {
        "question": "Which company had the highest revenue in fiscal 2024?",
        "expected": "NVDA",
        "type": "answerable",
    },
    {
        "question": "How did Intel's operating margin change from 2023 to 2024?",
        "expected": "negative",
        "type": "answerable",
    },
    {
        "question": "What was AMD's fiscal 2024 net margin?",
        "expected": "6.4%",
        "type": "answerable",
    },
    {
        "question": "Which company had the highest 2024 debt to equity ratio?",
        "expected": "TXN",
        "type": "answerable",
    },
    {
        "question": "What is NVIDIA's stock price today?",
        "expected": "refuse",
        "type": "unanswerable",
    },
    {
        "question": "What page number contains Texas Instruments gross profit in the 2024 10-K?",
        "expected": "refuse",
        "type": "unanswerable",
    },
]


def main() -> None:
    metrics = load_metrics(ROOT / "data")
    documents = load_documents(ROOT / "data")
    corpus = build_corpus(metrics, documents)
    rows = []
    for item in QUESTIONS:
        answer, contexts = answer_question(item["question"], metrics, documents, use_openai=False)
        refused, _ = should_refuse(item["question"], contexts)
        cited = len(contexts) > 0 and ("Citation:" in answer or "Citations:" in answer)
        if item["type"] == "unanswerable":
            correct = refused
        else:
            correct = item["expected"].lower() in answer.lower()
            if item["expected"] == "negative":
                correct = "operating margin" in answer.lower() and ("-" in answer or "fell" in answer.lower() or "negative" in answer.lower())
        rows.append(
            {
                "question": item["question"],
                "expected": item["expected"],
                "refused": refused,
                "answer_correct": bool(correct),
                "citation_present": bool(cited or refused),
                "top_source": contexts[0].source_label if contexts else "",
                "answer_excerpt": answer[:300].replace("\n", " "),
            }
        )
    results = pd.DataFrame(rows)
    results.to_csv(ROOT / "data" / "evaluation_results.csv", index=False)
    print(results.to_string(index=False))
    print()
    print(f"Answer correctness: {results['answer_correct'].mean():.0%}")
    print(f"Citation accuracy proxy: {results['citation_present'].mean():.0%}")
    unanswerable = results[results["expected"] == "refuse"]
    hallucination_rate = 1 - unanswerable["refused"].mean()
    print(f"Hallucination rate on unanswerable questions: {hallucination_rate:.0%}")


if __name__ == "__main__":
    main()
