from datetime import datetime,timezone
from typing import Optional
from sqlalchemy import String,Integer,Boolean,DateTime,ForeignKey,Text,JSON,Float,Index
from sqlalchemy.orm import Mapped,mapped_column,relationship
from .db import Base

def now(): return datetime.now(timezone.utc)

class DataSource(Base):
    __tablename__="data_sources"
    id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(160))
    url:Mapped[str]=mapped_column(String(2048))
    format:Mapped[str]=mapped_column(String(12),default="csv")
    primary_key:Mapped[str]=mapped_column(String(120))
    interval_seconds:Mapped[int]=mapped_column(Integer,default=300)
    enabled:Mapped[bool]=mapped_column(Boolean,default=True)
    is_demo:Mapped[bool]=mapped_column(Boolean,default=False)
    last_scanned_at:Mapped[Optional[datetime]]=mapped_column(DateTime(timezone=True),nullable=True)
    last_scan_error:Mapped[Optional[str]]=mapped_column(Text,nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    snapshots=relationship("Snapshot",back_populates="source",cascade="all,delete-orphan")
    indicators=relationship("Indicator",back_populates="source",cascade="all,delete-orphan")

class Snapshot(Base):
    __tablename__="snapshots"
    __table_args__=(Index("ix_snapshot_source_created","source_id","created_at"),)
    id:Mapped[int]=mapped_column(primary_key=True)
    source_id:Mapped[int]=mapped_column(ForeignKey("data_sources.id",ondelete="CASCADE"),index=True)
    content_hash:Mapped[str]=mapped_column(String(64),index=True)
    object_key:Mapped[str]=mapped_column(String(512))
    row_count:Mapped[int]=mapped_column(Integer)
    fields:Mapped[list]=mapped_column(JSON)
    summary:Mapped[dict]=mapped_column(JSON,default=dict)
    indicator_values:Mapped[dict]=mapped_column(JSON,default=dict)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    source=relationship("DataSource",back_populates="snapshots")
    changes=relationship("RowChange",back_populates="snapshot",cascade="all,delete-orphan")

class RowChange(Base):
    __tablename__="row_changes"
    __table_args__=(Index("ix_change_snapshot_type","snapshot_id","change_type"),)
    id:Mapped[int]=mapped_column(primary_key=True)
    snapshot_id:Mapped[int]=mapped_column(ForeignKey("snapshots.id",ondelete="CASCADE"),index=True)
    change_type:Mapped[str]=mapped_column(String(20))
    row_key:Mapped[str]=mapped_column(String(240))
    field_name:Mapped[Optional[str]]=mapped_column(String(160),nullable=True)
    before_value:Mapped[Optional[str]]=mapped_column(Text,nullable=True)
    after_value:Mapped[Optional[str]]=mapped_column(Text,nullable=True)
    snapshot=relationship("Snapshot",back_populates="changes")

class Indicator(Base):
    __tablename__="indicators"
    id:Mapped[int]=mapped_column(primary_key=True)
    source_id:Mapped[int]=mapped_column(ForeignKey("data_sources.id",ondelete="CASCADE"),index=True)
    name:Mapped[str]=mapped_column(String(120))
    operation:Mapped[str]=mapped_column(String(16))
    field_name:Mapped[Optional[str]]=mapped_column(String(120),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    source=relationship("DataSource",back_populates="indicators")

class ScanRun(Base):
    __tablename__="scan_runs"
    id:Mapped[int]=mapped_column(primary_key=True)
    source_id:Mapped[int]=mapped_column(ForeignKey("data_sources.id",ondelete="CASCADE"),index=True)
    status:Mapped[str]=mapped_column(String(20))
    message:Mapped[Optional[str]]=mapped_column(Text,nullable=True)
    snapshot_id:Mapped[Optional[int]]=mapped_column(ForeignKey("snapshots.id",ondelete="SET NULL"),nullable=True)
    started_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    finished_at:Mapped[Optional[datetime]]=mapped_column(DateTime(timezone=True),nullable=True)
