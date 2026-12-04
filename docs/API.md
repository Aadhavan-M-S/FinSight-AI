# REST API

The FastAPI OpenAPI document is served at /openapi.json and the interactive documentation at /docs. Routes below use the /api/v1 prefix.

| Area | Endpoints |
| --- | --- |
| Documents | POST /documents/upload, GET /documents, GET /documents/{id}, GET /documents/{id}/status, GET /documents/{id}/file, GET /documents/{id}/pages/{page}, POST /documents/{id}/reprocess, DELETE /documents/{id} |
| Chat | POST and GET /chat/sessions, GET/PATCH/DELETE /chat/sessions/{id}, GET /chat/sessions/{id}/messages, POST /chat/sessions/{id}/query |
| Search | POST /retrieval/search, GET /evidence/{id} |
| Financials | GET /companies, GET /companies/{id}/financials, POST /financials/compare, POST /financials/calculate |
| Filing analysis | POST /analysis/statement-checks, POST /analysis/revenue-drivers and /analysis/revenue-drivers/ask, POST /analysis/filing-changes and /analysis/filing-changes/ask |
| Retrieval Lab | POST /evaluations/lab, GET /evaluations?task=retrieval_lab, POST /evaluations/{id}/agent-review, GET /evaluations/{id}/results, GET /evaluations/{id}/export |
| System | GET /health, GET /system/status |

Upload uses repeated multipart files fields and optional company and year overrides. It returns accepted document records and per-file errors. Check document status before querying. Single mode takes exactly one document and research mode takes at least two distinct document IDs. Search and financial analysis require explicit document IDs. The optional session_id evidence parameter verifies the active session scope.

Statement Checks takes `document_id` and optional `year`. Revenue Drivers takes `document_id`, `earlier_year`, and `later_year`. Filing Change Tracker takes `earlier_id` and `later_id` for the same indexed company in chronological order. Each `/ask` route also takes `question` and restricts its answer to that analysis.

Retrieval Lab takes `variant` (`windows` or `hybrid`), `limit` (1–30), and `top_k` (1–20). It requires the installed FinanceBench public split and returns a background evaluation run.

Agent reviews return `answer`, `citations`, and `agent` with the execution mode, recorded tool steps, and any fallback notice. Statement Checks returns this object in `review` alongside its reconciliation output. The two `/ask` routes return the review directly. The Lab review takes a finished comparison ID and uses paired scoring and timing data.
