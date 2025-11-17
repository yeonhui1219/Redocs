from __future__ import annotations

import os
import json
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
import datetime
from typing import Optional, List
import re
from io import BytesIO

from fastapi import APIRouter, Form, HTTPException
from fastapi.responses import StreamingResponse

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt

import boto3
from botocore.config import Config
import requests
from dotenv import load_dotenv
from openai import OpenAI

# ======================
# 경로 / 템플릿 / 환경변수
# ======================

HERE = Path(__file__).resolve().parent
TEMPLATE_DOCX = HERE / "templates" / "공문양식.docx"

BASE_DIR = Path(__file__).resolve().parents[1]  # .../AI
# load_dotenv(BASE_DIR.parents[1] / ".env")       # 프로젝트 루트 .env
# load_dotenv(BASE_DIR / ".env", override=True)   # AI/.env (있으면)
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=True)

AWS_REGION = os.getenv("AWS_REGION", "ap-northeast-2")
S3_BUCKET = os.getenv("S3_BUCKET", "e109-redocs")
RENDERED_PREFIX = os.getenv("S3_PREFIX_RENDERED", "rendered")

LOCAL_MODE = os.getenv("LOCAL_MODE", "false").lower() == "true"
JOBS_READY_BASE = os.getenv("JOBS_READY_BASE", "https://redocs.co.kr/api/jobs")

CFG = Config(retries={"max_attempts": 5, "mode": "standard"})
s3 = boto3.client("s3", region_name=AWS_REGION, config=CFG)

OFFICIAL_MODEL = os.getenv("OFFICIAL_MODEL", "gpt-4o-mini")

GMS_URL_ENV = os.getenv("GMS_URL") or ""
GMS_KEY = os.getenv("GMS_KEY")


def s3_put_bytes(bucket: str, key: str, data: bytes, content_type: str):
    """단순 S3 업로드 래퍼"""
    s3.put_object(Bucket=bucket, Key=key, Body=data, ContentType=content_type)


# ======================
# GMS(OpenAI 호환) 클라이언트
# ======================

def get_gms_client() -> OpenAI:
    """
    news.py와 동일한 방식으로 GMS(OpenAI 호환) 클라이언트 생성.
    GMS_URL 에 /v1/chat/completions 이까지 들어가 있어도 /v1 로 정리.
    """
    if not GMS_KEY or not GMS_URL_ENV:
        print(
            f"[ERROR] GMS 설정 누락: GMS_URL={GMS_URL_ENV}, "
            f"GMS_KEY 존재여부={bool(GMS_KEY)}"
        )
        raise HTTPException(
            status_code=500,
            detail="GMS 설정(GMS_URL, GMS_KEY)이 없습니다. 서버 환경변수를 확인하세요.",
        )

    base = GMS_URL_ENV.rstrip("/")
    if base.endswith("/v1/chat/completions"):
        base = base[: -len("/chat/completions")]
    elif base.endswith("/chat/completions"):
        base = base[: -len("/chat/completions")]

    print(f"[GMS] using base_url = {base}")

    return OpenAI(
        base_url=base,
        api_key=GMS_KEY,
    )


# ======================
# 데이터 컨텍스트 정의
# ======================

@dataclass
class OfficialDocContext:
    # 상단 메타
    doc_number: str | None = None
    issue_date: datetime.date | None = None  # 없으면 오늘 날짜
    bottom_date: datetime.date | None = None
    receiver: str | None = None
    reference: str | None = None

    # 제목 / 본문
    subject: str | None = None
    greeting: str | None = None  # 기본값도 없음
    body_paragraphs: list[str] = field(default_factory=list)

    # 붙임
    attachments: list[str] = field(default_factory=list)

    # 하단 발신 정보
    sender_company: str | None = None  # "주식회사 OOO"
    sender_name: str | None = None
    sender_dept: str | None = None
    contact: str | None = None      # 대표 번호
    direct: str | None = None       # 직통
    email: str | None = None
    fax: str | None = None
    address: str | None = None


# ======================
# 내부 유틸 함수들
# ======================

def _set_korean_run(run, font_name: str = "맑은 고딕", size_pt: int = 11) -> None:
    font = run.font
    font.name = font_name
    font.size = Pt(size_pt)
    r = run._element.rPr
    if r is None:
        r = run._element.get_or_add_rPr()
    rFonts = r.rFonts
    if rFonts is None:
        rFonts = r._add_rPr().rFonts  # type: ignore
    rFonts.set(qn("w:eastAsia"), font_name)


