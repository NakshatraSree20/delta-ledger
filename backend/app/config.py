import secrets
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config=SettingsConfigDict(env_file=".env",extra="ignore")
    database_url:str="sqlite:///./delta_ledger.db"
    redis_url:str="redis://localhost:6379/0"
    jwt_secret:str=Field(default_factory=lambda:secrets.token_urlsafe(48))
    s3_endpoint:str="http://localhost:9000"
    s3_access_key:str="delta-ledger"
    s3_secret_key:str="local-rustfs-change-me-12345"
    s3_bucket:str="dataset-snapshots"
    frontend_origins:str="http://localhost:5180"

settings=Settings()
