# Evaluation Results

Evaluation file: `data/evaluation_results.csv`

Current run:

- Answer correctness: 100%
- Citation presence/accuracy proxy: 100%
- Hallucination rate on unanswerable questions: 0%

Question set:

1. Which company had the highest revenue in fiscal 2024?
2. How did Intel's operating margin change from 2023 to 2024?
3. What was AMD's fiscal 2024 net margin?
4. Which company had the highest 2024 debt to equity ratio?
5. What is NVIDIA's stock price today?
6. What page number contains Texas Instruments gross profit in the 2024 10-K?

The last two are intentionally unanswerable from the cached filing corpus. The system should refuse them instead of guessing.

Important caveat: this is a small evaluation set. It validates the main happy path and refusal behavior, but it is not enough to certify the dashboard for executive use. I would expand it with manually verified facts from the original filings, restatement/conflict cases, unit-normalization checks, and more adversarial unanswerable questions.
