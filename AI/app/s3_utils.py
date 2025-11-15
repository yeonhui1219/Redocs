# app/s3_utils.py
import os
from typing import Optional
import boto3
from botocore.config import Config

AWS_REGION = os.getenv("AWS_REGION", "ap-northeast-2")
S3_BUCKET = os.getenv("S3_BUCKET")  # 너희 .env에서 쓰는 버킷 변수명으로 맞춰줘

s3_client = boto3.client(
    "s3",
    region_name=AWS_REGION,
    config=Config(signature_version="s3v4"),
)

def upload_docx_and_get_url(
    key: str,
    data: bytes,
    expires_in: int = 3600,
) -> tuple[str, Optional[str]]:
    s3_client.put_object(
        Bucket=S3_BUCKET,
        Key=key,
        Body=data,
        ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    try:
        url = s3_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": S3_BUCKET, "Key": key},
            ExpiresIn=expires_in,
        )
    except Exception:
        url = None
    return key, url
