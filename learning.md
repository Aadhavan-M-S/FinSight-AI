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
- **Filing analysis** — Statement Checks, Revenue Drivers, and Filing Change Tracker reuse the PDF index. Statement Checks reconciles reported totals. Revenue Drivers validates a product or services breakdown against two reported totals. Filing Change Tracker pairs Item 1A passages by wording and order.
- **Where questions help** — Revenue Drivers answers questions about the selected breakdown. Filing Change Tracker retrieves before-and-after passages from the selected filings. Both use local code and cite the source PDF.
- **Evaluation isolation** — The evaluator keeps publisher reference answers, relevance labels, and reference programs out of model input. Benchmark records and runs have their own local storage. [Benchmark guide](docs/BENCHMARKS.md)

## How the agents work

- **One app, four task pipelines** — Picking an agent starts its own workflow. The three filing agents reuse the PDF index. Retrieval Evaluation uses the benchmark corpus.
- **Tool decisions** — Groq can choose a follow-up tool after reading the last result. Each agent has its own allowed tools. The backend caps a review at three tool calls, runs financial arithmetic in Decimal, and displays findings from the tools with their source citations.
- **Statement Check Agent** — Starts with reconciliation and can inspect statement rows or search same-filing notes for currency effects, restricted cash, or reporting units.
- **Revenue Drivers Agent** — Reconciles the category totals and chooses among tools for the overall change, category contributions, rankings, and offsets.
- **Filing Change Agent** — Searches flagged Item 1A changes, then opens the before-and-after excerpts. If a change is unclear, it can look for the topic in the original disclosures.
- **Retrieval Evaluation Agent** — Runs the same questions and cutoff for both methods. It can compare gains, losses, and ties for a chosen metric or review ranking time. Publisher answers and relevance labels stay in the evaluator.
- **Local fallback** — When Groq is unavailable or returns an invalid decision, the app labels the deterministic result as local. Agent tool activity shows which actions actually ran.

## What we tested and measured

