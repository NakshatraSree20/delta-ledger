import csv,hashlib,io,ipaddress,json,socket
from decimal import Decimal,InvalidOperation
from urllib.parse import urlsplit
import httpx
from fastapi import HTTPException
from sqlalchemy import select,desc
from sqlalchemy.orm import Session
from .models import DataSource,Snapshot,RowChange,Indicator,ScanRun,now
from .storage import put_raw,get_raw

MAX_BYTES=5*1024*1024
MAX_ROWS=10000
MAX_CHANGES=20000

def validate_public_url(value:str):
    p=urlsplit(value)
    if p.scheme not in {"http","https"} or not p.hostname or p.username or p.password:
        raise HTTPException(422,"Dataset URL must be HTTP(S) and cannot contain credentials")
    try:
        addresses={ipaddress.ip_address(x[4][0]) for x in socket.getaddrinfo(p.hostname,p.port or (443 if p.scheme=="https" else 80),type=socket.SOCK_STREAM)}
    except OSError as exc: raise HTTPException(422,"Dataset host could not be resolved") from exc
    if not addresses or any(not ip.is_global for ip in addresses):
        raise HTTPException(422,"Dataset URL must resolve only to public addresses")

def fetch_bytes(url:str,is_demo=False)->bytes:
    if not is_demo: validate_public_url(url)
    chunks=[];size=0
    with httpx.stream("GET",url,timeout=httpx.Timeout(10,connect=4),follow_redirects=False,headers={"User-Agent":"DeltaLedger/1.0"}) as response:
        response.raise_for_status()
        content_type=response.headers.get("content-type","").lower()
        if "text/html" in content_type: raise ValueError("The source returned an HTML page, not a dataset")
        for chunk in response.iter_bytes():
            size+=len(chunk)
            if size>MAX_BYTES: raise ValueError("Dataset exceeds the 5 MB snapshot limit")
            chunks.append(chunk)
    return b"".join(chunks)

def parse_rows(raw:bytes,fmt:str,key_field:str):
    text=raw.decode("utf-8-sig")
    if fmt=="csv":
        reader=csv.DictReader(io.StringIO(text))
        fields=list(reader.fieldnames or [])
        if not fields: raise ValueError("CSV must include a header row")
        rows=list(reader)
    else:
        payload=json.loads(text)
        rows=payload if isinstance(payload,list) else payload.get("data") if isinstance(payload,dict) else None
        if not isinstance(rows,list): raise ValueError("JSON source must be an array of records or an object with a data array")
        if not rows or not all(isinstance(row,dict) for row in rows): raise ValueError("JSON data must contain object records")
        fields=list(dict.fromkeys(field for row in rows for field in row))
    if not rows: raise ValueError("Dataset has no data rows")
    if len(rows)>MAX_ROWS: raise ValueError(f"Dataset exceeds the {MAX_ROWS:,} row snapshot limit")
    if key_field not in fields: raise ValueError(f"Primary key field '{key_field}' is missing")
    seen=set()
    normalized=[]
    for idx,row in enumerate(rows,1):
        if not isinstance(row,dict): raise ValueError(f"Row {idx} is not an object")
        item={field:row.get(field) for field in fields}
        key=item.get(key_field)
        if key is None or str(key)=="": raise ValueError(f"Row {idx} has an empty primary key")
        key=str(key)
        if key in seen: raise ValueError(f"Primary key '{key}' appears more than once")
        seen.add(key);item[key_field]=key;normalized.append(item)
    return fields,normalized

def indicator_values(rows:list[dict],indicators:list[Indicator]):
    result={}
    for indicator in indicators:
        if indicator.operation=="count":
            value=len(rows)
        else:
            if not indicator.field_name: raise ValueError(f"Indicator '{indicator.name}' needs a numeric field")
            vals=[]
            for row in rows:
                try: vals.append(Decimal(str(row.get(indicator.field_name))))
                except (InvalidOperation,TypeError): raise ValueError(f"Indicator '{indicator.name}' has a non-numeric value in '{indicator.field_name}'")
            value=sum(vals,Decimal(0)) if indicator.operation=="sum" else sum(vals,Decimal(0))/len(vals)
            value=float(value)
        result[indicator.name]=round(value,4) if isinstance(value,float) else value
    return result

