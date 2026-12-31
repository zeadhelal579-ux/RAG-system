# Bayan | Procurement Intelligence · Client Showcase

Complete original Arabic RTL React interface in standalone browser mode. Includes 32 fictional invoices across two companies, six searchable three-page supply contracts, four fictional role-based accounts, supplier and material lookup, invoice review and approval, local PDF indexing and version replacement, source-linked conversation answers, and browser-persistent data.

Browser-only demonstration uses deterministic procurement answers and local PDF text matching. The connected backend branch provides the real Gemini-powered extraction and hybrid document retrieval. Uploaded invoices can be manually reviewed; the downloadable sample reproduces the simulated extraction.

## Run
```sh
npm ci
npm run build
npm run preview -- --host 127.0.0.1 --port 9310
```
Click **zead** or the manager demo account. All sample data is fictional; uploaded PDFs stay in local browser storage. To start fresh, use a new browser profile.

## Vercel
- Framework Vite
- Branch frontend-deploy
- Root directory .
- Install npm ci
- Build npm run build
- Output dist
- No environment variables
