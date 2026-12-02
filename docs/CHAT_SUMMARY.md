# FinSight AI chat summary

FinSight AI is a local research workspace for financial PDFs. It supports report uploads, single-document chat, multi-document research, financial comparisons, and citations that open the source PDF page. The project runs directly with uv and Node.js. Groq is the preferred provider for live answers.

## Project milestones

- The first release added PDF ingestion, financial research, comparisons, and source citations. [Commit `7d1fa38`](https://github.com/Aadhavan-M-S/FinSight-AI/commit/7d1fa38)
- Docker and Compose packaging were removed and the README was updated for direct startup. [Commit `faa4d57`](https://github.com/Aadhavan-M-S/FinSight-AI/commit/faa4d57)
- Phase 8 added the Benchmark Library, on-demand split installation and import, record browsing, evaluation jobs, and JSON and CSV exports. [Commit `ee2d02b`](https://github.com/Aadhavan-M-S/FinSight-AI/commit/ee2d02b)

## Run on Windows

Keep `LLM_PROVIDER=groq` and your `GROQ_API_KEY` in the project's local `.env`. Open two PowerShell terminals in the project folder, either in VS Code or separately. When updating the app, stop both services with Ctrl+C, run `git pull` from the project folder, then restart the services.

Start FastAPI in the backend terminal.

```powershell
cd backend
uv sync --locked --group neural --python 3.12
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Start Vite in the frontend terminal. Run `npm.cmd ci` on first setup and after frontend dependency changes.

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev -- --host 127.0.0.1
```

Keep both terminals open. Use **Document library** to upload a text-based financial PDF, or **Benchmark Library** to pick a dataset and install a split. [Open FinSight AI](http://localhost:5173)

If PowerShell cannot find uv, check the installation with `winget list --id astral-sh.uv --exact` and restart VS Code or PowerShell so it picks up the updated PATH. [Windows setup](../README.md#run-locally)

## Verification and open work

- The locked installation, nine backend tests, frontend build, and browser checks passed. Real Apple and Microsoft FY2022 filings exercised ingestion, chat, follow-ups, scoped retrieval, comparisons, and source citations. [Implementation progress](IMPLEMENTATION_PROGRESS.md)
- Official FinanceBench, FinQA, TAT-QA, and ConvFinQA splits were installed and checked. Real retrieval runs used FinQA excerpts and FinanceBench PDF pages. Dataset files and saved evaluations are stored in the ignored `data/benchmarks/` directory. [Benchmark guide](BENCHMARKS.md)
- Cloud access blocked live checks for FinDER, DocFinQA, and the MultiHiertt publisher files. MultiHiertt can import an official split file. FinDER evaluation requires an independent retrieval corpus. Live Groq evaluation and checks with the default retrieval models remain open. [Implementation progress](IMPLEMENTATION_PROGRESS.md)
