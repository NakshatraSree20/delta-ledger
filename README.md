# DeltaLedger

DeltaLedger records versions of changing datasets, compares rows and schemas, and shows how upstream corrections affect saved indicators. It is a data provenance and revision-impact workbench, separate from API uptime monitoring.

## Technology stack

> **React + TypeScript · FastAPI · PostgreSQL · RustFS · Redis + Celery**

![React 18](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript 5.7](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white)
![FastAPI 0.115](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![RustFS 1.0.7](https://img.shields.io/badge/RustFS-1.0.7-7B61FF)
![Redis 7](https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white)
![Celery 5.4](https://img.shields.io/badge/Celery-5.4-37814A)

**Frontend:** Vite 6.4 and Lucide · **API:** Uvicorn and Pydantic Settings · **Metadata:** SQLAlchemy 2.0 · **Object storage:** S3-compatible RustFS with Boto3 · **Delivery:** Docker Compose and Nginx

## What makes this implementation distinct

DeltaLedger ties original bytes and SHA-256 identity to version metadata, primary-key row diffs, field-level before/after values, and recalculated indicators. Identical bytes are deduplicated, and a failed scan leaves the last successful snapshot accessible. This is a project-specific implementation, not a claim that no comparable data-lineage products exist.

## Results

The recorded seeded comparison contains **1 tracked source**, **4 rows**, **3 changed rows**, and **0 scan errors**. Total value changed from **177,100 to 162,700 (−14,400)** and permit count changed from **450 to 427 (−23)**; the row diff contains one addition, one removal, and one update. These are reproducible demo values, not live external dataset claims.

![DeltaLedger seeded demo results summary](docs/delta-ledger-demo-results.svg)

The graphic summarizes the recorded seeded comparison. It is not a dashboard screenshot. The local dashboard currently needs its API services running to display live results.

## Run it

1. Copy `.env.example` to `.env` and replace the database and object-store credentials. RustFS provides the local S3-compatible snapshot store.
2. Run `docker compose up --build -d`.
3. Open http://localhost:5180. API docs: http://localhost:8010/docs.

The demo source starts at version 1. Use **Scan now** to fetch version 2 and see a revised historical figure, one new row, a removed row, and metric impact. The worker repeats scans on a schedule.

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
