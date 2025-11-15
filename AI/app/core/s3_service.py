# app/s3_service.py
from dataclasses import dataclass
from typing import Optional, List, Tuple
from pathlib import Path
from botocore.exceptions import ClientError
from .config import s3, S3_BUCKET, FINAL_PREFIX

def s3_read_text(bucket: str, key: str) -> str:
    obj = s3.get_object(Bucket=bucket, Key=key)
    return obj["Body"].read().decode("utf-8")

def s3_read_text_optional(bucket: str, key: str) -> Optional[str]:
    try:
        return s3_read_text(bucket, key)
    except ClientError as e:
        if e.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
            return None
        raise

def s3_put_bytes(bucket: str, key: str, data: bytes, content_type: str):
    s3.put_object(Bucket=bucket, Key=key, Body=data, ContentType=content_type)

@dataclass
class FinalItem:
    job_id: Optional[str]
    file_id: str
    json_key: str

def parse_job_file_from_key(key: str, doc_type: str, company_slug: str) -> Tuple[Optional[str], str]:
    parts = key.split("/")
    if len(parts) < 4:
        return None, Path(parts[-1]).stem
    if len(parts) >= 6 and parts[-1] == "rules.json":
        job_id = parts[-3]
        file_id = parts[-2]
        return job_id, file_id
    if len(parts) >= 5:
        if parts[-3] == company_slug:
            return None, Path(parts[-1]).stem
        return parts[-2], Path(parts[-1]).stem
    return None, Path(parts[-1]).stem

def list_company_json_items(doc_type: str, company_slug: str) -> List[FinalItem]:
    import os
    prefix = f"{FINAL_PREFIX}/{doc_type}/{company_slug}/"
    items: List[FinalItem] = []
    paginator = s3.get_paginator("list_objects_v2")
    S3_JOB_BUCKET = os.getenv("S3_JOB_BUCKET")
    bucket = S3_JOB_BUCKET if S3_JOB_BUCKET else S3_BUCKET
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if not key.endswith(".json"):
                continue
            job_id, file_id = parse_job_file_from_key(key, doc_type, company_slug)
            items.append(FinalItem(job_id=job_id, file_id=file_id, json_key=key))
    return items

