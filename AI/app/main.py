 # AI/app/main.py
import os, sys, json, tempfile, datetime, re
from pathlib import Path
from typing import Optional, List, Tuple
from dataclasses import dataclass
from base64 import b64decode
from collections import defaultdict
from uuid import uuid4
from .news import router as news_router

# ===== 3rd-party =====
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from pydantic import BaseModel
from dotenv import load_dotenv
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
import requests  # 콜백용

# ===== Local modules =====
from .core.config import (
    API_PREFIX, AIDC_HOME, RULE_DIR, OUTPUT_DIR, WS_RULE_DIR, WS_INDEX,
    S3_BUCKET, RENDERED_PREFIX, FINAL_BASE_KEY_DEFAULT, LOCAL_MODE, s3, AWS_REGION,
    JOBS_READY_BASE
)
from .core.text_utils import (
    coerce_utf8_from_latin1, _read_as_text_from_upload,
    normalize_input_text, txt_to_docx_bytes
)
from .core.worker import run_auto_fix
from .core.rules_service import (
    deep_merge, sections_to_tree, coerce_to_indexable_rules,
    dump_compiled_markdown, write_rules_for_org, compile_sections_markdown,
    build_index
)
from .core.s3_service import (
    s3_read_text_optional, s3_put_bytes,
    list_company_json_items
)

# ===== 규칙 로드 헬퍼 =====
def load_base_rules(final_base_key: str) -> dict:
    """
    base_public_v5.json을 로드하는 공통 함수.
    LOCAL_MODE일 때는 로컬 파일 우선, 실패 시 S3 fallback.
    """
    base_txt: str | None = None
    
    # 1️⃣ 명시적인 로컬 경로가 있으면 그걸 최우선
    local_rule_path_env = os.getenv("LOCAL_RULE_PATH")
    if local_rule_path_env:
        p = Path(local_rule_path_env)
        if p.exists():
            print(f"[quick-process] base rule loaded from LOCAL_RULE_PATH: {p}", file=sys.stderr)
            base_txt = p.read_text(encoding="utf-8")
    
    # 2️⃣ LOCAL_MODE=true 이고, 위에서 아직 못 읽었으면 rule/<파일명> 시도
    if base_txt is None and LOCAL_MODE:
        fname = final_base_key.split("/")[-1]      # "base_public_v5.json"
        p = Path("rule") / fname                   # rule/base_public_v5.json
        if p.exists():
            print(f"[quick-process] base rule loaded from LOCAL_MODE: {p}", file=sys.stderr)
            base_txt = p.read_text(encoding="utf-8")
    
    # 3️⃣ 그래도 못 읽었으면 → 기존 S3 경로 사용
    if base_txt is None:
        print(f"[quick-process] base rule loading from S3: s3://{S3_BUCKET}/{final_base_key}", file=sys.stderr)
        base_txt = s3_read_text_optional(S3_BUCKET, final_base_key)
    
    if not base_txt:
        raise RuntimeError(f"base rules not found: {final_base_key}")
    
    try:
        return json.loads(base_txt)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"invalid base rules json ({final_base_key}): {e}") from e

# python-docx
from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt
from .official_doc_mapper import (
    router as official_doc_router,
    OfficialDocContext,
    render_official_docx,
)

# 초안 형식화(draft_formatter) 모듈
from .draft_formatter import router as draft_router

# ===== FastAPI & prefix =====
app = FastAPI(
    title="redocs-fastapi-worker",
    version="0.6.0",
    docs_url=f"{API_PREFIX}/docs",
    redoc_url=f"{API_PREFIX}/redoc",
    openapi_url=f"{API_PREFIX}/openapi.json",
)
app.include_router(news_router)
app.include_router(official_doc_router, prefix=API_PREFIX)
app.include_router(draft_router, prefix=API_PREFIX) 

# ===== models =====
class ProcessS3Response(BaseModel):
    jobId: str
    renderedDocxKey: str
    resultJsonKey: Optional[str] = None
    presignedUrl: Optional[str] = None
    previewParagraphs: Optional[List[str]] = None

# ===== health =====
@app.get("/health")
def health_plain():
    return {"ok": True, "time": datetime.datetime.now().isoformat()}

@app.get(f"{API_PREFIX}/health")
def health_root():
    return {"ok": True, "time": datetime.datetime.now().isoformat()}

@app.get("/api/health")
def health():
    return {
        "ok": True,
        "AIDC_HOME": str(AIDC_HOME),
        "bucket": S3_BUCKET,
        "region": AWS_REGION,
        "time": datetime.datetime.now().isoformat(),
    }

# ===== jobId helper =====
def _normalize_job_id(v: Optional[str]) -> str:
    if v is None:
        raise HTTPException(status_code=400, detail="jobId 가 필요합니다.")
    v = str(v).strip()  # 숫자도 문자열로 안전 변환
    # 영문/숫자/대시/언더스코어만 허용, 길이 1~128 (경로 주입 방지)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", v):
        raise HTTPException(status_code=400, detail="jobId 형식이 올바르지 않습니다.")
    return v

