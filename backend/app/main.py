from contextlib import asynccontextmanager
import csv,io,logging,redis
from fastapi import FastAPI,Depends,HTTPException,Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from sqlalchemy import select,desc,func
from sqlalchemy.orm import Session
from . import models,schemas
from .config import settings
from .db import Base,engine,SessionLocal,get_db
from .ingest import validate_public_url,scan_source
from .storage import ensure_bucket,get_raw

logger=logging.getLogger("delta_ledger")
DEMO_V1=[
 {"record_id":"P-1001","month":"2026-10","district":"North","permits":120,"value_usd":48000},
 {"record_id":"P-1002","month":"2026-10","district":"South","permits":95,"value_usd":36100},
 {"record_id":"P-1003","month":"2026-11","district":"North","permits":130,"value_usd":52000},
 {"record_id":"P-1004","month":"2026-11","district":"South","permits":105,"value_usd":41000},
]
DEMO_V2=[
 {"record_id":"P-1001","month":"2026-10","district":"North","permits":120,"value_usd":48000},
 {"record_id":"P-1002","month":"2026-10","district":"South","permits":95,"value_usd":35100},
 {"record_id":"P-1003","month":"2026-11","district":"North","permits":130,"value_usd":52000},
 {"record_id":"P-1005","month":"2026-11","district":"West","permits":82,"value_usd":27600},
]

def _csv(rows):
    output=io.StringIO();writer=csv.DictWriter(output,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows);return output.getvalue().encode()

@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(bind=engine)
    ensure_bucket()
    db=SessionLocal()
    try:
        demo=db.scalar(select(models.DataSource).where(models.DataSource.is_demo.is_(True)))
        if not demo:
            demo=models.DataSource(name="Regional construction permits",url="http://api:8000/demo/permits.csv",format="csv",primary_key="record_id",interval_seconds=3600,is_demo=True,last_scanned_at=models.now())
            db.add(demo);db.flush()
            db.add_all([models.Indicator(source_id=demo.id,name="Total permit value",operation="sum",field_name="value_usd"),
                        models.Indicator(source_id=demo.id,name="Total permits",operation="sum",field_name="permits")])
            db.commit();db.refresh(demo)
            from .ingest import create_snapshot
            create_snapshot(db,demo,_csv(DEMO_V1))
    except Exception:
        db.rollback();logger.exception("Demo setup failed; API will start and report readiness errors")
    finally:db.close()
    yield

app=FastAPI(title="DeltaLedger API",version="1.0.0",description="Dataset revision and impact tracking",lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=[x.strip() for x in settings.frontend_origins.split(",")],allow_credentials=True,allow_methods=["*"],allow_headers=["*"])

@app.get("/health/live",tags=["health"])
def live():return {"status":"ok"}

@app.get("/health/ready",tags=["health"])
def ready(db:Session=Depends(get_db)):
    try:
        db.execute(select(1));r=redis.Redis.from_url(settings.redis_url,socket_connect_timeout=1,socket_timeout=1)
        try:r.ping()
        finally:r.close()
        ensure_bucket()
        return {"status":"ready","database":"ok","redis":"ok","object_store":"ok"}
    except Exception as exc:raise HTTPException(503,"A required dependency is unavailable") from exc

@app.get("/demo/permits.csv",tags=["demo"],include_in_schema=False)
def demo_permits():return Response(_csv(DEMO_V2),media_type="text/csv")

def get_source(db,source_id):
    source=db.get(models.DataSource,source_id)
    if not source:raise HTTPException(404,"Dataset source not found")
    return source

@app.get("/api/summary",tags=["overview"])
def summary(db:Session=Depends(get_db)):
    sources=list(db.scalars(select(models.DataSource).order_by(models.DataSource.id)))
    latest=[];total_rows=0;changed_rows=0;latest_change=None
    for source in sources:
        snap=db.scalar(select(models.Snapshot).where(models.Snapshot.source_id==source.id).order_by(desc(models.Snapshot.created_at),desc(models.Snapshot.id)).limit(1))
        if snap:
            total_rows+=snap.row_count;changed_rows+=snap.summary.get("added_rows",0)+snap.summary.get("removed_rows",0)+snap.summary.get("changed_rows",0)
            latest.append({"id":source.id,"name":source.name,"latest_snapshot":snap.id,"row_count":snap.row_count,"status":"changed" if snap.summary.get("added_rows",0)+snap.summary.get("removed_rows",0)+snap.summary.get("changed_rows",0)>0 else "stable","created_at":snap.created_at})
            if latest_change is None or snap.created_at>latest_change:latest_change=snap.created_at
        else:latest.append({"id":source.id,"name":source.name,"latest_snapshot":None,"row_count":0,"status":"pending","created_at":None})
    errors=db.scalar(select(func.count()).select_from(models.DataSource).where(models.DataSource.last_scan_error.is_not(None))) or 0
    return {"sources":len(sources),"rows_in_latest_snapshots":total_rows,"changed_rows_in_latest_snapshots":changed_rows,
            "sources_with_scan_errors":errors,"latest_change_at":latest_change,"datasets":latest}

