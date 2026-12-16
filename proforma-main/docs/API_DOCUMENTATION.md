# API Documentation

Base prefix: `/api/v1` (Interactive OpenAPI docs at `/api/docs` and `/api/redoc`).

| Group | Endpoints |
|---|---|
| **Health** | `GET /health` |
| **Auth** | `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `GET /auth/me` |
| **Providers & Companies** | `GET /providers`, `GET/POST /workspaces`, `GET/POST /workspaces/{id}/companies`, `POST /companies/{id}/ingest`, `GET /companies/{id}/statements`, `GET /companies/{id}/filings`, `GET /companies/{id}/facts`, `GET /companies/{id}/metrics`, `GET/POST /companies/{id}/redflags` |
| **Deals & Merger** | `GET/POST /deals`, `GET/PATCH/DELETE /deals/{id}`, `POST /deals/{id}/clone`, `GET/PUT /deals/{id}/assumptions`, `GET /deals/{id}/models`, `GET /deals/{id}/bundle`, `POST /deals/{id}/merger/run` |
| **Valuation** | `POST /valuation/dcf`, `POST /valuation/comps`, `POST /valuation/reverse-dcf`, `POST /valuation/football-field`, `GET /valuation/precedents` |
| **LBO** | `POST /lbo/run`, `GET /lbo/schedules/{model_run_id}`, `POST /lbo/sensitivities` |
| **Risk** | `GET/POST /risk/simulations`, `POST /risk/simulations/{id}/run`, `GET/DELETE /risk/simulations/{id}`, `GET /risk/simulations/{id}/samples`, `GET /risk/simulations/{id}/tornado`, `GET /risk/simulations/{id}/heatmap`, `POST /risk/reverse-stress`, `GET/POST /risk/scenarios`, `POST /risk/scenarios/{id}/duplicate`, `DELETE /risk/scenarios/{id}`, `POST /risk/scenarios/compare` |
| **Integration (PMI)** | `GET/POST /integration/projects`, `DELETE /integration/projects/{id}`, `GET /integration/projects/{id}/rollup`, `GET/POST/PATCH /integration/milestones`, `GET/POST/PATCH/DELETE /integration/synergies`, `GET /integration/synergies/{deal_id}/realization`, `GET/POST /integration/actuals`, `POST /integration/actuals/import`, `GET /integration/actuals/{deal_id}/vs-plan`, `GET /integration/{deal_id}/attribution` |
| **Comparison** | `GET /comparison/categories`, `GET/PUT /comparison/weights/{ws_id}`, `POST /comparison/rank`, `GET /comparison/rankings/{ws_id}`, `GET /comparison/matrix`, `GET /comparison/export` |
| **AI Assistant** | `POST /ai/query`, `POST /ai/memo-draft` |
| **Reports & Audit** | `GET/POST /reports`, `GET /reports/{id}/download`, `GET /reports/{id}/checksum`, `GET /audit` |
