# DeltaLedger — Dataset Provenance & Revision Impact

> Independent project handoff. Captured from the local demo on 7 December 2026. This document describes implemented behavior and its current safety boundaries; it is not a claim of production certification.

## Purpose

DeltaLedger tracks changing CSV/JSON sources as immutable snapshots, compares row and field changes using a stable primary key, and recomputes saved indicators so users can see the impact of upstream revisions. It is a dataset provenance workbench, separate from API uptime monitoring.

## Architecture and data flow

```text
Browser (React/TypeScript) → FastAPI → PostgreSQL metadata and summaries
                                  ├→ Redis → Celery worker / scheduler
                                  └→ RustFS S3-compatible raw snapshot objects
```

1. The operator registers a public source URL, format, primary key, scan interval, and optional indicators.
2. The API validates the public target and a bounded worker fetches the source with timeout and size controls.
3. Raw bytes are hashed and retained in RustFS; normalized rows, hashes, and summary metadata are stored in PostgreSQL.
4. Subsequent versions compare stable keys and fields to report additions, removals, and updates.
5. Saved count/sum/average indicators are recomputed and displayed with before/after values.
6. Redis/Celery schedule repeat scans; a failed scan is recorded while the last good snapshot remains available.

## Implemented capabilities

- CSV and JSON ingestion with primary-key based row comparison.
- Raw snapshot retention in RustFS and SHA-256 content hashes.
- PostgreSQL source, version, row-diff, and indicator metadata.
- Added/removed/updated row summaries and schema/field-level change reporting.
- Saved count, sum, and average indicator deltas between snapshots.
- Scheduled Celery scans through Redis, with durable prior snapshots across failed scans.
- URL validation designed to reject local/private network targets, plus request timeouts and response limits.
- Readiness endpoints for PostgreSQL, Redis, and object storage.
- Local demo that changes between two permit dataset versions for a reproducible walkthrough.

## Local run and verification

1. Install Docker Desktop and Compose.
2. Copy `.env.example` to `.env`; replace database and RustFS credentials with unique values.
3. Run `docker compose up --build -d` from this repository.
4. Open `http://localhost:5180`; API docs are at `http://localhost:8010/docs`.
5. Select the seeded Regional construction permits dataset and choose **Scan now**. The second version demonstrates one added row, one removed row, one updated field, and changed total indicators.
6. Run backend tests with `cd backend; python -m pip install -r requirements.txt; python -m pytest`; build frontend with `cd frontend; npm ci; npm run build`.

## Storage and operations

Compose exposes the app, API, and RustFS console on loopback for local development. Persistent named volumes hold PostgreSQL and RustFS data. Back up and restore the database and object store together because snapshot metadata references raw objects. Use `.env.example` for configuration; do not commit `.env`, source datasets with private information, or real API credentials. For deployment use managed PostgreSQL/object storage, private bucket policies, TLS, access control, backups, retention policy, and resource monitoring.

## Security and reliability boundaries

DeltaLedger fetches external URLs, so URL validation and response bounds are important controls. Enforce network egress restrictions in deployment as a second layer against DNS rebinding and unusual routing. The current API has no user authentication/authorization layer; the local Compose ports are bound to loopback, and the project must sit behind an authenticated HTTPS boundary before any wider exposure. Example Compose passwords are development-only. No system can guarantee zero crashes; startup health checks, bounded fetches, worker scheduling, persistent snapshots, and retaining last-good data reduce common failure impact. The tool records observed differences; it does not establish why a publisher changed data or whether the source is correct.

## Captured demo result

The local dashboard showed one tracked source, four latest rows, three changed rows, and zero scan errors. The latest snapshot reported total permit value of 162,700 (a -14,400 change) and total permits of 427 (a -23 change). The visible diff showed one added record, one removed record, and one updated value. These figures are reproducible demo values, not live claims about an external dataset.

## Deployment checklist

- Add authenticated authorization, TLS, and restrictive network egress before wider exposure.
- Replace all sample credentials and protect object-store access.
- Define supported file size/row limits, retention, cleanup and backup/restore policy.
- Add rate limiting, audit logging, monitoring, and scan failure alert delivery for the deployment.
- Run migrations/schema checks, backend tests, frontend build, Compose readiness checks, and an end-to-end scan/diff/restore walkthrough.

## Repository map

- `frontend/`: React + TypeScript provenance console and Nginx proxy.
- `backend/app/`: FastAPI routes, ingestion/diff logic, object storage, models, Celery tasks.
- `backend/tests/`: ingestion and diff unit tests.
- `docker-compose.yml`: isolated local PostgreSQL, Redis, RustFS, API, worker, scheduler and frontend.
- `.env.example`: safe configuration template.
