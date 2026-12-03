# FinSight AI — Learnings

## What we’re building

- Financial reports spread key figures across tables, footnotes, and filings. FinSight helps us find those figures, compare periods, and verify answers against the original pages.
- The app already supports PDF uploads, cited document chat, company comparisons, and benchmark runs. Statement Checks, Revenue Drivers, Filing Change Tracker, and Retrieval Lab currently run as fixed workflows. [Implementation record](docs/IMPLEMENTATION_PROGRESS.md)
- PyMuPDF and pdfplumber extract text and tables. FastAPI and SQLite hold the evidence, and React and PDF.js let us inspect the citations. BM25 matches keywords. Hybrid search adds BGE embeddings, FAISS, and reranking. [Architecture](docs/ARCHITECTURE.md)

## How we plan to build the agents

- **One app, four task pipelines.** The user picks an agent, and only that agent runs. The first three reuse the PDF index. The Retrieval Evaluation Agent uses the benchmark corpus.
- **What makes it an agent.** Each agent gets its own tools. Groq can choose a follow-up tool after seeing a result. The backend limits tool calls and filing access, performs financial calculations in Decimal, and verifies citations against stored evidence.
- **Statement Check Agent.** Run reconciliation from the form. If there’s a gap, check for disclosed exchange-rate effects, restricted cash, or incompatible units. Test a zero gap, a missing input, and a genuine discrepancy.
- **Revenue Drivers Agent.** Reconcile category revenue to the reported totals, then answer questions about growth, declines, and offsets. Test the Apple figures and a breakdown that fails reconciliation.
- **Filing Change Agent.** Answer questions about changes in risk disclosures. Check whether a passage was added, removed, revised, or moved, and cite both years when available. Test a moved passage, a rewritten passage, and a topic with no matching change.
- **Retrieval Evaluation Agent.** Start from the comparison form. Run both methods on the same questions and cutoff, then investigate ranking and speed differences. The scorer uses the publisher’s relevance labels. Test that the agent explains the measured trade-off.

## What we tested and measured

- **Software verification.** 13 backend tests passed, the frontend built, and all four existing workflows passed browser checks. The Apple and Microsoft PDF and chat smoke test also passed. [Test record](docs/IMPLEMENTATION_PROGRESS.md)
- **Financial checks.** Apple and Microsoft FY2022 reconciled **4 of 4** balance sheet and cash checks. Apple’s five product and service categories explained the full **$28.511B** revenue increase from FY2021 to FY2022. iPhone added **$13.516B** and iPad fell **$2.570B**. The offset is `2.570 ÷ 13.516 × 100 ≈ 19.01%`.
- **FinQA development.** BM25 ranked publisher text passages and table rows for the first **5** questions at a cutoff of **5**. **63.33% recall**, **28% precision** (**7 hits over 25 slots**), **0.6500 MRR**, and **0.6059 nDCG**.
- **FinanceBench public split.** The first **30** questions, top **5** pages each, compared whole-page BM25 with 160-word passages and 40-word overlap. Both methods reached **16.67% recall** and **3.33% precision** (**5 hits over 150 slots**). MRR rose **0.1233 → 0.1278** and mean ranking time rose **64.0 → 175.1 ms**. All **30 pairs** were scored. [Benchmark protocol](docs/BENCHMARKS.md#retrieval-lab)
- **How scores work.** Precision divides relevant hits by the number of result slots. Recall divides hits by the number of annotated relevant results for each question and averages across questions. MRR averages the inverse rank of the first hit. nDCG rewards relevant results appearing earlier in the ranking. [Scoring code](backend/app/benchmarks/scoring.py)
- **Still to measure.** The figures above are from the existing workflows. Agent tool selection, live Groq answer accuracy, and citation precision need their own evaluation.

## What we fixed

- **PDF ingestion could stall on spaced percentages.** Reading numeric cells in order and rejecting malformed leftovers let the Apple FY2021 report finish indexing.
- **Microsoft’s cash flow labels didn’t match the extractor.** Supporting “Cash Flows Statements” and “Net cash from operations” let the cash roll-forward reconcile.
- **Retrieval tuning needs per-question review.** The paired rankings let us inspect which pages each method missed and where a relevant page moved. [Full learning and test history](learning.md)
