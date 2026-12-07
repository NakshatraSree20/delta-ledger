# DeltaLedger

DeltaLedger records versions of changing datasets, compares rows and schemas, and shows how upstream corrections affect saved indicators. It is a data provenance and revision-impact workbench, separate from API uptime monitoring.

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

- [Detailed documentation (Markdown)](docs/PROJECT_DOCUMENTATION.md)
- [Formatted documentation (Word)](docs/PROJECT_DOCUMENTATION.docx)
- [Project overview presentation](docs/DeltaLedger_Project_Overview.pptx)