def _normalize_spaces(text: str) -> str:
    """모든 공백(스페이스/탭/개행)을 제거해서 비교용 문자열로 만든다."""
    return "".join(ch for ch in text if not ch.isspace())


def _replace_line_start(paragraphs, prefix: str, new_text: str) -> None:
    """
    '문서번호 :', '발    신 ㅣ' 같은 문단을 찾아 전체 문단 내용을 new_text로 교체.
    공백/탭 등은 무시하고 비교한다.
    """
    norm_prefix = _normalize_spaces(prefix)

    for p in paragraphs:
        norm_text = _normalize_spaces(p.text)
        if norm_text.startswith(norm_prefix):
            for r in p.runs:
                r.text = ""
            if p.runs:
                r = p.runs[0]
            else:
                r = p.add_run()
            r.text = new_text
            return


def _replace_exact(paragraphs, exact: str, new_text: str) -> None:
    """
    전체 텍스트가 exact와 같은 문단을 찾아 교체.
    """
    for p in paragraphs:
        if p.text.strip() == exact:
            for r in p.runs:
                r.text = ""
            if p.runs:
                r = p.runs[0]
            else:
                r = p.add_run()
            r.text = new_text
            return


def _get_all_paragraphs(doc: Document):
    """
    문서 본문 + 모든 표(table) 안의 문단까지 포함해서 리스트로 반환.
    """
    paragraphs = list(doc.paragraphs)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                paragraphs.extend(cell.paragraphs)
    return paragraphs


def split_body_for_official_doc(text: str, max_items: int = 3) -> List[str]:
    """
    공문 본문을 단락으로 나누는 단순 버전.
    - 빈 줄(두 줄 개행) 기준으로 문단을 나누고
    - 앞에서부터 max_items 개만 사용.
    """
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    return paras[:max_items]


def parse_attachments_str(s: Optional[str]) -> List[str]:
    """
    프론트에서 줄바꿈으로 넘어온 붙임 문자열을 리스트로 변환.
    예:
      '제안서 1부\\n시범 일정표 1부'
      -> ['제안서 1부', '시범 일정표 1부']
    """
    if not s:
        return []
    return [line.strip() for line in s.splitlines() if line.strip()]


def parse_date_str(date_str: Optional[str], field_name: str) -> Optional[datetime.date]:
    """
    '2025-11-14' 같은 문자열을 date로 변환.
    형식이 잘못되면 400 에러를 던진다.
    """
    if not date_str:
        return None
    try:
        return datetime.date.fromisoformat(date_str)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"{field_name} 형식은 YYYY-MM-DD 로 입력해 주세요.",
        )


def make_safe_filename(name: str, suffix: str = ".docx") -> str:
    """
    HTTP 헤더에 넣어도 안전하도록 filename에서 한글/특수문자를 '_' 로 치환.
    """
    base = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
    if not base:
        base = "official"
    if not base.lower().endswith(suffix):
        base += suffix
    return base


# ======================
# 초안 → 공문 구조 AI 함수
# ======================

