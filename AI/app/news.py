# AI/app/news.py
import os
import json
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple
import re 
from fastapi import APIRouter, HTTPException, Form
from pydantic import BaseModel
from docx import Document as DocxDocument
from openai import OpenAI
from dotenv import load_dotenv

import boto3
from botocore.config import Config
import requests
from docx.shared import Cm
# ===== env loader (main.py와 동일) =====
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=True)

# ===== 경로 설정 (official_doc_mapper.py와 동일 패턴) =====
HERE = Path(__file__).resolve().parent      # .../AI/app
BASE_DIR = Path(__file__).resolve().parents[1]   # .../AI

API_PREFIX = "/fastapi"

# 템플릿 위치: AI/app/templates/news.docx
TEMPLATE_PATH = HERE / "templates" / "news.docx"

NEWS_MODEL = os.getenv("NEWS_MODEL", "gpt-4o-mini")

# === S3 / 환경설정 ===
AWS_REGION = os.getenv("AWS_REGION", "ap-northeast-2")
S3_BUCKET = os.getenv("S3_BUCKET", "e109-redocs")
RENDERED_PREFIX = os.getenv("S3_PREFIX_RENDERED", "rendered")

LOCAL_MODE = os.getenv("LOCAL_MODE", "false").lower() == "true"
JOBS_READY_BASE = os.getenv("JOBS_READY_BASE", "https://redocs.co.kr/api/jobs")

CFG = Config(retries={"max_attempts": 5, "mode": "standard"})
s3 = boto3.client("s3", region_name=AWS_REGION, config=CFG)


def s3_put_bytes(bucket: str, key: str, data: bytes, content_type: str):
    """단순 S3 업로드 래퍼"""
    s3.put_object(Bucket=bucket, Key=key, Body=data, ContentType=content_type)


# main.py 에서 import 하는 router
router = APIRouter(
    prefix=API_PREFIX,   # 최종 경로: /fastapi/...
    tags=["news"],
)

# ===== GMS(OpenAI 호환) 클라이언트 =====
def get_gms_client() -> OpenAI:
    """
    GMS(OpenAI 호환) 클라이언트를 필요할 때만 생성.
    GMS_URL 에 /v1/chat/completions 이까지 들어가 있어도 /v1 로 정리.
    """
    gms_url_raw = os.getenv("GMS_URL") or ""
    gms_key = os.getenv("GMS_KEY")

    if not gms_key or not gms_url_raw:
        print(
            f"[ERROR] GMS 설정 누락: GMS_URL={gms_url_raw}, "
            f"GMS_KEY 존재여부={bool(gms_key)}"
        )
        raise HTTPException(
            status_code=500,
            detail="GMS 설정(GMS_URL, GMS_KEY)이 없습니다. 서버 환경변수를 확인하세요.",
        )

    base = gms_url_raw.rstrip("/")
    if base.endswith("/v1/chat/completions"):
        base = base[: -len("/chat/completions")]
    elif base.endswith("/chat/completions"):
        base = base[: -len("/chat/completions")]

    print(f"[GMS] using base_url = {base}")

    return OpenAI(
        base_url=base,
        api_key=gms_key,
    )

