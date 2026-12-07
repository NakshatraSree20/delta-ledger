import time
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from .config import settings

def client():
    return boto3.client("s3",endpoint_url=settings.s3_endpoint,aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,region_name="us-east-1",
        config=Config(s3={"addressing_style":"path"},connect_timeout=3,read_timeout=10,retries={"max_attempts":3}))

def ensure_bucket(retries=15):
    s3=client()
    for attempt in range(retries):
        try:
            s3.head_bucket(Bucket=settings.s3_bucket)
            return s3
        except Exception:
            try:
                s3.create_bucket(Bucket=settings.s3_bucket)
                return s3
            except Exception:
                if attempt==retries-1: raise
                time.sleep(min(1+attempt,4))
    return s3

def put_raw(key:str,body:bytes):
    client().put_object(Bucket=settings.s3_bucket,Key=key,Body=body,ContentType="application/octet-stream")

def get_raw(key:str)->bytes:
    return client().get_object(Bucket=settings.s3_bucket,Key=key)["Body"].read()