def make_official_from_draft(
    draft: str,
    subject_hint: Optional[str] = None,
) -> dict:
    """
    자유 형식 공문 초안(draft)를 받아서:
    - subject: 공문 제목
    - greeting: 인사말 (없으면 빈 문자열 가능)
    - body_paragraphs: 본문 문단 리스트
    - attachments: 붙임 리스트
    를 JSON으로 반환.
    """
    client = get_gms_client()

    system_prompt = (
        "너는 한국 기업/공공기관의 '공문'을 작성하는 비서다.\n"
        "입력으로 공문 초안(자유 서술)을 받으면, 공문 형식에 맞게 "
        "제목(subject) / 인사말(greeting) / 본문 문단(body_paragraphs) / 붙임(attachments)을 재구성한다.\n\n"
        "규칙:\n"
        "1) subject: 공문 제목 한 줄로만 작성한다.\n"
        "2) greeting: 필요하면 인사말 한 문단으로 작성하고, 굳이 필요없으면 빈 문자열로 둔다.\n"
        "3) body_paragraphs:\n"
        "   - 각 요소는 번호(1., 2. 등) 없이 한 문단씩 작성한다.\n"
        "   - 실제 공문의 내용(배경, 목적, 요청사항 등)을 자연스럽게 나눈다.\n"
        "4) attachments:\n"
        "   - 붙임이 있다면 ['견적서 1부', '제안서 1부'] 이런 식으로 작성한다.\n"
        "   - 붙임이 없다면 빈 배열([])로 둔다.\n"
        "5) 문어체 공문 스타일을 사용하되, 지나치게 딱딱하지 않게 자연스럽게 작성한다.\n\n"
        "반드시 다음 JSON 형식으로만 답하라.\n"
        "{\n"
        "  \"subject\": \"...\",\n"
        "  \"greeting\": \"...\",\n"
        "  \"body_paragraphs\": [\"...\", \"...\"],\n"
        "  \"attachments\": [\"...\", \"...\"]\n"
        "}\n"
    )

    user_content = "[공문 초안]\n" + draft
    if subject_hint:
        user_content = f"[제목 힌트]\n{subject_hint}\n\n" + user_content

    try:
        resp = client.chat.completions.create(
            model=OFFICIAL_MODEL,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        )
    except Exception as e:
        print("[ERROR] GMS(OpenAI) 호출 실패:", e)
        raise HTTPException(
            status_code=500,
            detail="공문 초안 분석 중 오류가 발생했습니다.",
        )

    content = resp.choices[0].message.content
    try:
        data = json.loads(content)
    except Exception as e:
        print("[ERROR] GMS 응답 JSON 파싱 실패:", e, "content=", content[:200])
        raise HTTPException(
            status_code=500,
            detail="공문 초안 분석 결과 파싱 중 오류가 발생했습니다.",
        )

    subject = data.get("subject") or ""
    greeting = data.get("greeting") or ""
    body_paragraphs = data.get("body_paragraphs") or []
    attachments = data.get("attachments") or []

    if isinstance(body_paragraphs, str):
        body_paragraphs = [
            p.strip() for p in body_paragraphs.split("\n") if p.strip()
        ]
    if isinstance(attachments, str):
        attachments = [
            p.strip() for p in attachments.split("\n") if p.strip()
        ]

    return {
        "subject": subject,
        "greeting": greeting,
        "body_paragraphs": body_paragraphs,
        "attachments": attachments,
    }


# ======================
# 템플릿 렌더링 함수
# ======================