def _val(value):
    if value is None:return None
    if isinstance(value,(dict,list)):return json.dumps(value,ensure_ascii=False,sort_keys=True)
    return str(value)

def _compact(row):
    return json.dumps(row,ensure_ascii=False,sort_keys=True)[:3000]

def create_snapshot(db:Session,source:DataSource,raw:bytes):
    content_hash=hashlib.sha256(raw).hexdigest()
    previous=db.scalar(select(Snapshot).where(Snapshot.source_id==source.id).order_by(desc(Snapshot.created_at),desc(Snapshot.id)).limit(1))
    if previous and previous.content_hash==content_hash:
        return {"status":"unchanged","snapshot_id":previous.id,"summary":previous.summary,"indicator_values":previous.indicator_values}
    fields,rows=parse_rows(raw,source.format,source.primary_key)
    indicators=list(db.scalars(select(Indicator).where(Indicator.source_id==source.id).order_by(Indicator.id)))
    values=indicator_values(rows,indicators)
    changes=[]; summary={"added_rows":0,"removed_rows":0,"changed_rows":0,"changed_cells":0,"schema_added":[],"schema_removed":[],"indicator_deltas":{}}
    old_values={}
    if previous:
        old_raw=get_raw(previous.object_key)
        old_fields,old_rows=parse_rows(old_raw,source.format,source.primary_key)
        old_by_key={str(row[source.primary_key]):row for row in old_rows};new_by_key={str(row[source.primary_key]):row for row in rows}
        for key in sorted(new_by_key.keys()-old_by_key.keys()):
            changes.append(RowChange(change_type="added",row_key=key,field_name=None,before_value=None,after_value=_compact(new_by_key[key])))
        for key in sorted(old_by_key.keys()-new_by_key.keys()):
            changes.append(RowChange(change_type="removed",row_key=key,field_name=None,before_value=_compact(old_by_key[key]),after_value=None))
        for key in sorted(new_by_key.keys()&old_by_key.keys()):
            changed=False
            for field in sorted(set(old_fields)|set(fields)):
                before=old_by_key[key].get(field);after=new_by_key[key].get(field)
                if before!=after:
                    changed=True
                    changes.append(RowChange(change_type="updated",row_key=key,field_name=field,before_value=_val(before),after_value=_val(after)))
            if changed: summary["changed_rows"]+=1
        summary["added_rows"]=len(new_by_key.keys()-old_by_key.keys())
        summary["removed_rows"]=len(old_by_key.keys()-new_by_key.keys())
        summary["changed_cells"]=sum(c.change_type=="updated" for c in changes)
        summary["schema_added"]=sorted(set(fields)-set(old_fields))
        summary["schema_removed"]=sorted(set(old_fields)-set(fields))
        old_values=previous.indicator_values or {}
        for name,value in values.items():
            if name in old_values: summary["indicator_deltas"][name]=round(float(value)-float(old_values[name]),4)
    if len(changes)>MAX_CHANGES: raise ValueError("This revision creates too many row changes to store safely")
    object_key=f"sources/{source.id}/{content_hash}.bin"
    put_raw(object_key,raw)
    snapshot=Snapshot(source_id=source.id,content_hash=content_hash,object_key=object_key,row_count=len(rows),fields=fields,summary=summary,indicator_values=values)
    db.add(snapshot);db.flush()
    for change in changes: change.snapshot_id=snapshot.id
    db.add_all(changes)
    db.commit();db.refresh(snapshot)
    return {"status":"changed" if previous else "baseline","snapshot_id":snapshot.id,"summary":summary,"indicator_values":values}

def scan_source(db:Session,source:DataSource):
    run=ScanRun(source_id=source.id,status="running");db.add(run);db.commit();db.refresh(run)
    try:
        raw=fetch_bytes(source.url,source.is_demo)
        result=create_snapshot(db,source,raw)
        source.last_scanned_at=now();source.last_scan_error=None
        run.status=result["status"];run.snapshot_id=result.get("snapshot_id");run.message=None;run.finished_at=now()
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        current=db.get(DataSource,source.id)
        run=db.get(ScanRun,run.id)
        if current: current.last_scanned_at=now();current.last_scan_error=str(exc)[:800]
        if run: run.status="error";run.message=str(exc)[:800];run.finished_at=now()
        db.commit()
        return {"status":"error","message":str(exc)[:800]}
