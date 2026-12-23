# RetailX frontend

The public introduction is at http://localhost:5173/ and the workspace opens at http://localhost:5173/dashboard.

## Local development

Start the existing API with the configured Oracle environment from the repository root.

```powershell
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In a second terminal, use Node 22.12 or later and run the following commands.

```powershell
Set-Location frontend
npm ci
npm run dev -- --host localhost --port 5173 --strictPort
```

Development defaults to http://127.0.0.1:8000. Production uses same-origin /api unless VITE_API_BASE_URL specifies an HTTPS origin without /api. Set VITE_DATA_MODE to local or cloud for the status and freshness display. See [deployment](../docs/deployment/AWS_DEPLOYMENT.md). Vite variables are public. Keep credentials on the server.

## Data boundaries

- Analytics and the landing preview query aggregate FastAPI views. Product results are limited to the API maximum of 100 by revenue. Sorting and search operate on the returned set.
- Daily chart controls apply locally to the series. KPIs and CSV exports cover all available periods. The API does not supply currency metadata.
- Exports request fresh data. A partial file name indicates that some queries failed. Each row includes its source.
- Pipeline and cloud panels include an allowlisted subset of local reports from the reports directory. Restart Vite or rebuild after report generation. Missing reports leave the corresponding information unavailable. The warehouse status is queried separately.
- Deploy only where it is appropriate to disclose aggregate performance and operational counts. The public preview shares the same analytics access as the workspace. This frontend provides no access control.

## Checks and deployment

Run `npm run lint` and `npm run build`. Serve the resulting dist directory with a history fallback to index.html for client-side routes.
Run `node --test tests/reconciliation.test.mjs` against the original warehouse snapshot to compare the live totals and time series with the supplied reference values.