def render_official_docx(
    ctx: OfficialDocContext,
    template_path: Path | None = None,
) -> bytes:
    """
    공문 양식 DOCX 템플릿을 열어서 ctx에 맞게 채우고, DOCX 바이너리를 반환.
    """
    if template_path is None:
        template_path = TEMPLATE_DOCX

    if not template_path.exists():
        raise FileNotFoundError(f"공문 템플릿을 찾을 수 없습니다: {template_path}")

    doc = Document(str(template_path))
    paragraphs = _get_all_paragraphs(doc)

    # ==== 상단 메타 ====
    if ctx.doc_number:
        _replace_line_start(paragraphs, "문서번호", f"문서번호 : {ctx.doc_number}")

    # 시행일자 (기본: 오늘)
    issue_date = ctx.issue_date or datetime.date.today()
    issue_date_str = issue_date.strftime("%Y년 %m월 %d일")
    _replace_line_start(paragraphs, "시행일자", f"시행일자 : {issue_date_str}")

    if ctx.receiver:
        _replace_line_start(paragraphs, "수    신", f"수    신 : {ctx.receiver}")

    # 참조: 값이 있으면 채우고, 없으면 줄 자체를 비움
    if ctx.reference:
        _replace_line_start(paragraphs, "참    조", f"참    조 : {ctx.reference}")
    else:
        _replace_line_start(paragraphs, "참    조", "")

    # ==== 제목 ====
    if ctx.subject:
        _replace_line_start(paragraphs, "제   목", f"제   목 : {ctx.subject}")

    # ==== 인사말 ====
    # 템플릿에 있는 "<<인사말>>" 줄을 찾아서
    # - greeting이 있으면 그걸로 교체
    # - greeting이 없으면 완전히 비워둔다.
    for p in paragraphs:
        if "<<인사말>>" in p.text:
            # 기존 텍스트 비우기
            for r in p.runs:
                r.text = ""

            # 사용자가 인사말을 넣었으면 채워주고,
            # 안 넣었으면 빈 줄로 둔다.
            if ctx.greeting and ctx.greeting.strip():
                if p.runs:
                    r = p.runs[0]
                else:
                    r = p.add_run()
                r.text = ctx.greeting.strip()
            break

    # ==== 본문 전체 붙여넣기 ====
    if ctx.body_paragraphs:
        body_text = "\n".join(ctx.body_paragraphs)

        for p in paragraphs:
            if "<<본문>>" in p.text:
                for r in p.runs:
                    r.text = ""
                if p.runs:
                    r = p.runs[0]
                else:
                    r = p.add_run()
                r.text = body_text
                break

    # ==== 붙임 ====
    if ctx.attachments:
        # 1) '붙임' 문단 찾기
        butim_index = None
        for idx, p in enumerate(paragraphs):
            if p.text.strip().startswith("붙임"):
                butim_index = idx
                break

        if butim_index is not None:
            attach_idx = 0
            # '붙임' 아래에 원래 있던 "- 첨부 ..." 줄들만 대상으로
            # 한 번에 "비우고 → 새 내용 채우기"까지 한다.
            for p in paragraphs[butim_index + 1:]:
                txt = p.text.strip()

                # 더 이상 붙임 영역이 아니면 종료
                if not txt.startswith("- 첨부"):
                    break

                # 일단 기존 텍스트 모두 비우고
                for r in p.runs:
                    r.text = ""

                # 남아 있는 첨부 항목이 있으면 채운다
                if attach_idx < len(ctx.attachments):
                    if p.runs:
                        r = p.runs[0]
                    else:
                        r = p.add_run()
                    r.text = f"- 첨부 {attach_idx + 1}. {ctx.attachments[attach_idx]}"
                    attach_idx += 1
                # 첨부 목록이 끝났으면 이 줄은 그냥 빈 줄로 둠
    else:
        # 첨부가 전혀 없으면 '붙임' 줄과 그 아래 기본 "- 첨부" 줄들 내용 비움
        butim_index = None
        for idx, p in enumerate(paragraphs):
            if p.text.strip().startswith("붙임"):
                butim_index = idx
                break
        if butim_index is not None:
            for p in paragraphs[butim_index:]:
                txt = p.text.strip()
                if txt.startswith("붙임") or txt.startswith("- 첨부"):
                    for r in p.runs:
                        r.text = ""
                else:
                    break


    # ==== 하단 발신 정보 ====
    def fill_field(prefix: str, value: str | None):
        if not value:
            return
        _replace_line_start(paragraphs, prefix, f"{prefix} ㅣ {value}")

    fill_field("발    신", ctx.sender_company)
    fill_field("연 락 처", ctx.contact)
    fill_field(
        "담    당",
        f"{ctx.sender_dept} {ctx.sender_name}"
        if (ctx.sender_dept or ctx.sender_name)
        else None,
    )
    fill_field("직    통", ctx.direct)
    fill_field("이 메 일", ctx.email)
    fill_field("F  A  X", ctx.fax)
    fill_field("주    소", ctx.address)

    # ==== 날짜 줄(맨 아래) ====
    bottom_date = ctx.bottom_date or issue_date
    bottom_date_str = bottom_date.strftime("%Y년 %m월 %d일")

    for p in paragraphs:
        if "날짜(자동입력)" in p.text:
            for r in p.runs:
                r.text = ""
            if p.runs:
                r = p.runs[0]
            else:
                r = p.add_run()
            r.text = bottom_date_str
            break

    # ==== 회사명 줄 ====
    if ctx.sender_company:
        for p in paragraphs:
            if "회사명(자동입력)" in p.text:
                for r in p.runs:
                    r.text = ""
                if p.runs:
                    r = p.runs[0]
                else:
                    r = p.add_run()
                r.text = ctx.sender_company
                break

    # ==== DOCX를 bytes로 반환 ====
    with tempfile.TemporaryDirectory() as td:
        out_path = Path(td) / "official.docx"
        doc.save(out_path)
        return out_path.read_bytes()


# ======================
# FastAPI 라우터
# ======================

router = APIRouter()


