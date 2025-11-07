#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Redocs S3→SQS 워커
- S3 업로드 알림(SQS) 수신
- 해당 S3 객체 다운로드 → input/{type}/{companySlug}/{jobId}/ 로컬 저장
- main.py의 mode_pipeline() 호출하여 규칙 추출 및 차이점 추출
- 결과 review.json을 S3에 업로드
"""

import os
import json
import time
import logging
import traceback
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional, Tuple, Dict, List

import boto3
from botocore.exceptions import ClientError
from urllib.parse import unquote_plus

# main.py의 mode_pipeline 함수 import
from main import mode_pipeline

# ──────────────────────────────────────────────────────────────────────────────
# 설정 (환경변수로 덮어쓰기 가능)
# ──────────────────────────────────────────────────────────────────────────────
AWS_REGION       = os.environ.get("AWS_REGION", "ap-northeast-2")
AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY")
AWS_SESSION_TOKEN = os.environ.get("AWS_SESSION_TOKEN")  # 임시 자격증명용 (선택)
QUEUE_URL        = os.environ.get("QUEUE_URL", "https://sqs.ap-northeast-2.amazonaws.com/611925743370/e109-redocs-raw-queue")
RAW_PREFIX       = os.environ.get("RAW_PREFIX", "raw/")
OUTPUT_PREFIX    = os.environ.get("OUTPUT_PREFIX", "review/")
# base_public_v5.json 경로를 프로젝트 루트 기준으로 설정
_DEFAULT_BASE_RULES = Path(__file__).parent / "base_public_v5.json"
BASE_RULES_PATH  = os.environ.get("BASE_RULES_PATH", str(_DEFAULT_BASE_RULES))
INPUT_DIR        = os.environ.get("INPUT_DIR", "input")  # 로컬 input 폴더
OUTPUT_DIR       = os.environ.get("OUTPUT_DIR", "output")  # 로컬 output 폴더
MAX_MSG          = int(os.environ.get("MAX_MSG", "10"))
WAIT_SECONDS     = int(os.environ.get("WAIT_SECONDS", "20"))   # 롱폴링
VISIBILITY_SECS  = int(os.environ.get("VISIBILITY_SECS", "900"))
MAX_SIZE_MB      = float(os.environ.get("MAX_SIZE_MB", "100")) # 너무 큰 파일 스킵 (옵션)
ALLOWED_EXTS     = set((os.environ.get("ALLOWED_EXTS", "docx,hwpx")).split(","))

# ──────────────────────────────────────────────────────────────────────────────
# AWS 클라이언트 (환경변수에서 자격증명 로드)
# ──────────────────────────────────────────────────────────────────────────────
def create_aws_client(service_name: str):
    """환경변수에서 AWS 자격증명을 읽어 클라이언트 생성"""
    client_kwargs = {"region_name": AWS_REGION}
    
    # 환경변수에서 자격증명이 있으면 사용
    if AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY:
        client_kwargs.update({
            "aws_access_key_id": AWS_ACCESS_KEY_ID,
            "aws_secret_access_key": AWS_SECRET_ACCESS_KEY,
        })
        # 임시 자격증명 (세션 토큰)이 있으면 추가
        if AWS_SESSION_TOKEN:
            client_kwargs["aws_session_token"] = AWS_SESSION_TOKEN
        log.info("AWS 자격증명: 환경변수에서 로드")
    else:
        # 환경변수가 없으면 boto3의 기본 자격증명 체인 사용 (IAM 역할, ~/.aws/credentials 등)
        log.info("AWS 자격증명: 기본 자격증명 체인 사용")
    
    return boto3.client(service_name, **client_kwargs)

sqs = create_aws_client("sqs")
s3  = create_aws_client("s3")

# ──────────────────────────────────────────────────────────────────────────────
# 로깅
# ──────────────────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("redocs-worker")

# ──────────────────────────────────────────────────────────────────────────────
# 유틸
# ──────────────────────────────────────────────────────────────────────────────
def parse_s3_key(key: str) -> Tuple[str, str, str, str]:
    """
    S3 키 파싱: raw/{type}/{companySlug}/{jobId}/{fileId}
    반환: (file_type, company, job_id, file_id)
    """
    key = unquote_plus(key).strip("/")
    parts = key.split("/")
    if len(parts) < 5 or parts[0] != "raw":
        raise ValueError(f"Unexpected key format: {key}")
    return parts[1], parts[2], parts[3], "/".join(parts[4:])

def out_key_for_rules_json(file_type: str, company: str, job_id: str) -> str:
    """
    review.json 파일 경로 생성: review/{type}/{companySlug}/{jobId}/review.json
    """
    return f"{OUTPUT_PREFIX}{file_type}/{company}/{job_id}/review.json"

def already_processed(bucket: str, file_type: str, company: str, job_id: str) -> bool:
    """
    review/{type}/{company}/{jobId}/review.json 존재 여부로 멱등성 체크
    """
    if not file_type or not company or not job_id:
        return False
    
    dst = out_key_for_rules_json(file_type, company, job_id)
    try:
        s3.head_object(Bucket=bucket, Key=dst)
        return True
    except ClientError as e:
        code = e.response.get("Error", {}).get("Code", "")
        if code in ("404", "NoSuchKey", "NotFound"):
            return False
        return False

# ──────────────────────────────────────────────────────────────────────────────
# 레코드 처리
# ──────────────────────────────────────────────────────────────────────────────
def list_all_files_in_s3(bucket: str, prefix: str) -> List[str]:
    """S3에서 특정 프리픽스에 해당하는 모든 파일 키를 리스트업"""
    file_keys = []
    paginator = s3.get_paginator('list_objects_v2')
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get('Contents', []):
            file_keys.append(obj['Key'])
    return file_keys

def download_file_to_local(s3, bucket: str, key: str, local_root: str = "input") -> Path:
    """
    S3 파일을 로컬에 다운로드
    경로: input/{type}/{companySlug}/{jobId}/{fileId}
    """
    file_type, company, job_id, file_id = parse_s3_key(key)
    local_path = Path(local_root) / file_type / company / job_id / file_id
    local_path.parent.mkdir(parents=True, exist_ok=True)
    
    obj = s3.get_object(Bucket=bucket, Key=key)
    data = obj["Body"].read()
    with open(local_path, "wb") as f:
        f.write(data)
    log.info(f"Downloaded: s3://{bucket}/{key} → {local_path}")
    return local_path

def group_by_type_company_job(records: List[dict]) -> Dict[str, Dict[str, Dict[str, List[dict]]]]:
    """
    Records를 type → company → job_id 구조로 그룹화
    """
    grouped = {}
    for rec in records:
        key_enc = rec.get("s3", {}).get("object", {}).get("key", "")
        if not key_enc:
            continue
        
        try:
            file_type, company, job_id, file_id = parse_s3_key(key_enc)
            grouped.setdefault(file_type, {}).setdefault(company, {}).setdefault(job_id, []).append(rec)
        except ValueError as e:
            log.warning(f"Skipping record due to key parsing error: {e}, key: {key_enc}")
    return grouped

def handle_type_company_job_batch(bucket: str, file_type: str, company: str, job_id: str, records: List[dict]) -> bool:
    """
    type + company + job_id 단위로 일괄 처리
    1. S3에서 해당 type/company/jobId의 모든 파일 다운로드 → input/{type}/{companySlug}/{jobId}/ 저장
    2. main.py의 mode_pipeline() 호출
    3. 생성된 review.json을 S3에 업로드 (jobId 포함 경로)
    """
    log.info(f"Processing batch: type={file_type}, company={company}, job_id={job_id}, records={len(records)}")
    
    # 1. S3에서 해당 type/company/jobId의 모든 파일 키 가져오기
    input_prefix = f"{RAW_PREFIX}{file_type}/{company}/{job_id}/"
    all_source_keys = list_all_files_in_s3(bucket, input_prefix)
    
    if not all_source_keys:
        log.warning(f"No files found for type '{file_type}', company '{company}', job_id '{job_id}'")
        return False
    
    # 2. 로컬 input 폴더에 다운로드 (type/company/jobId 기준)
    local_input_dir = Path(INPUT_DIR) / file_type / company / job_id
    local_input_dir.mkdir(parents=True, exist_ok=True)
    
    downloaded_count = 0
    for source_key in all_source_keys:
        try:
            _, _, _, file_id = parse_s3_key(source_key)
            local_file_path = local_input_dir / file_id
            
            # 이미 다운로드된 파일은 스킵 (멱등성)
            if local_file_path.exists():
                log.info(f"File already exists locally: {local_file_path}")
                continue
            
            download_file_to_local(s3, bucket, source_key, INPUT_DIR)
            downloaded_count += 1
        except ValueError as e:
            log.warning(f"Skipping invalid key: {source_key}, error: {e}")
            continue
    
    if downloaded_count == 0 and not any(local_input_dir.glob("*")):
        log.warning(f"No files to process for type '{file_type}', company '{company}'")
        return False
    
    log.info(f"Downloaded {downloaded_count} new files to {local_input_dir}")
    
    # 3. main.py의 mode_pipeline() 호출
    try:
        log.info(f"Calling mode_pipeline: input={local_input_dir}, output={OUTPUT_DIR}")
        mode_pipeline(
            input_dir=str(local_input_dir),
            output_dir=OUTPUT_DIR,
            base_rules_path=BASE_RULES_PATH,
            company_name=company,
            strict_mode=False,
            report_format=file_type,  # type을 report_format으로 전달
            job_id=job_id  # jobId 전달
        )
        
        # 4. 로컬 파일 확인 (jobId 포함)
        # mode_pipeline이 output/{type}/{company}/{jobId}/review.json 생성
        rules_json_local_path = Path(OUTPUT_DIR) / file_type / company / job_id / "review.json"
        
        if not rules_json_local_path.exists():
            log.error(f"review.json not found at {rules_json_local_path}")
            return False
        
        # 5. S3에 업로드 (jobId 포함 경로)
        s3_key = out_key_for_rules_json(file_type, company, job_id)
        with open(rules_json_local_path, 'rb') as f:
            s3.put_object(
                Bucket=bucket,
                Key=s3_key,
                Body=f.read(),
                ContentType="application/json; charset=utf-8",
                Metadata={
                    "type": file_type,
                    "company": company,
                    "job_id": job_id,
                    "processed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                },
            )
        
        log.info(f"Successfully uploaded review.json: s3://{bucket}/{s3_key}")
        return True
        
    except Exception as e:
        log.error(f"Failed to process batch for type '{file_type}', company '{company}', job_id '{job_id}': {e}")
        log.error(traceback.format_exc())
        return False

def s3_bucket_name_from_record(rec: dict) -> str:
    """S3 레코드에서 버킷 이름 추출 헬퍼"""
    return rec.get("s3", {}).get("bucket", {}).get("name", "")

# ──────────────────────────────────────────────────────────────────────────────
# 메인 루프
# ──────────────────────────────────────────────────────────────────────────────
def main():
    log.info("Redocs SQS worker starting…")
    log.info("QUEUE_URL=%s", QUEUE_URL)
    log.info("INPUT_DIR=%s", INPUT_DIR)
    log.info("OUTPUT_DIR=%s", OUTPUT_DIR)
    
    while True:
        try:
            resp = sqs.receive_message(
                QueueUrl=QUEUE_URL,
                MaxNumberOfMessages=MAX_MSG,
                WaitTimeSeconds=WAIT_SECONDS,
                VisibilityTimeout=VISIBILITY_SECS
            )
            msgs = resp.get("Messages", [])
            if not msgs:
                time.sleep(1)
                continue

            all_ok_for_batch = True
            receipt_handles = [m["ReceiptHandle"] for m in msgs]

            # 1. 모든 Records 수집
            all_records = []
            for m in msgs:
                try:
                    body = json.loads(m["Body"])
                    all_records.extend(body.get("Records", []))
                except json.JSONDecodeError:
                    log.error(f"Failed to parse SQS message body: {m.get('Body')}")
                    all_ok_for_batch = False
                    continue

            # 2. type + company + job_id별로 그룹화
            grouped_records = group_by_type_company_job(all_records)
            
            # 3. 각 그룹(type + company + job_id)별로 일괄 처리
            for file_type, companies in grouped_records.items():
                for company, jobs in companies.items():
                    for job_id, records_for_group in jobs.items():
                        # 멱등성 체크: 이미 처리된 경우 스킵
                        bucket = s3_bucket_name_from_record(records_for_group[0])
                        if already_processed(bucket, file_type, company, job_id):
                            log.info(f"SKIP (already processed): type={file_type}, company={company}, job_id={job_id}")
                            continue
                        
                        ok = handle_type_company_job_batch(
                            bucket=bucket,
                            file_type=file_type,
                            company=company,
                            job_id=job_id,
                            records=records_for_group
                        )
                        if not ok:
                            all_ok_for_batch = False

            # 모든 레코드 처리가 성공했으면 메시지 삭제
            if all_ok_for_batch:
                for rh in receipt_handles:
                    sqs.delete_message(QueueUrl=QUEUE_URL, ReceiptHandle=rh)
            else:
                log.warning("Some records failed. Messages will be visible again after VisibilityTimeout.")

        except Exception:
            log.error(f"[Receive Loop Error]\n{traceback.format_exc()}")
            time.sleep(2)

# ──────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    main()
