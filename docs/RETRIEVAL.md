# Retrieval

FinSight uses **structure-aware hybrid RAG**. It preserves PDF pages and table rows as evidence, then ranks passages with both lexical and semantic search when dense retrieval is enabled.

Search filters the requested document scope and metadata before constructing BM25 candidates. Each document has a FAISS inner-product index built from normalized Sentence Transformer vectors. SQL evidence ordered by stable evidence ID supplies the vector mapping. Querying validates the index version, embedding fingerprint, dimensions, and mapping length. FAISS candidate selection uses an ID selector within each authorized index.

Reciprocal rank fusion combines lexical and dense rankings. The cross-encoder reranks the fused candidates in hybrid mode. Related evidence comes from the same authorized table or page section. The planner uses bounded year and company retrieval passes and deduplicates excerpts before generation. Configure lexical-only mode explicitly for offline functional checks.

## Chat routing

The chat backend sends general conversation and knowledge questions directly to Groq before evidence retrieval. The provider receives the user’s question and, when it refers to a previous topic, relevant earlier question text. General answers carry a label and have no PDF citations. Explicit filing requests use selected-document evidence. Ambiguous questions can be routed to filing research by Groq. Supported financial calculations still use extracted facts and Decimal.