def replace_body_root(doc: DocxDocument, body_text: str) -> None:
    """
    {{BODY_ROOT}} 문단을 기준으로 structured_body 를
    - 각 기호(□, ○, -, •)마다 하나의 문단
    - 그 기호 아래에 나오는 줄글은 전부 같은 문단에 이어붙이기
    형태로 삽입한다.
    """
    # 1) BODY_ROOT 포함 문단 찾기
    target_para = None
    for para in doc.paragraphs:
        if "{{BODY_ROOT}}" in para.text:
            target_para = para
            break
    if target_para is None:
        return

    # 기준 스타일 / 단락 포맷 / run 폰트 정보
    base_style = target_para.style
    base_fmt = target_para.paragraph_format
    base_left = base_fmt.left_indent or 0
    base_first = base_fmt.first_line_indent or 0
    base_space_before = base_fmt.space_before
    # 각 문단 사이에 약간 공백(줄 간격) – 필요하면 Cm 값 조정
    base_space_after = base_fmt.space_after or Cm(0.25)
    base_line_spacing = base_fmt.line_spacing
    base_run = target_para.runs[0] if target_para.runs else None

    # 2) 줄 단위로 쪼개고(빈 줄 제거) → bullet 단위로 묶기
    raw_lines = [ln for ln in body_text.splitlines() if ln.strip()]

    paragraphs: list[tuple[str, str]] = []  # (텍스트, 레벨)
    current_text = ""
    current_level = "none"

    def flush():
        nonlocal current_text, current_level
        if current_text:
            paragraphs.append((current_text.strip(), current_level))
            current_text = ""
            current_level = "none"

    for line in raw_lines:
        s = line.lstrip()

        # 1단계: □
        if s.startswith("□ "):
            flush()
            current_level = "square"
            current_text = s

        # 2단계: ○
        elif s.startswith("○ "):
            flush()
            current_level = "circle"
            current_text = s

        # 3단계: -
        elif s.startswith("- "):
            flush()
            current_level = "dash"
            current_text = s

        # 4단계: •
        elif s.startswith("• "):
            flush()
            current_level = "dot"
            current_text = s

        # bullet 아닌 줄 → 직전 bullet의 줄글에 이어붙이기
        else:
            if current_text:
                current_text += " " + s.strip()
            else:
                # 혹시 시작이 bullet 없이 나오면 그냥 일반 문단으로
                current_level = "none"
                current_text = s.strip()

    flush()  # 마지막 문단 추가

    if not paragraphs:
        target_para.text = ""
        return

    # 3) 실제 문단 생성
    for text, level in paragraphs:
        p = target_para.insert_paragraph_before()
        p.style = base_style

        pf = p.paragraph_format
        pf.left_indent = base_left
        pf.first_line_indent = base_first
        pf.space_before = base_space_before
        pf.space_after = base_space_after
        pf.line_spacing = base_line_spacing

        # 레벨별 들여쓰기 (필요하면 Cm 값 살짝씩 조절)
        if level == "square":
            pass  # 기본
        elif level == "circle":
            pf.left_indent = base_left + Cm(0.7)
        elif level == "dash":
            pf.left_indent = base_left + Cm(1.4)
        elif level == "dot":
            pf.left_indent = base_left + Cm(2.1)

        run = p.add_run(text)
        if base_run is not None:
            f = run.font
            f.name = base_run.font.name
            f.size = base_run.font.size
            f.bold = base_run.font.bold
            f.italic = base_run.font.italic
            f.color.rgb = base_run.font.color.rgb

    # 4) 원래 {{BODY_ROOT}} 문단 제거
    p_el = target_para._element
    p_el.getparent().remove(p_el)
# ===== 요청 바디 =====
class NewsRequest(BaseModel):
    doc_type: str = "news"                 # doc_type은 news로 고정
    department: Optional[str] = None       # 담당부서
    chief_name: str                        # 책임자 이름
    chief_rank: str                        # 책임자 직위
    chief_number: str                      # 책임자 연락처

    staff_main_name: str                   # 담당자1 이름
    staff_main_rank: str                   # 담당자1 직위
    staff_main_number: str                 # 담당자1 연락처

    staff_sub_name: Optional[str] = None   # 담당자2 이름
    staff_sub_rank: Optional[str] = None   # 담당자2 직위
    staff_sub_number: Optional[str] = None # 담당자2 연락처

    title: str                             # 제목(헤드라인 후보)
    body: str                              # 본문 (AI 입력)
    release_date: str                      # 배포날짜
    press_time: str                        # 보도시점 문구 (예: 2025. 11. 14.(금) 배포 즉시)

