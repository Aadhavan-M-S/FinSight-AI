# FinSight AI — My learnings

## What we're building and why

- **Problem** — Financial reports are long, and key figures sit across tables, footnotes, and different filings. It takes time to find the right number, compare periods, and verify where it came from.
- **Product** — FinSight AI lets us upload financial PDFs, ask questions, compare companies or years, and open the exact source page behind an answer.
- **Benchmark Library** — We install publisher datasets on demand, run evaluations, and inspect the questions, references, retrieved evidence, and scores. [Benchmark guide](docs/BENCHMARKS.md)

## How we're building it

- **Stack** — React and TypeScript for the UI, FastAPI and SQLite for the backend, and PDF.js for source viewing. We run it directly with uv and Node.js. [Architecture](docs/ARCHITECTURE.md)
- **PDF to evidence** — PyMuPDF and pdfplumber extract text and financial tables. We preserve page numbers, fiscal periods, and table context so answers can point back to the filing. [Data pipeline](docs/DATA_PIPELINE.md)
- **Search** — BM25 matches keywords. Hybrid mode adds semantic matches from BGE embeddings and FAISS, combines both rankings, then reranks candidates with a cross-encoder. Search stays within the selected reports. [Retrieval](docs/RETRIEVAL.md)
- **Answers and calculations** — Groq can use retrieved excerpts to answer qualitative questions. Financial calculations use Decimal and check that the figures have compatible units, periods, currencies, and reporting bases. [Financial reasoning](docs/FINANCIAL_REASONING.md)
- **Evaluation isolation** — The evaluator keeps publisher reference answers, relevance labels, and reference programs out of model input. Benchmark records and runs have their own local storage. [Benchmark guide](docs/BENCHMARKS.md)

## What we tested and measured

- **Software tests** — The Phase 8 verification passed **9/9 backend tests** and the frontend build. Browser checks passed for benchmark browsing and export, PDF upload, chat, and source navigation. [Verification record](docs/IMPLEMENTATION_PROGRESS.md)
- **Real filing smoke test** — Apple FY2022 revenue matched **$394.328 billion**, with a citation to PDF page **32**. FY2021 to FY2022 revenue growth matched **7.793788%** for Apple and **17.956071%** for Microsoft. Growth is `(current revenue − prior revenue) ÷ prior revenue × 100`. [Smoke test assertions](scripts/smoke.py)
- **FinQA development split** — BM25 over publisher text and table rows, first **5** questions in release order, top **5** results each. **Recall@5 63.33%**, **Precision@5 28.00%** (7 relevant hits across 25 slots), **MRR@5 0.6500**, **nDCG@5 0.6059**.
- **FinanceBench public release** — BM25 over each question's designated filing pages, first **3** questions in release order, top **5** pages each. **Recall@5 0%**, **Precision@5 0%** (0 relevant hits across 15 slots), **MRR@5 0**, **nDCG@5 0**.
- **What the numbers cover** — Both runs were small retrieval checks with zero failed or unscored questions. Precision@5 was calculated from the returned evidence IDs. Live Groq answer accuracy, numeric accuracy on benchmark predictions, and citation precision remain unmeasured. [Evaluation protocols](docs/BENCHMARKS.md)

## How we calculate the scores

- **Recall@5** — For each question, divide the relevant results found in the first five by all publisher-annotated relevant results. Average across questions. For FinQA, the five fractions were `1/1, 1/2, 3/3, 0/2, 2/3`, averaging **63.33%**.
- **Precision@5** — Divide the relevant hits by five slots per question, then average. FinQA had `(1 + 1 + 3 + 0 + 2) ÷ (5 × 5) = 28.00%`.
- **MRR@5 and nDCG@5** — MRR averages the reciprocal rank of the first relevant hit, with zero for a miss. nDCG compares rank-discounted hits with an ideal ranking, so finding relevant evidence earlier earns more credit. [Scoring code](backend/app/benchmarks/scoring.py)
- **Answer and numeric accuracy** — Average the match score over eligible questions. Exact match checks normalized text. FinQA-style numeric scoring normalizes units and scales, then compares execution values to **five decimal places**. [Scoring code](backend/app/benchmarks/scoring.py)
- **Citation precision** — Divide cited IDs that were both supplied to the model and annotated as relevant by all unique IDs the model cited. Citation recall divides those same valid IDs by all annotated relevant IDs. [Evaluation code](backend/app/benchmarks/evaluation.py)

## What we fixed and what to check next

- **Native browser writes failed with HTTP 403** — Vite rewrote the request host, so FastAPI rejected the request. We preserved the browser host. Benchmark run creation and PDF upload passed afterward, and cross-origin writes still returned **403**. [Verification record](docs/IMPLEMENTATION_PROGRESS.md)
- **Revenue could be confused with segment figures** — We prioritize figures from primary financial statements when resolving facts. The Apple and Microsoft smoke test checks the resulting values and growth. [Financial reasoning](docs/FINANCIAL_REASONING.md)
- **FinanceBench page retrieval missed the evidence** — Inspect the missed rankings, then compare BM25 with hybrid retrieval and reranking on the same questions and cutoff. A before-and-after run will show whether retrieval improved.
- **Live evaluation is still open** — Run Groq QA and numeric evaluations with a configured key. Live release checks for FinDER, DocFinQA, and MultiHiertt also remain open. [Verification record](docs/IMPLEMENTATION_PROGRESS.md)

## What to record next time

- Write one short bullet for the problem, change, or lesson. For a new score, include the dataset, split, question count, retrieval setting, cutoff, and denominator. Record the before-and-after numbers when we fix a measured issue.