@app.get("/api/sources",tags=["sources"])
def list_sources(db:Session=Depends(get_db)):
    result=[]
    for source in db.scalars(select(models.DataSource).order_by(models.DataSource.created_at)):
        snap=db.scalar(select(models.Snapshot).where(models.Snapshot.source_id==source.id).order_by(desc(models.Snapshot.created_at),desc(models.Snapshot.id)).limit(1))
        result.append({"id":source.id,"name":source.name,"url":source.url,"format":source.format,"primary_key":source.primary_key,
            "interval_seconds":source.interval_seconds,"enabled":source.enabled,"is_demo":source.is_demo,"last_scanned_at":source.last_scanned_at,
            "last_scan_error":source.last_scan_error,"latest_snapshot_id":snap.id if snap else None,"latest_hash":snap.content_hash if snap else None,
            "row_count":snap.row_count if snap else 0,"latest_summary":snap.summary if snap else {},"indicator_values":snap.indicator_values if snap else {},
            "created_at":source.created_at})
    return result

@app.post("/api/sources",status_code=201,tags=["sources"])
def add_source(body:schemas.SourceCreate,db:Session=Depends(get_db)):
    validate_public_url(str(body.url))
    src=models.DataSource(name=body.name,url=str(body.url),format=body.format,primary_key=body.primary_key,interval_seconds=body.interval_seconds)
    db.add(src);db.flush()
    for item in body.indicators:
        if item.operation!="count" and not item.field_name:raise HTTPException(422,f"Indicator '{item.name}' requires a field name")
        db.add(models.Indicator(source_id=src.id,name=item.name,operation=item.operation,field_name=item.field_name))
    db.commit();db.refresh(src)
    initial=scan_source(db,src)
    return {"source_id":src.id,"source_name":src.name,"initial_scan":initial}

@app.post("/api/sources/{source_id}/scan",tags=["sources"])
def scan_now(source_id:int,db:Session=Depends(get_db)):
    source=get_source(db,source_id)
    return scan_source(db,source)

@app.get("/api/sources/{source_id}/snapshots",response_model=list[schemas.SnapshotOut],tags=["snapshots"])
def snapshots(source_id:int,limit:int=Query(default=50,ge=1,le=200),db:Session=Depends(get_db)):
    get_source(db,source_id)
    return list(db.scalars(select(models.Snapshot).where(models.Snapshot.source_id==source_id).order_by(desc(models.Snapshot.created_at),desc(models.Snapshot.id)).limit(limit)))

@app.get("/api/sources/{source_id}/changes",tags=["snapshots"])
def changes(source_id:int,snapshot_id:int|None=None,limit:int=Query(default=200,ge=1,le=1000),db:Session=Depends(get_db)):
    get_source(db,source_id)
    target=snapshot_id or db.scalar(select(models.Snapshot.id).where(models.Snapshot.source_id==source_id).order_by(desc(models.Snapshot.created_at),desc(models.Snapshot.id)).limit(1))
    if not target:return []
    snap=db.scalar(select(models.Snapshot).where(models.Snapshot.id==target,models.Snapshot.source_id==source_id))
    if not snap:raise HTTPException(404,"Snapshot not found for this dataset")
    return [{"id":c.id,"change_type":c.change_type,"row_key":c.row_key,"field_name":c.field_name,"before_value":c.before_value,"after_value":c.after_value}
            for c in db.scalars(select(models.RowChange).where(models.RowChange.snapshot_id==target).order_by(models.RowChange.id).limit(limit))]

@app.get("/api/sources/{source_id}/runs",tags=["scans"])
def runs(source_id:int,limit:int=Query(default=20,ge=1,le=100),db:Session=Depends(get_db)):
    get_source(db,source_id)
    return [{"id":r.id,"status":r.status,"message":r.message,"snapshot_id":r.snapshot_id,"started_at":r.started_at,"finished_at":r.finished_at}
            for r in db.scalars(select(models.ScanRun).where(models.ScanRun.source_id==source_id).order_by(desc(models.ScanRun.started_at)).limit(limit))]

@app.get("/api/snapshots/{snapshot_id}/raw",tags=["snapshots"])
def raw_snapshot(snapshot_id:int,db:Session=Depends(get_db)):
    snap=db.get(models.Snapshot,snapshot_id)
    if not snap:raise HTTPException(404,"Snapshot not found")
    return Response(get_raw(snap.object_key),media_type="application/octet-stream",headers={"Content-Disposition":f'attachment; filename="dataset-{snapshot_id}.bin"'})
