# AI/app/main.py
import os, sys, json, tempfile, subprocess, datetime, uuid
from pathlib import Path
from typing import Optional, List, Tuple
from dataclasses import dataclass
from base64 import b64decode

# 3rd-party
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from pydantic import BaseModel
from dotenv import load_dotenv
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

# python-docx
from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt

# ===== API prefix & FastAPI =====
API_PREFIX = "/fastapi"
app = FastAPI(
    title="redocs-fastapi-worker",
    version="0.5.3",
    docs_url=f"{API_PREFIX}/docs",
    redoc_url=f"{API_PREFIX}/redoc",
    openapi_url=f"{API_PREFIX}/openapi.json",
)

# ===== env loader =====
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=True)

# ===== settings =====
AWS_REGION = os.getenv("AWS_REGION", "ap-northeast-2")
S3_BUCKET  = os.getenv("S3_BUCKET", "e109-redocs")
FINAL_PREFIX    = os.getenv("S3_PREFIX_FINAL", "final")
RENDERED_PREFIX = os.getenv("S3_PREFIX_RENDERED", "rendered")

def detect_aidc_home() -> Path:
    env = os.getenv("AIDC_HOME")
    if env and Path(env).exists():
        return Path(env).resolve()
    here = Path(__file__).resolve().parents[1]  # .../AI
    for c in [
        here / "create-temp" / "ai-doc-checker",
        here / "ai-doc-checker",
        here.parent / "AI" / "create-temp" / "ai-doc-checker",
        here.parent / "AI" / "ai-doc-checker",
    ]:
        if c.exists():
            return c.resolve()
    raise RuntimeError("ai-doc-checker 위치를 찾지 못했습니다. AIDC_HOME을 지정하세요.")

AIDC_HOME  = detect_aidc_home()
RULE_DIR   = AIDC_HOME / "data" / "rules"
OUTPUT_DIR = AIDC_HOME / "output"
WS_RULE_DIR = Path("/workspace/ai-doc-checker/data/rules")
WS_INDEX    = Path("/workspace/index")

CFG = Config(retries={"max_attempts": 5, "mode": "standard"})
s3  = boto3.client("s3", region_name=AWS_REGION, config=CFG)
PY  = sys.executable

# ===== utils =====
def _looks_mojibake(s: str) -> bool:
    return ("Ã" in s) or ("Â" in s) or ("¼" in s) or ("±" in s) or ("´" in s) or ("µ" in s)

def coerce_utf8_from_latin1(s: Optional[str]) -> Optional[str]:
    if s is None:
        return None
    try:
        if _looks_mojibake(s):
            return s.encode("latin-1", errors="ignore").decode("utf-8", errors="ignore")
    except Exception:
        pass
    return s

def smart_decode_bytes(b: bytes) -> str:
    for enc in ("utf-8", "cp949", "euc-kr"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("latin-1", errors="ignore")

def run(cmd: list[str], cwd: Optional[Path] = None):
    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")
    r = subprocess.run(
        cmd, cwd=str(cwd) if cwd else None,
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
    )
    if r.returncode != 0:
        raise RuntimeError(
            f"CMD fail: {' '.join(cmd)}\n---STDOUT---\n{r.stdout}\n---STDERR---\n{r.stderr}"
        )
    return r.stdout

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

def set_korean_normal_style(doc: Document, font_name: str = "맑은 고딕", size_pt: int = 11):
    style = doc.styles["Normal"]
    style.font.name = font_name
    style.font.size = Pt(size_pt)
    r = style.element.rPr
    if r is None:
        r = style.element._add_rPr()  # type: ignore
    rFonts = r.rFonts
    if rFonts is None:
        rFonts = r._add_rPr().rFonts  # type: ignore
    rFonts.set(qn("w:eastAsia"), font_name)

def txt_to_docx_bytes(text: str) -> bytes:
    doc = Document()
    set_korean_normal_style(doc, "맑은 고딕", 11)
    for para in [p for p in text.split("\n\n") if p.strip()]:
        doc.add_paragraph(para)
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "out.docx"
        doc.save(str(out))
        return out.read_bytes()

def deep_merge(base: dict, override: dict) -> dict:
    out = dict(base or {})
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)  # type: ignore
        else:
            out[k] = v
    return out

