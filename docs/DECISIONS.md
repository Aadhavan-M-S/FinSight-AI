# Architecture decisions

- Trusted local, single-user deployment. The application binds to loopback in local development and uses a relative API prefix through Vite.
- SQLite owns source metadata and chat history. Each document has independent evidence and a separate dense index, so candidate selection begins within scope.
- A deterministic calculation engine is authoritative for financial arithmetic. Hosted generation receives a bounded evidence bundle.
- The hosted provider is Groq by default. Local verification can use an explicitly labeled mock and a separately configured lexical-only retrieval path.
- Filing and retrieval agents share a bounded tool runner. Each agent owns its tool set and task instructions. Groq selects actions and verified findings. User-visible amounts, benchmarks, and source excerpts come from local tools.
- Lab reviews read aggregate scores and derived comparisons from a finished run. Per-question reference answers and relevance labels remain in the evaluator and results browser.
