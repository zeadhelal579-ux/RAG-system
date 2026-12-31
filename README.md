# Bayan | بيان — Procurement RAG & Invoice Intelligence

An Arabic-first procurement intelligence platform for teams that need reliable answers from approved supplier invoices and supply contracts. Bayan combines structured purchasing analytics, document extraction and source-grounded conversations.

## Capabilities

- Arabic RTL React interface with a responsive chat workspace, conversation history and source previews.
- Invoice upload, extraction, review, validation and approval with optimistic revision checks.
- Supplier, material and price-history queries; amounts derive from approved purchase orders.
- PDF contract indexing, hybrid lexical/semantic search, cited passages and document version replacement.
- Multi-tenant roles and permissions with PostgreSQL, FastAPI, Gemini tool orchestration and SSE streaming.

## Repository branches

| Branch | Purpose |
|---|---|
| [frontend](../../tree/frontend) | Original connected React/TypeScript application and browser demo mode |
| [frontend-deploy](../../tree/frontend-deploy) | Standalone showcase with 32 fictional invoices, 6 searchable PDF contracts, four accounts and local review/answer workflows |
| [backend](../../tree/backend) | FastAPI, PostgreSQL, Alembic, secure storage and worker, API contract and tests |
| [ai](../../tree/ai) | Integrated RAG, Gemini, invoice capture, tool orchestration, evaluation source and attributed data references |
| [system-design](../../tree/system-design) | Interactive system architecture atlas, original design documents and diagrams |

## Deploy the client showcase on Vercel

Import the repository, select **frontend-deploy**, framework **Vite**, root **.**, install **npm ci**, build **npm run build**, output **dist**. No external service or environment variable is required. Click **zead** for the demo workspace, try a supplier question, or ask about payment terms in contract BAYAN-CU-2026-01 and open the cited PDF.

The showcase uses fictional seeded records, deterministic local answers, text extraction from uploaded PDFs, and IndexedDB. Original Gemini-backed invoice extraction and retrieval require a configured connected backend. Local databases, credentials and third-party receipt images with unresolved redistribution terms remain on the development machine.

## Connected setup

Check out frontend and backend into sibling folders named `front-end` and `back-end`. Follow backend README for PostgreSQL, migrations, environment variables and Docker Compose. It requires your own Gemini API key for live generation and extraction.