def write_rules_for_org(org: str, rules: dict):
    rules_json = json.dumps(rules, ensure_ascii=False, indent=2)
    RULE_DIR.mkdir(parents=True, exist_ok=True)
    WS_RULE_DIR.mkdir(parents=True, exist_ok=True)
    (RULE_DIR / f"{org}.json").write_text(rules_json, encoding="utf-8")
    (WS_RULE_DIR / f"{org}.json").write_text(rules_json, encoding="utf-8")

def build_index():
    build_py = AIDC_HOME / "retriever" / "build_index.py"
    run([PY, str(build_py)], cwd=AIDC_HOME)

def run_auto_fix(input_path: Path, org: str, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    run_py = AIDC_HOME / "checker" / "run_auto_fix.py"
    run([
        PY, str(run_py),
        "--input", str(input_path),
        "--org", org,
        "--mode", "all",
        "--output-dir", str(out_dir),
        "--output-prefix", "문서"
    ], cwd=AIDC_HOME)

def collect_fixed_docx_bytes(out_dir: Path, fallback_input: Path) -> bytes:
    fixed_txt = next(out_dir.glob("문서_수정본_*.txt"), None)
    if fixed_txt and fixed_txt.exists():
        fixed_text = fixed_txt.read_text(encoding="utf-8")
        return txt_to_docx_bytes(fixed_text)
    if fallback_input.suffix.lower() == ".docx":
        return fallback_input.read_bytes()
    return txt_to_docx_bytes(fallback_input.read_text(encoding="utf-8"))

def _gen_job_id() -> str:
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")

def _gen_file_id() -> str:
    return uuid.uuid4().hex[:12]

# ===== models =====
class ProcessS3Response(BaseModel):
    jobId: str
    renderedDocxKey: str
    presignedUrl: Optional[str] = None

class ProcessItemResult(BaseModel):
    jobId: Optional[str]
    fileId: str
    renderedDocxKey: Optional[str] = None
    ok: bool = False
    error: Optional[str] = None

class ProcessCompanyResponse(BaseModel):
    total: int
    processed: int
    results: List[ProcessItemResult]

# ===== health =====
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

from uuid import uuid4

# ====== 프론트 화면용: 회사 전체 룰(+base)로 한 건 처리 ======
@app.post("/api/quick-process", response_model=ProcessS3Response)
async def quick_process(
    # S3 경로용 메타 정보
    doc_type: str = Form(...),            # 문서 유형(공문/보고 등) -> "public" | "report" 등으로 매핑
    companySlug: str = Form(...),         # 조직(회사 A / 팀 A) -> "company-a-team-a" 같은 slug

    # 화면에 보이는 정보들
    subject: Optional[str] = Form(None),  # 제목
    receiver: Optional[str] = Form(None), # 수신
    sender: Optional[str] = Form(None),   # 발신
    body: Optional[str] = Form(None),     # "초안 입력" 텍스트 박스

    # 파일 업로드(있으면 body 대신 사용)
    draft_file: Optional[UploadFile] = File(None),

    # job/file ID는 프론트가 안 줘도 되도록 optional
    jobId: Optional[str] = Form(None),
    fileId: Optional[str] = Form(None),

    # base 룰 (없으면 그냥 {} 로 처리)
    final_base_key: Optional[str] = Form("final/base_public_v5.json"),

    # presigned URL 필요 여부
    want_presigned: Optional[bool] = Form(False),
):
    """
    프론트 화면용 단건 처리 API.

    - 문서 유형(doc_type), 회사(companySlug), 화면에서 입력한 제목/수신/발신/초안을 받아서
      하나의 텍스트로 합친다.
    - S3의 final/{doc_type}/{companySlug}/**/*.json 모든 파일을 base 룰(final_base_key)과
      deep_merge 해서 rules를 만든다.
    - rules를 ai-doc-checker에 써주고 build_index + run_auto_fix 실행.
    - 결과 DOCX는 rendered/{doc_type}/{companySlug}/{jobId}/{fileId}.docx 로 업로드.
    - 회사 폴더에 JSON이 하나도 없어도, base만(or 완전 빈 룰)로라도 반드시 처리(200).
    """

    # 1) jobId / fileId 자동 생성 (없으면)
    if not jobId:
        jobId = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    if not fileId:
        # 같은 jobId 안에서 여러 번 돌릴 수 있으니까 uuid 일부만 써도 됨
        fileId = uuid4().hex[:8]

    # 2) 초안 유무 체크 (텍스트 or 파일 중 하나는 있어야 함)
    if not (body or draft_file):
        raise HTTPException(
            status_code=400,
            detail="초안이 없습니다. 화면의 초안 입력란 또는 파일 업로드 중 하나는 필요합니다."
        )

    # 3) base 룰 읽기 (없으면 {} 로 처리, 에러 나도 죽지 않게)
    merged_rules: dict = {}
    if final_base_key:
        try:
            base_txt = s3_read_text_optional(S3_BUCKET, final_base_key)
            if base_txt:
                merged_rules = json.loads(base_txt or "{}")
        except Exception as e:
            print(f"[quick-process] base rule load fail ({final_base_key}): {e}", file=sys.stderr)
            merged_rules = {}

    # 4) 회사 아래 모든 JSON을 base에 merge
    try:
        items = list_company_json_items(doc_type, companySlug)
        for it in items:
            try:
                over_txt = s3_read_text_optional(S3_BUCKET, it.json_key)
                if not over_txt:
                    continue
                over_rules = json.loads(over_txt or "{}")
                merged_rules = deep_merge(merged_rules, over_rules)
            except Exception as e:
                # 특정 json 하나 깨져 있어도 전체 처리는 계속
                print(f"[quick-process] rule merge fail ({it.json_key}): {e}", file=sys.stderr)
    except Exception as e:
        # list_objects 실패도 '룰 없이 진행'
        print(f"[quick-process] list_company_json_items fail: {e}", file=sys.stderr)

    org = "default"
    write_rules_for_org(org, merged_rules)

    # 5) 워크 디렉토리 준비
    for p in (RULE_DIR, OUTPUT_DIR, WS_RULE_DIR, WS_INDEX):
        p.mkdir(parents=True, exist_ok=True)

    # 6) 초안 파일 만들기
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        draft_path = td / "draft.txt"

        if draft_file is not None:
            # 파일 업로드가 있으면 이걸 그대로 사용 (docx면 그대로, 아니면 텍스트 디코딩)
            raw = await draft_file.read()
            if getattr(draft_file, "filename", "").lower().endswith(".docx"):
                draft_path = td / "draft.docx"
                draft_path.write_bytes(raw)
            else:
                text = smart_decode_bytes(raw)
                draft_path.write_text(text, encoding="utf-8")
        else:
            # 화면에서 입력한 제목/수신/발신/본문을 하나로 합침
            header_parts: list[str] = []
            if subject:
                header_parts.append(f"[제목] {subject}")
            if receiver:
                header_parts.append(f"[수신] {receiver}")
            if sender:
                header_parts.append(f"[발신] {sender}")

            body_clean = coerce_utf8_from_latin1(body) or ""
            header_text = "\n".join(header_parts)
            if header_text and body_clean:
                full_text = header_text + "\n\n" + body_clean
            else:
                full_text = header_text or body_clean

            draft_path.write_text(full_text, encoding="utf-8")

        # 7) 인덱스 빌드 + 자동 교정 수행
        build_index()
        out_dir = OUTPUT_DIR / f"{jobId}_{fileId}"
        run_auto_fix(draft_path, org, out_dir)

        # 8) 결과 DOCX 생성
        docx_bytes = collect_fixed_docx_bytes(out_dir, draft_path)

    # 9) S3 업로드
    rendered_key = f"{RENDERED_PREFIX}/{doc_type}/{companySlug}/{jobId}/{fileId}.docx"
    s3_put_bytes(
        S3_BUCKET, rendered_key, docx_bytes,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )

    # 10) presigned URL 옵션
    url = None
    if want_presigned:
        url = s3.generate_presigned_url(
            ClientMethod="get_object",
            Params={"Bucket": S3_BUCKET, "Key": rendered_key},
            ExpiresIn=3600,
        )

    return ProcessS3Response(jobId=jobId, renderedDocxKey=rendered_key, presignedUrl=url)


# ===== Strict process (기존) =====
@app.post("/api/process-s3", response_model=ProcessS3Response)
async def process_s3(
    doc_type: str = Form(...),
    companySlug: str = Form(...),
    jobId: str = Form(...),
    fileId: str = Form(...),
    final_base_key: Optional[str] = Form("final/base_public_v5.json"),
    draft_text: Optional[str] = Form(None),
    draft_text_b64: Optional[str] = Form(None),
    draft_file: Optional[UploadFile] = File(None),
    want_presigned: Optional[bool] = Form(False),
):
    if not (draft_text or draft_text_b64 or draft_file):
        raise HTTPException(400, "초안이 없습니다. draft_file 또는 draft_text_b64 또는 draft_text 중 하나 필요.")

    try:
        base_rules_str = s3_read_text(S3_BUCKET, final_base_key) if final_base_key else "{}"
        base_rules = json.loads(base_rules_str or "{}")
    except Exception as e:
        raise HTTPException(400, f"기본 규칙 읽기 실패: s3://{S3_BUCKET}/{final_base_key} / {e}")

    override_key = f"{FINAL_PREFIX}/{doc_type}/{companySlug}/{jobId}/{fileId}.json"
    over_txt = s3_read_text_optional(S3_BUCKET, override_key)
    if over_txt is None:
        override_key = f"{FINAL_PREFIX}/{doc_type}/{companySlug}/{jobId}/{fileId}/rules.json"
        over_txt = s3_read_text_optional(S3_BUCKET, override_key)

    rules = base_rules
    if over_txt:
        try:
            rules = deep_merge(base_rules, json.loads(over_txt))
        except Exception as e:
            raise HTTPException(400, f"override 규칙 파싱 실패: s3://{S3_BUCKET}/{override_key} / {e}")

    org = "default"
    write_rules_for_org(org, rules)

    for p in (RULE_DIR, OUTPUT_DIR, WS_RULE_DIR, WS_INDEX):
        p.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        draft_path = td / "draft.txt"

        if draft_file is not None:
            raw = await draft_file.read()
            if getattr(draft_file, "filename", "").lower().endswith(".docx"):
                draft_path = td / "draft.docx"
                draft_path.write_bytes(raw)
            else:
                text = smart_decode_bytes(raw)
                draft_path.write_text(text, encoding="utf-8")
        elif draft_text_b64:
            try:
                raw = b64decode(draft_text_b64)
            except Exception:
                raise HTTPException(400, "draft_text_b64 디코딩 실패(base64 형식 확인).")
            text = smart_decode_bytes(raw)
            draft_path.write_text(text, encoding="utf-8")
        else:
            clean = coerce_utf8_from_latin1(draft_text) or ""
            draft_path.write_text(clean, encoding="utf-8")

        build_index()
        out_dir = OUTPUT_DIR / f"{jobId}_{fileId}"
        run_auto_fix(draft_path, org, out_dir)
        docx_bytes = collect_fixed_docx_bytes(out_dir, draft_path)

    rendered_key = f"{RENDERED_PREFIX}/{doc_type}/{companySlug}/{jobId}/{fileId}.docx"
    s3_put_bytes(
        S3_BUCKET, rendered_key, docx_bytes,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    url = None
    if want_presigned:
        url = s3.generate_presigned_url(
            ClientMethod="get_object",
            Params={"Bucket": S3_BUCKET, "Key": rendered_key},
            ExpiresIn=3600,
        )
    return ProcessS3Response(jobId=jobId, renderedDocxKey=rendered_key, presignedUrl=url)

# ===== Company-wide batch =====
@dataclass
class FinalItem:
    job_id: Optional[str]
    file_id: str
    json_key: str

def parse_job_file_from_key(key: str, doc_type: str, company_slug: str) -> Tuple[Optional[str], str]:
    parts = key.split("/")
    if len(parts) < 4:
        return None, Path(parts[-1]).stem

    if len(parts) >= 6 and parts[-1] == "rules.json":  # C
        job_id = parts[-3]
        file_id = parts[-2]
        return job_id, file_id

    if len(parts) >= 5:
        if parts[-3] == company_slug:  # B
            return None, Path(parts[-1]).stem
        return parts[-2], Path(parts[-1]).stem  # A

    return None, Path(parts[-1]).stem

def list_company_json_items(doc_type: str, company_slug: str) -> List[FinalItem]:
    prefix = f"{FINAL_PREFIX}/{doc_type}/{company_slug}/"
    items: List[FinalItem] = []
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=S3_BUCKET, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if not key.endswith(".json"):
                continue
            job_id, file_id = parse_job_file_from_key(key, doc_type, company_slug)
            items.append(FinalItem(job_id=job_id, file_id=file_id, json_key=key))
    return items

@app.post("/api/process-company", response_model=ProcessCompanyResponse)
async def process_company(
    doc_type: str = Form(...),
    companySlug: str = Form(...),
    render_job_id: str = Form(...),
    final_base_key: Optional[str] = Form("final/base_public_v5.json"),
    draft_text: Optional[str] = Form(None),
    draft_text_b64: Optional[str] = Form(None),
    draft_file: Optional[UploadFile] = File(None),
    want_presigned: Optional[bool] = Form(False),
):
    if not (draft_text or draft_text_b64 or draft_file):
        raise HTTPException(400, "초안이 없습니다. draft_file 또는 draft_text_b64 또는 draft_text 중 하나 필요.")

    try:
        base_rules = json.loads(s3_read_text(S3_BUCKET, final_base_key) or "{}")
    except Exception as e:
        raise HTTPException(400, f"기본 규칙 읽기 실패: s3://{S3_BUCKET}/{final_base_key} / {e}")

    items = list_company_json_items(doc_type, companySlug)
    if not items:
        return ProcessCompanyResponse(total=0, processed=0, results=[])

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        draft_path = td / "draft.txt"

        if draft_file is not None:
            raw = await draft_file.read()
            if getattr(draft_file, "filename", "").lower().endswith(".docx"):
                draft_path = td / "draft.docx"
                draft_path.write_bytes(raw)
            else:
                draft_path.write_text(smart_decode_bytes(raw), encoding="utf-8")
        elif draft_text_b64:
            try:
                raw = b64decode(draft_text_b64)
            except Exception:
                raise HTTPException(400, "draft_text_b64 디코딩 실패(base64 형식 확인).")
            draft_path.write_text(smart_decode_bytes(raw), encoding="utf-8")
        else:
            draft_path.write_text(coerce_utf8_from_latin1(draft_text) or "", encoding="utf-8")

        for p in (RULE_DIR, OUTPUT_DIR, WS_RULE_DIR, WS_INDEX):
            p.mkdir(parents=True, exist_ok=True)
        build_index()

        results: List[ProcessItemResult] = []
        for it in items:
            job_id = it.job_id or render_job_id
            file_id = it.file_id
            try:
                over_txt = s3_read_text_optional(S3_BUCKET, it.json_key) or "{}"
                rules = deep_merge(base_rules, json.loads(over_txt))
                write_rules_for_org("default", rules)

                out_dir = OUTPUT_DIR / f"{job_id}_{file_id}"
                run_auto_fix(draft_path, "default", out_dir)

                docx_bytes = collect_fixed_docx_bytes(out_dir, draft_path)
                rendered_key = f"{RENDERED_PREFIX}/{doc_type}/{companySlug}/{job_id}/{file_id}.docx"
                s3_put_bytes(
                    S3_BUCKET, rendered_key, docx_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )

                if want_presigned:
                    _ = s3.generate_presigned_url(
                        ClientMethod="get_object",
                        Params={"Bucket": S3_BUCKET, "Key": rendered_key},
                        ExpiresIn=3600,
                    )

                results.append(ProcessItemResult(
                    jobId=job_id, fileId=file_id,
                    renderedDocxKey=rendered_key, ok=True
                ))
            except Exception as e:
                results.append(ProcessItemResult(
                    jobId=job_id, fileId=file_id, ok=False, error=str(e)
                ))

    ok_count = sum(1 for r in results if r.ok)
    return ProcessCompanyResponse(total=len(results), processed=ok_count, results=results)
