from datetime import timezone
from celery import Celery
from sqlalchemy import select,desc
from .config import settings
from .db import SessionLocal
from .models import DataSource,ScanRun,now
from .ingest import scan_source

celery_app=Celery("delta_ledger",broker=settings.redis_url)
celery_app.conf.update(broker_connection_retry_on_startup=True,broker_connection_retry=True,task_ignore_result=True,
    task_acks_late=True,task_reject_on_worker_lost=True,worker_prefetch_multiplier=1)
celery_app.conf.beat_schedule={"scan-due-datasets":{"task":"app.worker.scan_due_sources","schedule":15}}

@celery_app.task(name="app.worker.scan_due_sources")
def scan_due_sources():
    db=SessionLocal()
    try:
        sources=list(db.scalars(select(DataSource).where(DataSource.enabled.is_(True))))
        current=now(); due=[]
        for source in sources:
            last=source.last_scanned_at
            if last is None: due.append(source.id);continue
            if last.tzinfo is None:last=last.replace(tzinfo=timezone.utc)
            if (current-last).total_seconds()>=source.interval_seconds:due.append(source.id)
        for source_id in due:scan_source_by_id.delay(source_id)
    finally:db.close()

@celery_app.task(name="app.worker.scan_source_by_id",autoretry_for=(Exception,),retry_backoff=True,max_retries=2)
def scan_source_by_id(source_id:int):
    db=SessionLocal()
    try:
        source=db.scalar(select(DataSource).where(DataSource.id==source_id,DataSource.enabled.is_(True)))
        if source: return scan_source(db,source)
        return {"status":"skipped"}
    finally:db.close()