# ===== main endpoint =====
@app.post(f"{API_PREFIX}/quick-process", response_model=ProcessS3Response)
async def quick_process(
    request: Request,
    # --- 필수 form ---
    jobId: str = Form(..., description="프론트가 생성한 jobId (문자/숫자 허용)"),
    doc_type: str = Form(...),
    companySlug: str = Form(...),

    # --- 선택 form ---
    subject: Optional[str] = Form(None),
    receiver: Optional[str] = Form(None),
    sender: Optional[str] = Form(None),
    body: Optional[str] = Form(None),
    draft_file: Optional[UploadFile] = File(None),
    final_base_key: Optional[str] = Form(FINAL_BASE_KEY_DEFAULT),
    want_presigned: Optional[bool] = Form(False),
):
    
    if not (body or draft_file):
        raise HTTPException(status_code=400, detail="초안이 없습니다.")

    # jobId 확정
    jobId = _normalize_job_id(jobId)

    # fileId 고정
    fileId = "rendered"

    # === 1) Base 규칙 로드
    merged_rules: dict | list = {}
    if final_base_key:
        try:
            merged_rules = load_base_rules(final_base_key)
        except Exception as e:
            print(f"[quick-process] base rule load fail ({final_base_key}): {e}", file=sys.stderr)
            merged_rules = {}

    # === 2) 회사별 override 병합
    try:
        items = list_company_json_items(doc_type, companySlug)
        for it in items:
            try:
                over_txt = s3_read_text_optional(S3_BUCKET, it.json_key)
                if not over_txt:
                    continue
                over_rules = json.loads(over_txt or "{}")
                if isinstance(merged_rules, list):
                    merged_rules = sections_to_tree(merged_rules)
                if isinstance(over_rules, list):
                    over_rules = sections_to_tree(over_rules)
                merged_rules = deep_merge(
                    merged_rules if isinstance(merged_rules, dict) else {},
                    over_rules if isinstance(over_rules, dict) else {}
                )
            except Exception as e:
                print(f"[quick-process] rule merge fail ({it.json_key}): {e}", file=sys.stderr)
    except Exception as e:
        print(f"[quick-process] list_company_json_items fail: {e}", file=sys.stderr)

    # === 3) 인덱싱 가능 형태로 강제 변환 → 파일(JSON+MD)로 기록
    org = "default"
    if isinstance(merged_rules, list):
        rules_tree = sections_to_tree(merged_rules)
        indexed_rules = coerce_to_indexable_rules(rules_tree or {})
        # 원본 구조 보존: indexed_rules에 원본 트리 구조도 포함
        if isinstance(indexed_rules, dict) and isinstance(rules_tree, dict):
            indexed_rules["_original_structure"] = rules_tree  # 원본 구조 보존
        # 섹션 텍스트도 참고용 MD로 저장(선택)    
        compile_sections_markdown(merged_rules, RULE_DIR)
        compile_sections_markdown(merged_rules, WS_RULE_DIR)
    else:
        indexed_rules = coerce_to_indexable_rules(merged_rules or {})
        # 원본 구조 보존
        if isinstance(indexed_rules, dict) and isinstance(merged_rules, dict):
            indexed_rules["_original_structure"] = merged_rules  # 원본 구조 보존

    write_rules_for_org(org, indexed_rules)
    dump_compiled_markdown(indexed_rules, org)

    # 워크 디렉토리 보장
    for p in (RULE_DIR, OUTPUT_DIR, WS_RULE_DIR, WS_INDEX):
        p.mkdir(parents=True, exist_ok=True)

    # === 4) 입력 텍스트 만들기
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        draft_path = td / "draft.txt"
        
        if body:
            # 0) body는 이미 문자열이므로 인코딩만 정리
            text = coerce_utf8_from_latin1(body) or ""
            
            # 1) 공통 전처리 파이프라인
            text = normalize_input_text(text)
            
            # 2) 저장
            draft_path.write_text(text, encoding="utf-8")
            print(f"[DEBUG] 텍스트 초안 저장됨: {draft_path.absolute()}")
            print(f"[DEBUG] 저장된 텍스트 길이: {len(text)}자 (처음 100자: {text[:100]}...)")
        elif draft_file is not None:
            raw = await draft_file.read()
            base_text = _read_as_text_from_upload(raw, getattr(draft_file, "filename", ""))
            
            # 여기까지는 파일 특유 처리 (docx → text, pre_normalize_text 등)
            
            # 1) 공통 전처리 파이프라인 적용
            text = normalize_input_text(base_text)
            
            # 2) 저장
            draft_path.write_text(text, encoding="utf-8")
            print(f"[DEBUG] 업로드 파일에서 텍스트 추출 + 정규화 완료: {draft_path.absolute()}")
            print(f"[DEBUG] 저장된 텍스트 길이: {len(text)}자 (처음 100자: {text[:100]}...)")
        else:
            raise HTTPException(status_code=400, detail="초안이 없습니다.")

        # === 5) 인덱스 빌드 & 자동 교정 실행
        # 인덱스 빌드는 환경변수로 제어 (기본값: false, 개발/디버그 환경에서만 true)
        # 운영 환경에서는 배포 시 또는 규칙 변경 시에만 인덱스 빌드 수행
        if os.getenv("BUILD_INDEX_ON_REQUEST", "false").lower() == "true":
            print("[DEBUG] BUILD_INDEX_ON_REQUEST=true, 인덱스 빌드 실행")
            build_index()
        else:
            print("[DEBUG] BUILD_INDEX_ON_REQUEST=false, 인덱스 빌드 생략 (이미 빌드된 인덱스 사용)")
        
        out_dir = OUTPUT_DIR / f"{jobId}_{fileId}"
        # 병합된 규칙 파일 경로 전달
        merged_rules_path = WS_RULE_DIR / "default.json"
        run_auto_fix(draft_path, org, out_dir, merged_rules_path)

        # === 6) 결과 수집
        fixed_txt_path = next(out_dir.glob("문서_수정본_*.txt"), None)
        fix_log_path  = next(out_dir.glob("문서_검사결과_*.json"), None)

        fixed_text = (
            fixed_txt_path.read_text(encoding="utf-8")
            if fixed_txt_path and fixed_txt_path.exists()
            else draft_path.read_text(encoding="utf-8")
        )

        logs = (
            json.loads(fix_log_path.read_text(encoding="utf-8"))
            if fix_log_path and fix_log_path.exists()
            else []
        )

        # === 7) 결과 JSON (미리보기 포함)
        paragraphs = [p for p in fixed_text.split("\n\n") if p.strip()]
        result_json = {
            "jobId": jobId,
            "fileId": fileId,
            "input": draft_path.name,
            "paragraphs": paragraphs,
            "logs": logs,
        }
        json_bytes = json.dumps(result_json, ensure_ascii=False, indent=2).encode("utf-8")


        # 1순위: checker/run_auto_fix.py가 만든 DOCX 사용
        fixed_docx_path = next(out_dir.glob("문서_포맷적용*.docx"), None)
        if fixed_docx_path and fixed_docx_path.exists():
            print(f"[DEBUG] using fixed DOCX from checker: {fixed_docx_path}")
            docx_bytes = fixed_docx_path.read_bytes()
        else:
            # 혹시라도 DOCX가 없으면 예전 방식으로 fallback
            print("[DEBUG] fixed DOCX not found, falling back to txt_to_docx_bytes")
            docx_bytes = txt_to_docx_bytes(fixed_text)


    # ===== 저장(S3 or LOCAL) & 응답 =====
    rendered_key = f"{RENDERED_PREFIX}/{doc_type}/{companySlug}/{jobId}/{fileId}.docx"
    result_json_key = f"{RENDERED_PREFIX}/{doc_type}/{companySlug}/{jobId}/{fileId}.json"
    url: Optional[str] = None

    if LOCAL_MODE:
        local_out_dir = Path("output-local") / doc_type / companySlug / jobId
        local_out_dir.mkdir(parents=True, exist_ok=True)
        (local_out_dir / f"{fileId}.docx").write_bytes(docx_bytes)
        (local_out_dir / f"{fileId}.json").write_bytes(json_bytes)
        print(f"[LOCAL_MODE] saved: {local_out_dir / (str(fileId) + '.docx')}")
        print(f"[LOCAL_MODE] saved: {local_out_dir / (str(fileId) + '.json')}")
    else:
        s3_put_bytes(
            S3_BUCKET, rendered_key, docx_bytes,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        # 결과 JSON 저장 필요 시 활성화
        # s3_put_bytes(S3_BUCKET, result_json_key, json_bytes, "application/json")

        if want_presigned:
            url = s3.generate_presigned_url(
                ClientMethod="get_object",
                Params={"Bucket": S3_BUCKET, "Key": rendered_key},
                ExpiresIn=3600,
            )

    # === 콜백: /api/jobs/{jobId}/ready ===
    try:
        callback_url = f"{JOBS_READY_BASE}/{jobId}/ready"
        payload = {"company": companySlug, "docType": doc_type}


        r = requests.post(callback_url, json=payload, timeout=(5, 15))
        print(f"[CALLBACK] {callback_url} -> {r.status_code} {r.text[:160]}")
    except Exception as e:
        # 콜백 실패해도 본 응답은 성공시키기
        print(f"[CALLBACK] ERROR: {e}")

    preview = paragraphs[:5] if (paragraphs := result_json.get("paragraphs")) else None

    return ProcessS3Response(
        jobId=jobId,
        renderedDocxKey=rendered_key,
        resultJsonKey=result_json_key,
        presignedUrl=url,
        previewParagraphs=preview
    )
