# AI/app/main.py
import os, sys, json, tempfile, subprocess, datetime, re
from pathlib import Path
from typing import Optional, List, Tuple
from dataclasses import dataclass
from base64 import b64decode

# ===== 3rd-party =====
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

# ===== FastAPI & prefix =====
API_PREFIX = "/fastapi"
app = FastAPI(
    title="redocs-fastapi-worker",
    version="0.6.0",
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
# ✅ 베이스 규칙 S3 경로를 환경변수로 지정 (없으면 기존 v5)
FINAL_BASE_KEY_DEFAULT = os.getenv("FINAL_BASE_RULE_KEY", "final/base_public_v5.json")


LOCAL_MODE = os.getenv("LOCAL_MODE", "false").lower() == "true"

# ===== ai-doc-checker 경로 탐색 =====
def detect_aidc_home() -> Path:
    env = os.getenv("AIDC_HOME")
    if env and Path(env).exists():
        return Path(env).resolve()
    here = Path(__file__).resolve().parents[1]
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

# ✅ workspace를 AIDC_HOME 기반으로 변경 (쓰기 가능 경로)
WS_ROOT    = Path(os.getenv("WS_ROOT", str(AIDC_HOME)))
WS_RULE_DIR = WS_ROOT / "data" / "rules"
WS_INDEX    = WS_ROOT / "index"

# ===== AWS client =====
CFG = Config(retries={"max_attempts": 5, "mode": "standard"})
s3  = boto3.client("s3", region_name=AWS_REGION, config=CFG)
PY  = sys.executable

# ===== utils =====
def _looks_mojibake(s: str) -> bool:
    return any(x in s for x in ["Ã", "Â", "¼", "±", "´", "µ"])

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

def _read_as_text_from_upload(raw: bytes, filename: str) -> str:
    """업로드 파일(raw, filename)에서 텍스트 뽑아서 반환(.docx/.txt/기타 추정)"""
    name = (filename or "").lower()
    if name.endswith(".docx"):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "upload.docx"
            p.write_bytes(raw)
            doc = Document(str(p))
            return "\n\n".join([para.text for para in doc.paragraphs])
    # .txt 또는 기타 바이너리 → 텍스트 추정
    return smart_decode_bytes(raw)

def run(cmd: list[str], cwd: Optional[Path] = None):
    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")

    # 경로 전달
    env["AIDC_HOME"] = str(AIDC_HOME)
    env["WS_ROOT"] = str(WS_ROOT)
    env["RULE_DIR"] = str(WS_RULE_DIR)

    # GMS 키 전달(있으면)
    for key in ["GMS_URL", "GMS_KEY", "GMS_KEY_FILE"]:
        if os.getenv(key):
            env[key] = os.getenv(key)
            print(f"[DEBUG] passing {key} ->", (env[key][:6] + "...") if key == "GMS_KEY" else env[key])

    print(f"[RUN] {' '.join(cmd)}")
    subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env, check=True)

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
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out

def write_rules_for_org(org: str, rules: dict):
    rules_json = json.dumps(rules, ensure_ascii=False, indent=2)
    RULE_DIR.mkdir(parents=True, exist_ok=True)
    WS_RULE_DIR.mkdir(parents=True, exist_ok=True)

    # 기존 org.json 저장
    (RULE_DIR / f"{org}.json").write_text(rules_json, encoding="utf-8")
    (WS_RULE_DIR / f"{org}.json").write_text(rules_json, encoding="utf-8")

    # 🔑 RAG 인덱서 호환: rules.json / default.json에도 동일하게 써줌
    for fname in ("rules.json", "default.json"):
        (RULE_DIR / fname).write_text(rules_json, encoding="utf-8")
        (WS_RULE_DIR / fname).write_text(rules_json, encoding="utf-8")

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
        "--output-prefix", "문서",
    ], cwd=AIDC_HOME)

def collect_fixed_docx_bytes(out_dir: Path, fallback_input: Path) -> bytes:
    fixed_txt = next(out_dir.glob("문서_수정본_*.txt"), None)
    if fixed_txt and fixed_txt.exists():
        fixed_text = fixed_txt.read_text(encoding="utf-8")
        return txt_to_docx_bytes(fixed_text)
    if fallback_input.suffix.lower() == ".docx":
        return fallback_input.read_bytes()
    return txt_to_docx_bytes(fallback_input.read_text(encoding="utf-8"))

