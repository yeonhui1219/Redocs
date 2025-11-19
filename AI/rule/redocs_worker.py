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
import hashlib
import requests
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional, Tuple, Dict, List

import boto3
from botocore.exceptions import ClientError
from urllib.parse import unquote_plus

# pipeline 모듈에서 mode_pipeline 함수 import
from .pipeline.pipeline_runner import mode_pipeline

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
VISIBILITY_SECS  = int(os.environ.get("VISIBILITY_SECS", "300"))
MAX_SIZE_MB      = float(os.environ.get("MAX_SIZE_MB", "100")) # 너무 큰 파일 스킵 (옵션)
ALLOWED_EXTS     = set((os.environ.get("ALLOWED_EXTS", "docx,hwpx")).split(","))
JOBS_READY_BASE  = os.environ.get("JOBS_READY_BASE", "https://redocs.co.kr/api/jobs")

# ──────────────────────────────────────────────────────────────────────────────
# 로깅 (AWS 클라이언트 생성 전에 설정 필요)
# ──────────────────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("redocs-worker")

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
        log.warning("환경변수 AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY가 설정되지 않았습니다.")
        log.warning("~/.aws/credentials 파일 또는 IAM 역할을 확인하세요.")
    
    try:
        return boto3.client(service_name, **client_kwargs)
    except Exception as e:
        log.error(f"AWS {service_name} 클라이언트 생성 실패: {e}")
        log.error("자격증명을 확인하세요:")
        log.error("  1. 환경변수 설정: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY")
        log.error("  2. 또는 ~/.aws/credentials 파일 설정")
        log.error("  3. 또는 AWS_PROFILE 환경변수로 프로필 지정")
        raise

sqs = create_aws_client("sqs")
s3  = create_aws_client("s3")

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

def download_file_to_local(s3, bucket: str, key_dec: str, local_root: str = "input") -> Path:
    """
    S3 파일을 로컬에 다운로드
    경로: input/{type}/{companySlug}/{jobId}/{fileId}
    
    Args:
        key_dec: 디코딩된 S3 키 (unquote_plus로 디코딩된 UTF-8 키)
    """
    file_type, company, job_id, file_id = parse_s3_key(key_dec)
    local_path = Path(local_root) / file_type / company / job_id / file_id
    local_path.parent.mkdir(parents=True, exist_ok=True)
    
    # 디코딩된 키로 다운로드 (한글 폴더명이 정상적으로 표시됨)
    obj = s3.get_object(Bucket=bucket, Key=key_dec)
    data = obj["Body"].read()
    with open(local_path, "wb") as f:
        f.write(data)
    log.info(f"Downloaded: s3://{bucket}/{key_dec} → {local_path}")
    return local_path

def group_by_type_company_job(records: List[dict]) -> Dict[str, Dict[str, Dict[str, List[dict]]]]:
    """
    Records를 type → company → job_id 구조로 그룹화
    원본 인코딩 키와 디코딩된 키를 모두 보관
    """
    grouped = {}
    for rec in records:
        key_enc = rec.get("s3", {}).get("object", {}).get("key", "")
        if not key_enc:
            continue
        
        try:
            # URL 인코딩된 키를 디코딩
            key_dec = unquote_plus(key_enc)
            file_type, company, job_id, file_id = parse_s3_key(key_dec)
            
            # 레코드에 디코딩된 키 정보 추가 (나중에 사용)
            rec["_key_decoded"] = key_dec
            rec["_key_encoded"] = key_enc
            
            grouped.setdefault(file_type, {}).setdefault(company, {}).setdefault(job_id, []).append(rec)
        except ValueError as e:
            log.warning(f"Skipping record due to key parsing error: {e}, key: {key_enc}")
    return grouped