- **Software tests** — The agent update passed **18/18 backend tests**, the frontend build, and all **4/4** agent flows in Chromium. Tests exercised different tool choices for a balanced statement and a discrepancy, blocked an out-of-scope argument, and checked the local fallback. [Verification record](docs/IMPLEMENTATION_PROGRESS.md)
- **Real filing smoke test** — Apple FY2022 revenue matched **$394.328 billion**, with a citation to PDF page **32**. FY2021 to FY2022 revenue growth matched **7.793788%** for Apple and **17.956071%** for Microsoft. Growth is `(current revenue − prior revenue) ÷ prior revenue × 100`. [Smoke test assertions](scripts/smoke.py)
- **FinQA development split** — BM25 over publisher text and table rows, first **5** questions in release order, top **5** results each. **Recall@5 63.33%**, **Precision@5 28.00%** (7 relevant hits across 25 slots), **MRR@5 0.6500**, **nDCG@5 0.6059**.
- **FinanceBench public release** — BM25 over each question's designated filing pages, first **3** questions in release order, top **5** pages each. **Recall@5 0%**, **Precision@5 0%** (0 relevant hits across 15 slots), **MRR@5 0**, **nDCG@5 0**.
- **Statement checks on two real FY2022 filings** — **4/4** reconciled with a zero difference. Apple reported **$24.977B** closing cash on PDF page **36**. Microsoft reported **$13.931B** on PDF page **60**, including a **−$141M** exchange-rate effect.
- **Apple FY2021 → FY2022 revenue** — The five product and service rows on PDF page **40** reconciled to the **$28.511B** revenue increase. Each category's share is its signed change divided by the total change. The **$2.570B** iPad decline offset **19.01%** of the **$13.516B** iPhone increase (`2.570 ÷ 13.516 × 100`).
- **Apple FY2021 → FY2022 risk factors** — The comparison flagged **7 added, 2 removed, 33 revised, and 2 moved** passages, with **83 unchanged**. Counts are algorithm output for one filing pair. The supply-chain follow-up returned source evidence from both years.
- **Retrieval Lab browser smoke** — First **5** public FinanceBench questions, cutoff **5**, whole-page BM25 vs 160-word passages with 40-word overlap. Both returned **1 relevant hit across 25 slots** (**4% precision**, **20% recall**). That page moved from rank **5** to **1**, raising **MRR 0.0400 → 0.2000** and **nDCG 0.0774 → 0.2000**. All **5/5** pairs scored.
- **Retrieval Lab expanded check** — First **30** public FinanceBench questions, with the same methods and top **5** pages. All **30/30** pairs scored. Both had **16.67% recall** and **3.33% precision** (**5 hits across 150 slots**). MRR moved **0.1233 → 0.1278**, nDCG **0.1339 → 0.1377**, and mean ranking time **64.0 → 175.1 ms**. On this sample the smaller passages ranked evidence slightly better while taking about **2.7×** as long. [Lab protocol](docs/BENCHMARKS.md#retrieval-lab)
- **Agent browser check** — The Apple offset was **19.01%** and opened PDF page **40**. The filing agent cited both years. Retrieval Evaluation reran the first **5** public FinanceBench questions at cutoff **5** with **5/5** scored pairs and reproduced the earlier rank scores using whole-page and shorter-passage BM25. Mean ranking time in this run was **59.6 → 87.0 ms**.
- **What the numbers cover** — The retrieval scores cover samples in publisher order. The agent tests used a simulated Groq transport with real local tool execution. Live tool selection and answer accuracy, numeric accuracy on benchmark predictions, and citation precision still need measurement. [Evaluation protocols](docs/BENCHMARKS.md)

## How we calculate the scores

- **Recall@5** — For each question, divide the relevant results found in the first five by all publisher-annotated relevant results. Average across questions. For FinQA, the five fractions were `1/1, 1/2, 3/3, 0/2, 2/3`, averaging **63.33%**.
- **Precision@5** — Divide the relevant hits by five slots per question, then average. FinQA had `(1 + 1 + 3 + 0 + 2) ÷ (5 × 5) = 28.00%`.
- **MRR@5 and nDCG@5** — MRR averages the reciprocal rank of the first relevant hit, with zero for a miss. nDCG compares rank-discounted hits with an ideal ranking, so finding relevant evidence earlier earns more credit. [Scoring code](backend/app/benchmarks/scoring.py)
- **Answer and numeric accuracy** — Average the match score over eligible questions. Exact match checks normalized text. FinQA-style numeric scoring normalizes units and scales, then compares execution values to **five decimal places**. [Scoring code](backend/app/benchmarks/scoring.py)
- **Citation precision** — Divide cited IDs that were both supplied to the model and annotated as relevant by all unique IDs the model cited. Citation recall divides those same valid IDs by all annotated relevant IDs. [Evaluation code](backend/app/benchmarks/evaluation.py)

## How we fixed small talk in Document chat

- **Problem** — Typing “hi” sent a greeting through the filing-question path. The evidence check returned an error because the greeting had no claim to verify.
- **Current fix** — Before retrieval, the chat backend normalizes capitalization, spacing, and punctuation and checks the whole message for a known greeting, check-in, or thank-you. A match gets a local reply. “Hi, what was Apple’s revenue in FY2022?” still goes through the normal filing-question path. [Chat code](backend/app/chat.py)
- **Follow-up context** — We save casual replies in chat history and skip the small-talk turns when looking up the previous research question. After “Thanks,” a question like “How much did it grow?” still refers to revenue.
- **How we checked it** — All **18 backend tests** passed. In a smoke test with Apple’s FY2022 10-K, the greeting and check-ins got local replies, revenue returned **$394.328B** with PDF page **32**, and a follow-up after “Thanks” returned **7.793788%** year-over-year growth. [Workflow tests](backend/tests/test_workflow.py)
- **Possible next step** — Send general messages directly to Groq without PDF excerpts. For example, “What does gross margin mean?” could get a general explanation, while “What was Apple’s gross margin in FY2022?” would use the filing. Direct Groq replies for general messages are still a proposal.

## What we fixed and what to check next

- **Native browser writes failed with HTTP 403** — Vite rewrote the request host, so FastAPI rejected the request. We preserved the browser host. Benchmark run creation and PDF upload passed afterward, and cross-origin writes still returned **403**. [Verification record](docs/IMPLEMENTATION_PROGRESS.md)
- **Revenue could be confused with segment figures** — We prioritize figures from primary financial statements when resolving facts. The Apple and Microsoft smoke test checks the resulting values and growth. [Financial reasoning](docs/FINANCIAL_REASONING.md)
- **PDF extraction stalled on spaced percentages** — The old row matcher could spend minutes on one malformed line. We now read the expected number of cells in order and reject leftover text. Apple FY2021 indexed successfully afterward.
- **Statement headings vary across issuers** — Microsoft uses “Cash Flows Statements” and “Net cash from operations.” Supporting those labels let the FY2022 cash roll-forward include the correct rows without loosening the dated-statement requirement.
- **FinanceBench page retrieval missed most evidence in the smoke run** — The paired rankings let us inspect which pages each method missed and where a relevant page moved. A live hybrid comparison with the same questions is still open.
- **Live evaluation is still open** — Run Groq QA and numeric evaluations with a configured key. Live release checks for FinDER, DocFinQA, and MultiHiertt also remain open. [Verification record](docs/IMPLEMENTATION_PROGRESS.md)

## What to record next time

- Write one short bullet for the problem, change, or lesson. For a new score, include the dataset, split, question count, retrieval setting, cutoff, and denominator. Record the before-and-after numbers when we fix a measured issue.