def normalize_structured_body(text: str) -> str:
    """
    LLM이 만든 structured_body 에서
    - 기호(□, ○, -, •)가 나올 때마다 줄을 강제로 끊고
    - 각 줄의 앞 공백/기호 패턴을 정규화한다.
    """
    if not text:
        return ""

    # CR 제거
    cleaned = text.replace("\r", "")

    # 1) 기호 앞에 강제 줄바꿈 넣기
    #    (문장 중간에 ' ○ '가 있어도 무조건 새 줄로 보낸다)
    for pat in ["□", "○", "•"]:
        cleaned = re.sub(rf"\s*({re.escape(pat)}\s)", r"\n\1", cleaned)

    # '-' 는 하이픈이랑 섞일 수 있어서 " - " 패턴만 대상으로
    cleaned = re.sub(r"\s+(-\s)", r"\n-\1"[1:], cleaned)  # "\n- " 꼴로

    # 맨 앞/뒤 공백 정리
    cleaned = cleaned.strip()

    lines: list[str] = []
    for line in cleaned.splitlines():
        raw = line.lstrip()
        if not raw:
            continue

        # 기호별로 앞 공백을 강제 패턴으로 맞추기
        if raw.startswith("□ "):
            content = raw[2:].lstrip()
            lines.append(f"□ {content}")
        elif raw.startswith("○ "):
            content = raw[2:].lstrip()
            # 2단계: 앞에 공백 두 칸 + ○
            lines.append(f"  ○ {content}")
        elif raw.startswith("- "):
            content = raw[2:].lstrip()
            # 3단계: 앞에 공백 네 칸 + -
            lines.append(f"    - {content}")
        elif raw.startswith("• "):
            content = raw[2:].lstrip()
            # 4단계: 앞에 공백 여섯 칸 + •
            lines.append(f"      • {content}")
        else:
            # 기호 없이 나온 줄은 직전 줄 뒤에 이어 붙일 수 있게 그냥 넣어 둔다
            lines.append(raw)

    return "\n".join(lines)



