from datetime import datetime
from pydantic import BaseModel,Field,HttpUrl,ConfigDict

class IndicatorCreate(BaseModel):
    name:str=Field(min_length=2,max_length=120)
    operation:str=Field(pattern="^(sum|average|count)$")
    field_name:str|None=None

class SourceCreate(BaseModel):
    name:str=Field(min_length=2,max_length=160)
    url:HttpUrl
    format:str=Field(default="csv",pattern="^(csv|json)$")
    primary_key:str=Field(min_length=1,max_length=120)
    interval_seconds:int=Field(default=300,ge=60,le=86400)
    indicators:list[IndicatorCreate]=Field(default_factory=list,max_length=12)

class SourceOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id:int;name:str;url:str;format:str;primary_key:str;interval_seconds:int;enabled:bool
    last_scanned_at:datetime|None;last_scan_error:str|None;created_at:datetime

class SnapshotOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id:int;source_id:int;content_hash:str;row_count:int;fields:list[str];summary:dict;indicator_values:dict;created_at:datetime

class DemoMutation(BaseModel):
    revision:int=Field(ge=1,le=2)
