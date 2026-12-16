# Deployment Guide

## Docker Compose (Recommended)
1. Copy `.env.example` to `.env` and set a strong `JWT_SECRET` and PostgreSQL password.
2. Start all services:
   ```bash
   docker compose up --build -d
   ```
3. Verify health:
   ```bash
   curl http://localhost:8000/api/v1/health
   ```
4. Open the UI at `http://localhost:8080`.

## Local Development (Without Docker)
- **PostgreSQL 16** (or SQLite for tests): set `DATABASE_URL` in `.env`.
- **Migrations**: `cd proforma-main && alembic upgrade head`
- **Backend**: `cd proforma-main && PROFORMA_OFFLINE=1 uvicorn backend.app.main:app --reload --port 8000`
- **Frontend**: `cd frontend && npm run dev` (proxies `/api` and `/files` to `127.0.0.1:8000`).