# ===== 1) 요약/부제목/헤드라인/본문 구조 생성 =====
def make_news_meta_and_body(body: str, title: str) -> Tuple[str, str, str, str]:
    """
    - summary: 현재는 사용 안 해서 "" 리턴
    - subheadline: 부제목 (AI)
    - headline: 사용자가 입력한 title 그대로 사용
    - structured_body: level 정보를 써서 우리가 직접 기호(□, ○, -, •) 붙여 만든 줄글
    """
    client = get_gms_client()

    try:
        resp = client.chat.completions.create(
            model=NEWS_MODEL,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "너는 한국어 공공기관 보도자료 편집 전문가다.\n"
                        "입력으로 (1) 초안 제목, (2) 자유 형식 본문을 받는다.\n\n"
                        "[역할]\n"
                        "- 초안 내용을 기반으로 공공기관 보도자료 형식에 맞게 요약/정리한다.\n"
                        "- '라벨: 값' 형식 대신 항상 자연스러운 서술형 문장으로만 쓴다.\n\n"
                        "[계량/수치 보존 규칙 – 매우 중요]\n"
                        "1. 초안에 등장하는 모든 숫자, 계량 단위, 시간 표현, 횟수 표현을 절대 생략하지 않는다.\n"
                        "   - 예: \"30분\", \"1컵\", \"5큰술\", \"1작은술\", \"3~5분\", \"1개\", \"2번\", \"첫 번째\", \"3회\" 등.\n"
                        "2. 관련된 단계(조리 과정, 실험 과정, 조사 과정 등)를 설명할 때,\n"
                        "   해당 단계에 나온 **모든** 계량/시간 정보를 sections[].text 안에 그대로 포함한다.\n"
                        "   - 예: \"돼지고기를 양념과 함께 30분 이상 재우고, 썰어둔 김치와 돼지고기, 김칫국물 5큰술, 참기름 1작은술을 넣어 약불에서 3~5분간 볶는다.\" 와 같이 작성.\n"
                        "3. 숫자와 단위는 가능한 한 **원문과 동일한 형태**(1컵, 30분, 5큰술 등)로 유지한다.\n"
                        "4. 요약을 하더라도, 계량/시간 정보는 요약 대상이 아니다. 절대 줄이거나 합치지 말고 모두 남긴다.\n\n"
                        "[출력 JSON 형식]\n"
                        "{\n"
                        "  \"subheadline\": \"부제목 1줄\",\n"
                        "  \"sections\": [\n"
                        "    {\"level\": 1, \"text\": \"대분류 내용 1 (도입부 요약 1~2문장)\"},\n"
                        "    {\"level\": 2, \"text\": \"해당 대분류를 보충 설명하는 문단 (1~2문장, 계량/시간 정보 포함)\"},\n"
                        "    {\"level\": 2, \"text\": \"또 다른 보충 설명 문단\"},\n"
                        "    {\"level\": 1, \"text\": \"다음 대분류 내용\"},\n"
                        "    {\"level\": 2, \"text\": \"…\"},\n"
                        "    {\"level\": 3, \"text\": \"꼭 필요할 때만 쓰는 세부 항목\"}\n"
                        "  ]\n"
                        "}\n\n"
                        "[sections 작성 세부 규칙]\n"
                        "1. sections[].level 은 1~4 사이의 정수만 사용한다.\n"
                        "   - level 1  → 나중에 '□ ' 기호가 붙는 최상위 항목\n"
                        "   - level 2  → 나중에 '○ ' 기호가 붙는 하위 항목\n"
                        "   - level 3  → 나중에 '- '  기호가 붙는 더 하위 항목\n"
                        "   - level 4  → 나중에 '• ' 기호가 붙는 가장 하위 항목\n"
                        "2. sections[].text 는 항상 한 문단(1~2문장)으로 쓴다.\n"
                        "   - 줄바꿈(\\n), 글머리 기호(□, ○, -, •), 번호, 콜론(:) 등을 사용하지 않는다.\n"
                        "   - 예: \"이번 정화 사업은 상류에서 떠내려와 새만금호에 쌓인 부유 쓰레기를 수거하는 사업이다.\" 와 같이 완전한 문장으로 작성.\n"
                        "3. '기간: ~', '평가 대상: ~' 같은 개조식 표현은 쓰지 말고, 항상 자연스러운 서술형 문장으로만 작성한다.\n"
                        "4. 한국어로만 출력한다.\n"
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"[초안 제목]\n{title}\n\n"
                        f"[보도자료 본문]\n{body}"
                    ),
                },
            ],
        )
    except Exception as e:
        print("[ERROR] GMS(OpenAI) 호출 실패:", e)
        raise HTTPException(
            status_code=500,
            detail="보도자료 요약/본문 생성 중 오류가 발생했습니다.",
        )

    content = resp.choices[0].message.content
    try:
        data = json.loads(content)
    except Exception as e:
        print("[ERROR] GMS 응답 JSON 파싱 실패:", e, "content=", content[:200])
        raise HTTPException(
            status_code=500,
            detail="요약/부제목 파싱 중 오류가 발생했습니다.",
        )

    # 1) 제목/부제목/summary
    headline = title
    subheadline = (data.get("subheadline") or "").replace("\n", " ").strip()
    summary = ""  # 지금은 사용 안 함

    if len(subheadline) > 40:
        subheadline = subheadline[:40].rstrip() + "…"

    # 2) sections → 우리가 직접 기호 붙여서 structured_body 만들기
    sections = data.get("sections") or []
    lines: list[str] = []

    for sec in sections:
        if not isinstance(sec, dict):
            continue

        try:
            level = int(sec.get("level", 1))
        except Exception:
            level = 1

        txt = (sec.get("text") or "").replace("\n", " ").strip()
        if not txt:
            continue

        if level <= 1:
            prefix = "□ "
        elif level == 2:
            prefix = "  ○ "
        elif level == 3:
            prefix = "    - "
        else:
            prefix = "      • "

        lines.append(prefix + txt)

    # 혹시 섹션이 비어 있으면 body 그대로 한 줄이라도 넣어주기
    if not lines:
        lines.append("□ " + body.strip())

    structured_body = "\n".join(lines)

    return summary, subheadline, headline, structured_body



