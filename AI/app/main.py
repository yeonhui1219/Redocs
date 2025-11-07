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

# ===== Quick process (draft만으로 OK) =====
@app.post("/api/quick-process", response_model=ProcessS3Response)
async def quick_process(
    doc_type: Optional[str] = Form("generic"),
    companySlug: Optional[str] = Form("default"),
    jobId: Optional[str] = Form(None),
    fileId: Optional[str] = Form(None),
    final_base_key: Optional[str] = Form("final/base_public_v5.json"),

    draft_text: Optional[str] = Form(None),
    draft_text_b64: Optional[str] = Form(None),
    draft_file: Optional[UploadFile] = File(None),

    want_presigned: Optional[bool] = Form(False),
):
    if not (draft_text or draft_text_b64 or draft_file):
        raise HTTPException(400, "초안이 없습니다. draft_file 또는 draft_text_b64 또는 draft_text 중 하나 필요.")

    jobId  = jobId  or _gen_job_id()
    fileId = fileId or _gen_file_id()

    # base 규칙: 실패해도 빈 규칙으로 진행
    base_rules = {}
    if final_base_key:
        try:
            base_rules = json.loads(s3_read_text(S3_BUCKET, final_base_key) or "{}")
        except Exception:
            base_rules = {}

    # override 규칙(있으면 병합, 없으면 무시)
    rules = dict(base_rules)
    for candidate in [
        f"{FINAL_PREFIX}/{doc_type}/{companySlug}/{jobId}/{fileId}.json",
        f"{FINAL_PREFIX}/{doc_type}/{companySlug}/{jobId}/{fileId}/rules.json",
    ]:
        over_txt = s3_read_text_optional(S3_BUCKET, candidate)
        if over_txt:
            try:
                rules = deep_merge(rules, json.loads(over_txt))
                break
            except Exception:
                pass

    write_rules_for_org("default", rules)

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
                draft_path.write_text(smart_decode_bytes(raw), encoding="utf-8")
        elif draft_text_b64:
            raw = b64decode(draft_text_b64)
            draft_path.write_text(smart_decode_bytes(raw), encoding="utf-8")
        else:
            draft_path.write_text(coerce_utf8_from_latin1(draft_text) or "", encoding="utf-8")

        build_index()
        out_dir = OUTPUT_DIR / f"{jobId}_{fileId}"
        run_auto_fix(draft_path, "default", out_dir)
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