def build_context_from_request(
    *,
    body: str,
    subject: Optional[str],
    greeting: Optional[str],
    attachments: Optional[str],
    receiver: Optional[str],
    docNumber: Optional[str],
    reference: Optional[str],
    issueDate: Optional[str],
    bottomDate: Optional[str],
    senderCompany: Optional[str],
    senderDept: Optional[str],
    senderName: Optional[str],
    contact: Optional[str],
    direct: Optional[str],
    email: Optional[str],
    fax: Optional[str],
    address: Optional[str],
    use_ai: bool,
) -> OfficialDocContext:
    """
    공통 로직: 요청 파라미터 + use_ai 플래그를 받아 OfficialDocContext 생성.
    """

    # Swagger 기본값 "string" 정리
    def _clean(v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        t = v.strip()
        if not t:
            return None
        if t.lower() == "string":
            return None
        return v

    subject = _clean(subject)
    greeting = _clean(greeting)
    reference = _clean(reference)
    receiver = _clean(receiver)
    docNumber = _clean(docNumber)
    senderCompany = _clean(senderCompany)
    senderDept = _clean(senderDept)
    senderName = _clean(senderName)
    contact = _clean(contact)
    direct = _clean(direct)
    email = _clean(email)
    fax = _clean(fax)
    address = _clean(address)

    issue_date = parse_date_str(issueDate, "시행일자")
    bottom_date = parse_date_str(bottomDate, "하단 날짜")

    if use_ai:
        ai_data = make_official_from_draft(body, subject_hint=subject)

        subject_final = subject or ai_data.get("subject") or None

        if greeting is None:
            greeting_final = ai_data.get("greeting") or None
        else:
            greeting_final = greeting

        body_items = ai_data.get("body_paragraphs") or []
        if attachments:
            attach_list = parse_attachments_str(attachments)
        else:
            attach_list = ai_data.get("attachments") or []
    else:
        subject_final = subject
        greeting_final = greeting
        body_items = split_body_for_official_doc(body)
        attach_list = parse_attachments_str(attachments)

    attach_list = [
        a for a in attach_list
        if a and a.strip() and a.strip().lower() != "string"
    ]

    ctx = OfficialDocContext(
        doc_number=docNumber,
        issue_date=issue_date,
        bottom_date=bottom_date,
        receiver=receiver,
        reference=reference,
        subject=subject_final,
        greeting=greeting_final,
        body_paragraphs=body_items,
        attachments=attach_list,
        sender_company=senderCompany,
        sender_name=senderName,
        sender_dept=senderDept,
        contact=contact,
        direct=direct,
        email=email,
        fax=fax,
        address=address,
    )
    return ctx


# 1) 직접 다운로드 버전
@router.post("/official-doc")
async def create_official_doc(
    # --- 필수 ---
    jobId: str = Form(..., description="프론트에서 생성한 jobId"),
    body: str = Form(..., description="공문 초안 텍스트 (여기에 초안을 통째로 붙여넣기)"),

    # --- 옵션 ---
    subject: Optional[str] = Form(None, description="공문 제목(힌트)"),
    receiver: Optional[str] = Form(None, description="수신"),

    # --- 공문 상단 메타 ---
    docNumber: Optional[str] = Form(None, description="문서번호"),
    reference: Optional[str] = Form(None, description="참조"),
    greeting: Optional[str] = Form(None, description="인사말 (지금은 문서에 쓰지 않음)"),
    issueDate: Optional[str] = Form(None, description="시행일자 (YYYY-MM-DD)"),
    bottomDate: Optional[str] = Form(None, description="하단 날짜 (YYYY-MM-DD)"),

    # --- 붙임 ---
    attachments: Optional[str] = Form(None, description="붙임 목록 (줄바꿈으로 구분)"),

    # --- 하단 발신 정보 ---
    senderCompany: Optional[str] = Form(None, description="발신 회사명"),
    senderDept: Optional[str] = Form(None, description="담당 부서"),
    senderName: Optional[str] = Form(None, description="담당자 이름"),
    contact: Optional[str] = Form(None, description="대표 번호"),
    direct: Optional[str] = Form(None, description="직통 번호"),
    email: Optional[str] = Form(None),
    fax: Optional[str] = Form(None),
    address: Optional[str] = Form(None),

    # --- AI 사용 여부 ---
    use_ai: bool = Form(False, description="초안을 AI로 공문 구조로 재구성할지 여부"),
):
    """
    공문 초안 텍스트 + 메타 정보를 받아서
    공문 양식 DOCX 파일을 바로 다운로드할 수 있게 반환.
    """
    ctx = build_context_from_request(
        body=body,
        subject=subject,
        greeting=greeting,
        attachments=attachments,
        receiver=receiver,
        docNumber=docNumber,
        reference=reference,
        issueDate=issueDate,
        bottomDate=bottomDate,
        senderCompany=senderCompany,
        senderDept=senderDept,
        senderName=senderName,
        contact=contact,
        direct=direct,
        email=email,
        fax=fax,
        address=address,
        use_ai=use_ai,
    )

    docx_bytes = render_official_docx(ctx)

    safe_job_id = make_safe_filename(jobId, suffix="")
    file_name = make_safe_filename(f"{safe_job_id}_official")

    return StreamingResponse(
        BytesIO(docx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": f'attachment; filename="{file_name}"'
        },
    )


# 2) S3 업로드 버전
@router.post("/official-doc-s3")
async def generate_official_doc_s3(
    # --- S3 공통 ---
    jobId: str = Form(..., description="프론트에서 생성한 jobId"),
    doc_type: str = Form(..., description="문서 유형 (예: official 등)"),
    companySlug: str = Form(..., description="회사 식별자 슬러그"),
    want_presigned: bool = Form(False, description="S3 presigned URL 필요 여부"),

    # --- 공문 초안/메타 ---
    body: str = Form(..., description="공문 초안 텍스트 (AI 재구성 대상 또는 그대로 사용)"),
    subject: Optional[str] = Form(None, description="공문 제목(힌트)"),
    receiver: Optional[str] = Form(None, description="수신"),
    docNumber: Optional[str] = Form(None, description="문서번호"),
    reference: Optional[str] = Form(None, description="참조"),
    greeting: Optional[str] = Form(None, description="인사말"),
    issueDate: Optional[str] = Form(None, description="시행일자 (YYYY-MM-DD)"),
    bottomDate: Optional[str] = Form(None, description="하단 날짜 (YYYY-MM-DD)"),
    attachments: Optional[str] = Form(None, description="붙임 목록 (줄바꿈으로 구분)"),

    # --- 하단 발신 정보 ---
    senderCompany: Optional[str] = Form(None, description="발신 회사명"),
    senderDept: Optional[str] = Form(None, description="담당 부서"),
    senderName: Optional[str] = Form(None, description="담당자 이름"),
    contact: Optional[str] = Form(None, description="대표 번호"),
    direct: Optional[str] = Form(None, description="직통 번호"),
    email: Optional[str] = Form(None),
    fax: Optional[str] = Form(None),
    address: Optional[str] = Form(None),

    # --- AI 사용 여부 ---
    use_ai: bool = Form(False, description="초안을 AI로 공문 구조로 재구성할지 여부"),
):
    """
    공문 DOCX 생성 + S3 업로드 버전.
    """
    ctx = build_context_from_request(
        body=body,
        subject=subject,
        greeting=greeting,
        attachments=attachments,
        receiver=receiver,
        docNumber=docNumber,
        reference=reference,
        issueDate=issueDate,
        bottomDate=bottomDate,
        senderCompany=senderCompany,
        senderDept=senderDept,
        senderName=senderName,
        contact=contact,
        direct=direct,
        email=email,
        fax=fax,
        address=address,
        use_ai=use_ai,
    )

    docx_bytes = render_official_docx(ctx)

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


# ======================
# 로컬 테스트용 엔트리포인트
# ======================

if __name__ == "__main__":
    ctx = OfficialDocContext(
        doc_number="제2025-001호",
        receiver="한국무역협회 귀중",
        subject="AI 공문 자동화 시범 도입 관련",
        body_paragraphs=[
            "귀 협회의 AI 공문 자동화 프로젝트에 대한 시범 적용 계획을 안내드립니다.",
            "본 시범 사업은 공문 초안을 자동으로 양식에 맞추어 변환하는 기능을 포함합니다.",
            "세부 일정 및 기술 검토는 추후 협의 후 공유드리겠습니다.",
        ],
        attachments=["제안서 1부", "시범 적용 일정표 1부"],
        sender_company="주식회사 예시테크",
        sender_dept="AI사업팀",
        sender_name="소현서",
        contact="02-000-0000",
        direct="010-0000-0000",
        email="example@example.com",
        fax="02-000-0001",
        address="서울특별시 어딘가 123",
    )

    docx_bytes = render_official_docx(ctx)

    out_path = Path("test_official.docx")
    out_path.write_bytes(docx_bytes)
    print(f"생성 완료: {out_path.resolve()}")