# ===== 2) DOCX placeholder 치환 유틸 (문단/셀 단위 교체 – rendered(47) 스타일) =====
def _replace_in_paragraph(para, key: str, value: str) -> None:
    """
    1순위: placeholder 가 run 하나(or 여러 개) 안에 온전히 들어있으면
           → 해당 run 들의 text 만 치환 (스타일 유지).
    2순위: placeholder 가 run 사이에 쪼개져 있으면
           → 예전 방식처럼 paragraph 전체 텍스트를 한 번에 치환.
    """
    if value is None:
        value = ""

    if not para.runs:
        return

    # --- 1) placeholder 가 run.text 안에 온전히 들어있는지 먼저 체크 ---
    has_whole_run = any(key in run.text for run in para.runs)

    if has_whole_run:
        # run 스타일(색/폰트 등) 그대로 두고 텍스트만 치환
        for run in para.runs:
            if key in run.text:
                run.text = run.text.replace(key, value)
        return

    # --- 2) 어떤 run 에도 key 전체가 없으면, run 사이에 쪼개진 케이스 → fallback ---
    full_text = "".join(run.text for run in para.runs)
    if key not in full_text:
        return

    new_text = full_text.replace(key, value)

    # 첫 번째 run 에 전체 텍스트 넣고 나머지는 비워서,
    # placeholder 가 여러 run 으로 쪼개져 있어도 최소한 치환은 되도록 한다.
    para.runs[0].text = new_text
    for run in para.runs[1:]:
        run.text = ""


def _replace_in_paragraphs(doc: DocxDocument, key: str, value: str) -> None:
    for para in doc.paragraphs:
        if key in para.text:
            _replace_in_paragraph(para, key, value)


def _replace_in_tables(doc: DocxDocument, key: str, value: str) -> None:
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                if key in cell.text:
                    for para in cell.paragraphs:
                        _replace_in_paragraph(para, key, value)


def replace_all(doc: DocxDocument, key: str, value: str) -> None:
    _replace_in_paragraphs(doc, key, value)
    _replace_in_tables(doc, key, value)

# ===== 3) 템플릿 채우기 (bytes 반환) =====
def build_news_docx(req: NewsRequest) -> bytes:
    if not TEMPLATE_PATH.exists():
        print(f"[ERROR] news 템플릿을 찾을 수 없음: {TEMPLATE_PATH}")
        raise HTTPException(status_code=500, detail="news.docx 템플릿 파일을 찾을 수 없습니다.")

    # 1) LLM으로 요약/부제목/헤드라인/본문 구조 만들기
    summary, subheadline, headline, structured_body = make_news_meta_and_body(
        body=req.body,
        title=req.title,
    )
    doc = DocxDocument(TEMPLATE_PATH)

    # 2) placeholder 매핑
    mapping = {
        "{{press_time}}": req.press_time,
        "{{release_date}}": req.release_date,
        "{{headline}}": headline,
        "{{subheadline}}": subheadline,
        "{{summary}}": "",
        "{{BODY_ROOT}}": structured_body,
        "{{department}}": req.department or "",
        "{{chief_rank}}": req.chief_rank,
        "{{chief_name}}": req.chief_name,
        "{{chief_number}}": req.chief_number,
        "{{staff_main_rank}}": req.staff_main_rank,
        "{{staff_main_name}}": req.staff_main_name,
        "{{staff_main_number}}": req.staff_main_number,
        "{{staff_sub_rank}}": req.staff_sub_rank or "",
        "{{staff_sub_name}}": req.staff_sub_name or "",
        "{{staff_sub_number}}": req.staff_sub_number or "",
    }

    # BODY_ROOT 빼고 전부 run 기준 치환
    for key, value in mapping.items():
        if key == "{{BODY_ROOT}}":
            continue
        replace_all(doc, key, value or "")

    # BODY_ROOT만 여러 문단으로 쪼개서 삽입
    replace_body_root(doc, structured_body)

    with tempfile.TemporaryDirectory() as td:
        out_path = Path(td) / "news.docx"
        doc.save(out_path)
        return out_path.read_bytes()


