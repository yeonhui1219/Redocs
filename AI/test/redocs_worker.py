#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Redocs S3→SQS 워커
- S3 업로드 알림(SQS) 수신
- 해당 S3 객체 다운로드 → input/{company}/{format}/ 로컬 저장
- main.py의 mode_pipeline() 호출하여 규칙 추출 및 병합
- 결과 merged_rules.json을 S3에 업로드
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
OUTPUT_PREFIX    = os.environ.get("OUTPUT_PREFIX", "output/")
BASE_RULES_PATH  = os.environ.get("BASE_RULES_PATH", "base_public_v5.json")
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
def extract_company_and_format(key: str) -> Tuple[Optional[str], Optional[str]]:
    """
    S3 키에서 회사명과 보고서 양식명 추출
    raw/{company_name}/{report_format}/file.docx → (company_name, report_format)
    company_name/report_format/file.docx → (company_name, report_format) (raw/ 프리픽스 없는 경우)
    """
    key_parts = key.split("/")
    # raw/company_name/report_format/file.docx 형식
    if len(key_parts) >= 4 and key_parts[0] == "raw":
        company_name = key_parts[1]
        report_format = key_parts[2]
        return company_name, report_format
    # company_name/report_format/file.docx 형식 (raw/ 프리픽스 없는 경우)
    elif len(key_parts) >= 3:
        company_name = key_parts[0]
        report_format = key_parts[1]
        return company_name, report_format
    return None, None

def out_key_for_merged_rules(company_name: str, report_format: str) -> str:
    """
    병합된 규칙 JSON 파일 경로 생성: output/{company_name}/{report_format}/merged_rules.json
    """
    return f"{OUTPUT_PREFIX}{company_name}/{report_format}/merged_rules.json"

def already_processed(bucket: str, company_name: str, report_format: str) -> bool:
    """결과 키 존재 여부로 멱등 처리"""
    if not company_name or not report_format:
        return False
    
    dst = out_key_for_merged_rules(company_name, report_format)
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

def download_file_to_local(bucket: str, key: str, local_path: Path) -> bool:
    """S3 파일을 로컬 경로에 다운로드"""
    try:
        local_path.parent.mkdir(parents=True, exist_ok=True)
        obj = s3.get_object(Bucket=bucket, Key=key)
        local_path.write_bytes(obj["Body"].read())
        log.info(f"Downloaded: s3://{bucket}/{key} → {local_path}")
        return True
    except Exception as e:
        log.error(f"Failed to download s3://{bucket}/{key}: {e}")
        return False

def group_by_company_and_format(records: List[dict]) -> Dict[str, Dict[str, List[dict]]]:
    """Records를 회사별 + 보고서 양식별로 이중 그룹화"""
    grouped = {}
    for rec in records:
        key_enc = rec.get("s3", {}).get("object", {}).get("key", "")
        if not key_enc:
            continue
        
        key = unquote_plus(key_enc)
        company_name, report_format = extract_company_and_format(key)
        
        if company_name and report_format:
            if company_name not in grouped:
                grouped[company_name] = {}
            if report_format not in grouped[company_name]:
                grouped[company_name][report_format] = []
            grouped[company_name][report_format].append(rec)
        else:
            log.warning(f"Skipping record due to missing company or format in key: {key}")
    return grouped

def handle_company_format_batch(bucket: str, company_name: str, report_format: str, records: List[dict]) -> bool:
    """
    한 회사+양식의 여러 파일을 일괄 처리
    1. S3에서 모든 파일 다운로드 → input/{company}/{format}/ 저장
    2. main.py의 mode_pipeline() 호출
    3. 생성된 merged_rules.json을 S3에 업로드
    """
    log.info(f"Processing batch for company '{company_name}', format '{report_format}' with {len(records)} new records.")
    
    # 1. S3에서 해당 회사+양식의 모든 원본 파일 키를 가져옴
    input_prefix = f"{RAW_PREFIX}{company_name}/{report_format}/"
    all_source_keys = list_all_files_in_s3(bucket, input_prefix)
    
    if not all_source_keys:
        log.warning(f"No files found for company '{company_name}', format '{report_format}'")
        return False
    
    # 2. 로컬 input 폴더에 모든 파일 다운로드
    local_input_dir = Path(INPUT_DIR) / company_name / report_format
    local_input_dir.mkdir(parents=True, exist_ok=True)
    
    downloaded_count = 0
    for source_key in all_source_keys:
        filename = Path(source_key).name
        local_file_path = local_input_dir / filename
        
        # 이미 다운로드된 파일은 스킵 (멱등성)
        if local_file_path.exists():
            log.info(f"File already exists locally: {local_file_path}")
            continue
        
        if download_file_to_local(bucket, source_key, local_file_path):
            downloaded_count += 1
    
    if downloaded_count == 0 and not any(local_input_dir.glob("*")):
        log.warning(f"No files to process for company '{company_name}', format '{report_format}'")
        return False
    
    log.info(f"Downloaded {downloaded_count} new files to {local_input_dir}")
    
    # 3. main.py의 mode_pipeline() 호출
    try:
        log.info(f"Calling mode_pipeline: input={local_input_dir}, output={OUTPUT_DIR}")
        mode_pipeline(
            input_dir=str(local_input_dir),
            output_dir=OUTPUT_DIR,  # mode_pipeline이 내부에서 company 폴더 생성
            base_rules_path=BASE_RULES_PATH,
            company_name=company_name,
            strict_mode=False
        )
        
        # 4. 생성된 merged_rules.json 확인 및 S3 업로드
        # mode_pipeline이 output/{company_name}/merged_rules.json 생성
        merged_rules_local_path = Path(OUTPUT_DIR) / company_name / "merged_rules.json"
        
        if not merged_rules_local_path.exists():
            log.error(f"merged_rules.json not found at {merged_rules_local_path}")
            return False
        
        # S3에 업로드
        s3_key = out_key_for_merged_rules(company_name, report_format)
        with open(merged_rules_local_path, 'rb') as f:
            s3.put_object(
                Bucket=bucket,
                Key=s3_key,
                Body=f.read(),
                ContentType="application/json; charset=utf-8",
                Metadata={
                    "company": company_name,
                    "report_format": report_format,
                    "processed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                },
            )
        
        log.info(f"Successfully uploaded merged rules: s3://{bucket}/{s3_key}")
        return True
        
    except Exception as e:
        log.error(f"Failed to process batch for company '{company_name}', format '{report_format}': {e}")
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

            # 2. 회사별 + 보고서 양식별로 그룹화
            grouped_records = group_by_company_and_format(all_records)
            
            # 3. 각 그룹(회사+양식)별로 일괄 처리
            for company_name, formats in grouped_records.items():
                for report_format, records_for_group in formats.items():
                    # 멱등성 체크: 이미 처리된 경우 스킵
                    bucket = s3_bucket_name_from_record(records_for_group[0])
                    if already_processed(bucket, company_name, report_format):
                        log.info(f"SKIP (already processed): company={company_name}, format={report_format}")
                        continue
                    
                    ok = handle_company_format_batch(
                        bucket=bucket,
                        company_name=company_name,
                        report_format=report_format,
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