def handle_type_company_job_batch(bucket: str, file_type: str, company: str, job_id: str, records: List[dict], receipt_handles: List[str]) -> bool:
    """
    type + company + job_id 단위로 일괄 처리
    1. S3에서 해당 type/company/jobId의 모든 파일 다운로드 → input/{type}/{companySlug}/{jobId}/ 저장
    2. main.py의 mode_pipeline() 호출
    3. 생성된 review.json을 S3에 업로드 (jobId 포함 경로)
    4. 업로드 성공 시 SQS 메시지 삭제
    
    Args:
        bucket: S3 버킷 이름
        file_type: 파일 타입 (report/news 등)
        company: 회사명
        job_id: 작업 ID
        records: 그룹에 속한 S3 레코드들
        receipt_handles: 삭제할 SQS 메시지의 ReceiptHandle 리스트
    """
    log.info(f"Processing batch: type={file_type}, company={company}, job_id={job_id}, records={len(records)}")
    
    # review.json S3 키
    s3_key = out_key_for_rules_json(file_type, company, job_id)
    
    # 1) 멱등 체크: 이미 review.json이 존재하면 메시지 삭제하고 종료
    if already_processed(bucket, file_type, company, job_id):
        log.info(f"Already processed: review.json exists in S3. Deleting messages.")
        delete_batch(QUEUE_URL, receipt_handles)
        return True
    
    # 2. S3에서 해당 type/company/jobId의 모든 파일 키 가져오기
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
            # source_key는 이미 디코딩된 키 (list_all_files_in_s3에서 반환)
            # 하지만 안전을 위해 다시 디코딩 확인
            key_dec = unquote_plus(source_key) if "%" in source_key else source_key
            _, _, _, file_id = parse_s3_key(key_dec)
            local_file_path = local_input_dir / file_id
            
            # 이미 다운로드된 파일은 스킵 (멱등성)
            if local_file_path.exists():
                log.info(f"File already exists locally: {local_file_path}")
                continue
            
            download_file_to_local(s3, bucket, key_dec, INPUT_DIR)
            downloaded_count += 1
        except ValueError as e:
            log.warning(f"Skipping invalid key: {source_key}, error: {e}")
            continue
    
    # downloaded_count == 0일 때 이미 처리된 작업인지 확인
    if downloaded_count == 0:
        # 로컬 파일이 없으면 실패
        if not any(local_input_dir.glob("*")):
            log.warning(f"No files to process for type '{file_type}', company '{company}'")
            return False
        
        # 로컬 파일은 있지만 S3에 review.json이 없는 경우 → 재시도
        log.info(f"Local files exist but no review.json. Retrying pipeline...")
    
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
        # 원본 인코딩 키 추출 (첫 번째 레코드에서)
        orig_key_enc = records[0].get("_key_encoded", "")
        if not orig_key_enc:
            # 레코드에 없으면 S3에서 직접 가져오기
            orig_key_enc = records[0].get("s3", {}).get("object", {}).get("key", "")
        
        # 모든 원본 파일 키의 해시 생성 (검증용)
        all_source_keys_sorted = sorted(all_source_keys)
        source_keys_hash = hashlib.sha256(
            ",".join(all_source_keys_sorted).encode('utf-8')
        ).hexdigest()
        
        with open(rules_json_local_path, 'rb') as f:
            result_data = f.read()
            
            # 메타데이터는 ASCII만 사용 (한글 포함 시 실패)
            metadata = {
                "orig-key-enc": orig_key_enc,  # 원본 인코딩 키 (ASCII)
                "source-keys-hash": source_keys_hash,  # 모든 파일 키의 해시
                "source-count": str(len(all_source_keys_sorted)),  # 파일 개수
                "type": file_type,  # ASCII (report/news)
                "job-id": job_id,  # ASCII (UUID)
                "processed-at": datetime.now(timezone.utc).isoformat(timespec="seconds"),  # ASCII
            }
            
            # 3) review.json 업로드
            s3.put_object(
                Bucket=bucket,
                Key=s3_key,  # 디코딩된 키 사용 (한글 폴더명 정상 표시)
                Body=result_data,
                ContentType="application/json; charset=utf-8",
                Metadata=metadata,
            )
            
            # 한글 정보는 태그로 저장 (UTF-8 지원)
            try:
                s3.put_object_tagging(
                    Bucket=bucket,
                    Key=s3_key,
                    Tagging={
                        "TagSet": [
                            {"Key": "company-kr", "Value": company},  # 한글 회사명
                            {"Key": "template-kr", "Value": file_type},  # 템플릿 타입
                        ]
                    }
                )
            except Exception as tag_error:
                # 태그 설정 실패는 경고만 (치명적이지 않음)
                log.warning(f"Failed to set object tags: {tag_error}")
        
        log.info(f"Successfully uploaded review.json: s3://{bucket}/{s3_key}")

        # 5) 콜백 호출 (API 서버에 "이 job은 준비 완료" 알리기)
        try:
            callback_url = f"{JOBS_READY_BASE}/{job_id}/ready"
            payload = {
                "company": company,     # 백엔드에서 기대하는 키에 맞춰 수정
                "docType": file_type,   # 필요하면 report_format 등으로 변경
            }
            r = requests.post(callback_url, json=payload, timeout=(5, 15))
            log.info(f"[CALLBACK] {callback_url} -> {r.status_code} {r.text[:160]}")
        except Exception as e:
            # 콜백 실패해도 워커 자체 성공은 유지 (SQS 삭제는 그대로 진행)
            log.warning(f"[CALLBACK] ERROR: {e}")

        
        # 6) 업로드 + 콜백까지 시도 후 메시지 삭제
        delete_batch(QUEUE_URL, receipt_handles)
        return True
        
    except Exception as e:
        # 에러 발생 시, 이미 S3에 review.json이 있으면 성공으로 간주
        if already_processed(bucket, file_type, company, job_id):
            log.warning(f"Pipeline error but review.json exists in S3. Marking as success: {e}")
            delete_batch(QUEUE_URL, receipt_handles)
            return True
        
        log.error(f"Failed to process batch for type '{file_type}', company '{company}', job_id '{job_id}': {e}")
        log.error(traceback.format_exc())
        return False