# ===== 4) FastAPI 엔드포인트 (multipart/form-data + S3 업로드) =====
@router.post("/news")
async def generate_news(
    jobId: str = Form(..., description="프론트가 생성한 jobId (문자/숫자 허용)"),
    doc_type: str = Form(..., description="문서 유형 (예: default, news 등)"),
    companySlug: str = Form(..., description="회사 식별자 슬러그"),

    department: Optional[str] = Form(None, description="담당부서"),

    chief_name: str = Form(..., description="책임자 이름"),
    chief_rank: str = Form(..., description="책임자 직위"),
    chief_number: str = Form(..., description="책임자 연락처"),

    staff_main_name: str = Form(..., description="담당자1 이름"),
    staff_main_rank: str = Form(..., description="담당자1 직위"),
    staff_main_number: str = Form(..., description="담당자1 연락처"),

    staff_sub_name: Optional[str] = Form(None, description="담당자2 이름"),
    staff_sub_rank: Optional[str] = Form(None, description="담당자2 직위"),
    staff_sub_number: Optional[str] = Form(None, description="담당자2 연락처"),

    title: str = Form(..., description="보도자료 제목(헤드라인 후보)"),
    body: str = Form(..., description="보도자료 본문 (AI 요약/구조화 대상)"),
    release_date: str = Form(..., description="배포 날짜"),
    press_time: str = Form(..., description="보도 시점/보도 가능 시점"),
    want_presigned: bool = Form(False, description="S3 presigned URL 반환 여부"),
):
    """
    보도자료(news) 템플릿 기반 DOCX 생성 API
    """
    req = NewsRequest(
        doc_type="news",
        department=department,
        chief_name=chief_name,
        chief_rank=chief_rank,
        chief_number=chief_number,
        staff_main_name=staff_main_name,
        staff_main_rank=staff_main_rank,
        staff_main_number=staff_main_number,
        staff_sub_name=staff_sub_name,
        staff_sub_rank=staff_sub_rank,
        staff_sub_number=staff_sub_number,
        title=title,
        body=body,
        release_date=release_date,
        press_time=press_time,
    )

    # 1) DOCX bytes 생성
    docx_bytes = build_news_docx(req)

    # 2) 저장 경로
    file_id = "rendered"
    rendered_key = f"{RENDERED_PREFIX}/{doc_type}/{companySlug}/{jobId}/{file_id}.docx"
    presigned_url = None

    if LOCAL_MODE:
        local_out_dir = BASE_DIR / "output-local" / doc_type / companySlug / jobId
        local_out_dir.mkdir(parents=True, exist_ok=True)
        (local_out_dir / f"{file_id}.docx").write_bytes(docx_bytes)
        print(f"[LOCAL_MODE] saved: {local_out_dir / (file_id + '.docx')}")
    else:
        s3_put_bytes(
            S3_BUCKET,
            rendered_key,
            docx_bytes,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        print(f"[S3] put_object s3://{S3_BUCKET}/{rendered_key}")

        if want_presigned:
            presigned_url = s3.generate_presigned_url(
                ClientMethod="get_object",
                Params={"Bucket": S3_BUCKET, "Key": rendered_key},
                ExpiresIn=3600,
            )

    # 3) 콜백: /api/jobs/{jobId}/ready
    try:
        callback_url = f"{JOBS_READY_BASE}/{jobId}/ready"
        payload = {"company": companySlug, "docType": doc_type}
        r = requests.post(callback_url, json=payload, timeout=(5, 15))
        print(f"[CALLBACK] {callback_url} -> {r.status_code} {r.text[:160]}")
    except Exception as e:
        print(f"[CALLBACK] ERROR: {e}")

    return {
        "jobId": jobId,
        "renderedDocxKey": rendered_key,
        "resultJsonKey": None,
        "presignedUrl": presigned_url,
        "previewParagraphs": None,
    }
