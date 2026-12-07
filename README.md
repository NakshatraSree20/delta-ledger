# DeltaLedger

DeltaLedger records versions of changing datasets, compares rows and schemas, and shows how upstream corrections affect saved indicators. It is a data provenance and revision-impact workbench, separate from API uptime monitoring.

## Technology

- **Frontend:** React 18, TypeScript 5.7, Vite 6.4, Lucide
- **API:** Python 3.12, FastAPI 0.115, Uvicorn, Pydantic Settings
- **Metadata:** PostgreSQL 16, SQLAlchemy 2.0
- **Raw snapshots:** RustFS 1.0.7 S3-compatible storage, Boto3
- **Workers and delivery:** Redis 7, Celery 5.4, Kombu, Docker Compose, Nginx

## What makes this implementation distinct

DeltaLedger ties original bytes and SHA-256 identity to version metadata, primary-key row diffs, field-level before/after values, and recalculated indicators. Identical bytes are deduplicated, and a failed scan leaves the last successful snapshot accessible. This is a project-specific implementation, not a claim that no comparable data-lineage products exist.

## Captured demo result

The local dashboard showed **1 tracked source**, **4 rows**, **3 changed rows**, and **0 scan errors**. Its seeded comparison showed total value **177,100 → 162,700 (−14,400)** and permit count **450 → 427 (−23)**, with one row added, one removed, and one updated. These are reproducible demo values, not live external dataset claims.

## Run it

1. Copy `.env.example` to `.env` and replace the database and object-store credentials. RustFS provides the local S3-compatible snapshot store.
2. Run `docker compose up --build -d`.
3. Open http://localhost:5180. API docs: http://localhost:8010/docs.

The demo source starts at version 1. Use **Scan now** to fetch version 2 and see a revised historical figure, one new row, a removed row, and metric impact. The worker repeats scans on a schedule.

## Verify

- Backend: `cd backend; python -m pip install -r requirements.txt; python -m pytest`
- Frontend: `cd frontend; npm ci; npm run build`

## How it works

- CSV and JSON endpoints are fetched by a bounded worker with URL validation and request timeouts.
- Raw source bytes are retained in RustFS with a content hash; metadata and impact summaries live in PostgreSQL.
- Stable primary keys let the diff engine report added, removed, and changed rows and fields.
- Saved sum, average, and row-count indicators are recomputed for every snapshot, with before/after values.
- Redis and Celery schedule and queue scans. A transient scan failure is recorded without deleting the last good snapshot.

The demo is deterministic. Public datasets may revise in any direction; DeltaLedger reports observed evidence and does not infer why a publisher changed a value.

## Production notes

Use HTTPS, private object-store credentials, and an authenticated deployment boundary before exposing this service. Public URL validation rejects local and private network targets. Enable TLS in the reverse proxy and back up PostgreSQL and RustFS together. The current API does not provide user authentication.

## Project handoff

- [Detailed project walkthrough (PowerPoint)](docs/DeltaLedger_Detailed_Project_Overview.pptx)
- [Detailed documentation (Markdown)](docs/PROJECT_DOCUMENTATION.md)
- [Formatted documentation (Word)](docs/PROJECT_DOCUMENTATION.docx)