def s3_bucket_name_from_record(rec: dict) -> str:
    """S3 레코드에서 버킷 이름 추출 헬퍼"""
    return rec.get("s3", {}).get("bucket", {}).get("name", "")

def find_receipt_handles_for_group(records_for_group: List[dict], msgs: List[dict]) -> List[str]:
    """
    그룹에 포함된 원본 SQS 메시지들의 ReceiptHandle을 찾아 반환
    
    Args:
        records_for_group: 그룹에 속한 S3 레코드들
        msgs: SQS 메시지 리스트
    
    Returns:
        ReceiptHandle 리스트
    """
    # 그룹의 모든 (bucket, key) 쌍 수집
    keys = set()
    for rec in records_for_group:
        bucket = rec.get("s3", {}).get("bucket", {}).get("name", "")
        key_enc = rec.get("s3", {}).get("object", {}).get("key", "")
        if bucket and key_enc:
            keys.add((bucket, key_enc))
    
    receipt_handles = []
    for m in msgs:
        try:
            body = json.loads(m["Body"])
            for rec in body.get("Records", []):
                if rec.get("eventSource") != "aws:s3":
                    continue
                b = rec.get("s3", {}).get("bucket", {}).get("name", "")
                k = rec.get("s3", {}).get("object", {}).get("key", "")
                if (b, k) in keys:
                    receipt_handles.append(m["ReceiptHandle"])
        except (json.JSONDecodeError, KeyError) as e:
            log.warning(f"Failed to parse message for receipt handle: {e}")
            continue
    
    # 중복 제거
    return list(set(receipt_handles))

def delete_batch(queue_url: str, receipt_handles: List[str]):
    """
    SQS 메시지를 배치로 삭제 (최대 10개)
    
    Args:
        queue_url: SQS 큐 URL
        receipt_handles: 삭제할 ReceiptHandle 리스트
    """
    if not receipt_handles:
        return
    
    # 최대 10개씩 배치 처리
    for i in range(0, len(receipt_handles), 10):
        batch = receipt_handles[i:i+10]
        entries = [{"Id": str(j), "ReceiptHandle": rh} for j, rh in enumerate(batch)]
        
        try:
            sqs.delete_message_batch(QueueUrl=queue_url, Entries=entries)
            log.info(f"Deleted {len(batch)} messages from queue")
        except Exception as e:
            log.error(f"Failed to delete message batch: {e}")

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
                        bucket = s3_bucket_name_from_record(records_for_group[0])
                        
                        # 멱등성 체크: 이미 처리된 경우 메시지 삭제하고 스킵
                        if already_processed(bucket, file_type, company, job_id):
                            log.info(f"SKIP (already processed): type={file_type}, company={company}, job_id={job_id}")
                            # 이미 처리된 작업의 메시지 삭제
                            related_receipt_handles = find_receipt_handles_for_group(records_for_group, msgs)
                            delete_batch(QUEUE_URL, related_receipt_handles)
                            continue
                        
                        # 이 그룹과 관련된 메시지의 receipt handle 찾기
                        related_receipt_handles = find_receipt_handles_for_group(records_for_group, msgs)
                        
                        # (선택) VisibilityTimeout 연장 (파이프라인이 길 경우)
                        # 처리 예상 시간에 따라 연장 (예: 15~30분)
                        extended_timeout = 1800  # 30분
                        for rh in related_receipt_handles:
                            try:
                                sqs.change_message_visibility(
                                    QueueUrl=QUEUE_URL,
                                    ReceiptHandle=rh,
                                    VisibilityTimeout=extended_timeout
                                )
                            except Exception as e:
                                log.warning(f"Failed to extend visibility timeout: {e}")
                        
                        ok = handle_type_company_job_batch(
                            bucket=bucket,
                            file_type=file_type,
                            company=company,
                            job_id=job_id,
                            records=records_for_group,
                            receipt_handles=related_receipt_handles
                        )
                        if not ok:
                            all_ok_for_batch = False
                            # 실패한 경우 메시지는 삭제하지 않음 (재시도)

        except Exception:
            log.error(f"[Receive Loop Error]\n{traceback.format_exc()}")
            time.sleep(2)

# ──────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    main()
