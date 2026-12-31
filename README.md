# Bayan · AI and RAG
The AI implementation is integrated with the FastAPI backend. This branch includes the complete runtime modules and evaluation scripts required to reproduce its behavior.
- app/llm: Gemini client, tool orchestration, grounded answers and SSE events.
- app/rag: contract PDF indexing, lexical and semantic retrieval.
- app/capture: invoice extraction, normalization, validation.
- app/tools: permission-aware purchasing and analytics tools.
- evals and scripts: reproducible synthetic invoice generation and evaluation.
- data: attributed Austin procurement sample; AraReceipt source manifest and notice. Receipt JPEGs remain local while original-image redistribution terms are verified.
Install requirements-dev.txt in Python 3.12+, configure .env from .env.example, provision PostgreSQL and run alembic upgrade head. Gemini requires your own API key and configured model. Run python -m pytest -q; for database integration tests configure TEST_DATABASE_URL.