# ===== S3 json listing =====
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

# ===== main endpoint =====
from uuid import uuid4

@app.post(f"{API_PREFIX}/quick-process", response_model=ProcessS3Response)
async def quick_process(
    doc_type: Optional[str] = Form(None),
    companySlug: Optional[str] = Form(None),
    subject: Optional[str] = Form(None),
    receiver: Optional[str] = Form(None),
    sender: Optional[str] = Form(None),
    body: Optional[str] = Form(None),
    draft_file: Optional[UploadFile] = File(None),
    final_base_key: Optional[str] = Form(FINAL_BASE_KEY_DEFAULT),
    want_presigned: Optional[bool] = Form(False),
):
    if not doc_type:
        raise HTTPException(status_code=400, detail="doc_type 이 비어 있습니다.")
    if not companySlug:
        raise HTTPException(status_code=400, detail="companySlug 가 비어 있습니다.")
    if not (body or draft_file):
        raise HTTPException(status_code=400, detail="초안이 없습니다.")

    jobId = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    fileId = uuid4().hex[:8]

    merged_rules: dict = {}
    if final_base_key:
        try:
            base_txt = s3_read_text_optional(S3_BUCKET, final_base_key)
            if base_txt:
                merged_rules = json.loads(base_txt or "{}")
        except Exception as e:
            print(f"[quick-process] base rule load fail ({final_base_key}): {e}", file=sys.stderr)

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
                print(f"[quick-process] rule merge fail ({it.json_key}): {e}", file=sys.stderr)
    except Exception as e:
        print(f"[quick-process] list_company_json_items fail: {e}", file=sys.stderr)

    org = "default"
    write_rules_for_org(org, merged_rules)

    for p in (RULE_DIR, OUTPUT_DIR, WS_RULE_DIR, WS_INDEX):
        p.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        draft_path = td / "draft.txt"

        # 1) body 텍스트가 있으면 .txt로 저장(문단 최소 분리: \n -> \n\n)
        if body:
            text = coerce_utf8_from_latin1(body) or ""
            text = text.replace("\r\n", "\n")
            text = re.sub(r"(?<!\n)\n(?!\n)", "\n\n", text)
            draft_path.write_text(text, encoding="utf-8")
            print(f"[DEBUG] 텍스트 초안 저장됨: {draft_path}")

        # 2) 파일 업로드(.docx/.txt 등)에서 텍스트 추출 후 .txt 저장
        elif draft_file is not None:
            raw = await draft_file.read()
            text = _read_as_text_from_upload(raw, getattr(draft_file, "filename", ""))
            # 업로드 텍스트도 최소 문단 분리
            text = text.replace("\r\n", "\n")
            text = re.sub(r"(?<!\n)\n(?!\n)", "\n\n", text)
            draft_path.write_text(text, encoding="utf-8")
            print(f"[DEBUG] 업로드 파일에서 텍스트 추출 완료: {draft_path}")

        # 3) ai-doc-checker 실행
        build_index()
        out_dir = OUTPUT_DIR / f"{jobId}_{fileId}"
        run_auto_fix(draft_path, org, out_dir)

        # 4) 결과 수집 (문체교정본, 로그 등)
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

        # 5) 결과 JSON 구성
        paragraphs = [p for p in fixed_text.split("\n\n") if p.strip()]
        result_json = {
            "jobId": jobId,
            "fileId": fileId,
            "input": draft_path.name,
            "paragraphs": paragraphs,
            "logs": logs,
        }
        json_bytes = json.dumps(result_json, ensure_ascii=False, indent=2).encode("utf-8")

        # 6) DOCX 변환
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
        # s3_put_bytes(
        #     S3_BUCKET, result_json_key, json_bytes,
        #     "application/json"
        # )
        if want_presigned:
            url = s3.generate_presigned_url(
                ClientMethod="get_object",
                Params={"Bucket": S3_BUCKET, "Key": rendered_key},
                ExpiresIn=3600,
            )

    # 미리보기로 앞부분 몇 개만 넣어줌(옵션)
    preview = paragraphs[:5] if paragraphs else None

    return ProcessS3Response(
        jobId=jobId,
        renderedDocxKey=rendered_key,
        resultJsonKey=result_json_key,
        presignedUrl=url,
        previewParagraphs=preview
    )
