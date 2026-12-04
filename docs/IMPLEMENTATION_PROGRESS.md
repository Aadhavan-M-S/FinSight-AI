# Implementation progress

## Task-specific agents

- Added separate tool sets for statement investigation, revenue analysis, filing changes, and retrieval evaluation. Groq selects bounded actions and findings. The existing calculations, PDF excerpts, and benchmark scorer supply the displayed results.
- Revenue and filing comparisons support free-form follow-ups. Statement checks and the retrieval comparison start from form submissions. Results show which tools ran and whether the review used Groq or its local fallback.
- The 18-test backend suite and frontend production build passed. Agent tests exercised tool selection, rejected out-of-scope arguments and invalid finding references, and verified fallback output and benchmark label isolation.
- Headless Chromium exercised all four agents against real Apple filings and an actual five-question FinanceBench run. It verified the 19.01% offset and cited PDF page, both years of filing citations, paired retrieval metrics, and mobile navigation. Groq decisions were supplied via a test transport. Live Groq inference remains unverified in this Cloud setup.

## Filing analysis and Retrieval Lab

- Statement Checks reconciles primary balance sheet and cash flow figures using Decimal and the reported rounding precision. Revenue Drivers attributes revenue changes using product or services disclosures that agree with both primary revenue totals.
- Filing Change Tracker compares bounded SEC Item 1A sections for the same company. Revenue Drivers and Filing Change Tracker support scoped follow-up questions with source citations. Retrieval Lab measures two retrieval methods against the same publisher filing pages and relevance annotations.
- Apple and Microsoft FY2022 passed all four balance sheet and cash checks with zero differences. Apple's five product and service rows explained the full $28.511B FY2021–FY2022 revenue increase. Comparing Apple's two filings produced cited supply-chain passages from both years.
- Headless Chromium verified all four sections, PDF navigation, both follow-up forms, Lab run creation and JSON export, and mobile navigation. The 30-question CSV included both rankings for every question. Ruff, 13 backend tests, the frontend production build, and the original Apple/Microsoft PDF and chat smoke test passed.
- The extraction tests cover spaced percentages and malformed rows. Reprocessing Microsoft also verified its cash flow heading and line-item labels.
- The first 30 public FinanceBench questions scored on both sides at a cutoff of five. Whole-page BM25 and shorter passages each produced 16.67% recall and 3.33% precision. MRR increased from 0.1233 to 0.1278 and nDCG from 0.1339 to 0.1377. These are prefix-sample retrieval scores. Live hybrid model weights and Groq generation remain unverified in this environment.

[Lab protocol](BENCHMARKS.md#retrieval-lab)

## Phase 8 — Benchmark Library

- Added on-demand split installation and import, seven catalog entries, source and license details, paginated records, and source PDF navigation for FinanceBench. Benchmarks and evaluation runs have separate local storage.
- Added persistent background evaluations with cancellation, publisher split and protocol labels, scope-isolated retrieval, bounded numerical programs, Groq request limits, measured metrics, and JSON/CSV result exports.
- Installed the official FinanceBench public release (150 questions), FinQA development (883) and private test (919), TAT-QA development (1,668) and gold test (1,663), and ConvFinQA development (1,490) and test (1,521 turns). Ran five real FinQA retrieval questions and three FinanceBench PDF retrieval questions and checked their recorded outcomes.
- Nine backend tests passed. They cover publisher download and archive safety, job persistence and cancellation, dataset removal, answer isolation, arithmetic, exports, and the existing PDF/chat workflow. The locked install and frontend build passed.
- Headless Chromium verified benchmark search and pagination, FinanceBench PDF links, FinQA run creation and export, and ordinary Apple 10-K upload, chat, and citation navigation. The Apple/Microsoft smoke also passed for comparisons, follow-ups, and scoped retrieval. Vite now preserves the browser host for same-origin writes. A cross-origin write still returned HTTP 403.
- Cloud egress prevented live checks against Hugging Face and the MultiHiertt publisher's Drive folder. FinDER and DocFinQA installation and schema compatibility with their live releases remain unverified. MultiHiertt uses import of the authors' split files. Live Groq evaluation was also unavailable in this session.

[Dataset sources and evaluation protocols](BENCHMARKS.md)

## Phase 7 validation

The project started from an empty repository and is published on GitHub's main branch. The full supplied specification is preserved in PROJECT_SPEC.md. The application has a FastAPI and SQLite backend, a React and Tailwind UI, locked dependencies, and direct local startup. The owner chose to remove container packaging from the project.

### Implemented

- Multi-file PDF upload, observable and resumable ingestion, narrative and table evidence, reprocessing, deletion, and page previews.
- Server-scoped BM25, persistent per-document FAISS, reciprocal rank fusion, and a configurable cross-encoder. Evidence remains scoped during retrieval, related-context expansion, financial resolution, and citation verification.
- Structured facts, Decimal-based calculation inputs and outputs, source-linked fiscal comparisons, and abstention on conflicting or unsupported figures.
- Persistent document and research chats, bounded retrieval planning, follow-up topics, a Groq SDK integration, an explicit mock provider, and source quotation and numeric checks.
- Six workspace views with upload, research history, PDF.js citation navigation and highlighting, and Recharts comparisons.

### Verified

- Locked installation, Ruff and formatting, five pytest tests, Vite production build, and both FastAPI and Vite API startup checks.
- After removing container packaging, reran the locked install, Ruff, five backend tests, and the Vite build. Started both services directly on Linux with Groq configured as the provider and verified API health through Vite. The README also documents a two-terminal Windows setup.
- Public Apple and Microsoft FY2022 10-K smoke through the local Vite frontend and FastAPI. Verified ingestion, Apple FY2022 revenue on PDF page 32, a year-over-year follow-up, the two-company growth comparison, and retrieval scope.
- Headless Chromium against the initial release. Verified an upload request, chat, PDF.js rendering and citation highlight, page navigation, session reopening, chart, operating margin, and narrow-viewport navigation.
- Groq SDK model discovery, rate-limit retry, and structured response validation via HTTP test transport. FAISS persistence and scope filtering verified, with a separate test using local test weights through Sentence Transformers and the cross-encoder.

### Open verification

The running cloud policy blocks Hugging Face and Groq, and the backend has no Groq key. Production weights and live model inference still need verification. The environment draft contains an install script, startup instructions, network additions, and a secure GROQ_API_KEY requirement. The draft requires user review and publication. The current demo uses explicit lexical retrieval and the mock provider for qualitative answers.

OCR, optional Ollama, semantic claim verification, and formal finance benchmarking remain deferred. Financial table coverage is heuristic.

After the cloud settings are active, verify the model downloads and Groq model discovery, reprocess a report with dense indexing enabled, and check a qualitative query and source navigation with the live provider.
