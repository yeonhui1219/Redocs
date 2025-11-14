# app/official_doc_mapper.py

from __future__ import annotations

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

HERE = Path(__file__).resolve().parent
TEMPLATE_DOCX = HERE / "templates" / "공문양식.docx"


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
    greeting: str | None = "귀사의 무궁한 발전을 기원합니다."
    body_paragraphs: list[str] = field(default_factory=list)  # 1,2,3 항목

    # 붙임
    attachments: list[str] = field(default_factory=list)  # ["견적서 1부", "제안서 1부", ...]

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
            # 기존 run 비우고 한 run으로 교체 (폰트/굵기 등은 그대로 유지)
            for r in p.runs:
                r.text = ""
            if p.runs:
                r = p.runs[0]
            else:
                r = p.add_run()
            r.text = new_text
            # _set_korean_run(r)  # 스타일 깨지니까 사용하지 않음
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
            # _set_korean_run(r)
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
    공문 1,2,3 항목으로 나누기 위한 아주 단순한 버전.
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
# 템플릿 렌더링 함수
# ======================

def render_official_docx(ctx: OfficialDocContext, template_path: Path | None = None) -> bytes:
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
    if ctx.reference:
        _replace_line_start(paragraphs, "참    조", f"참    조 : {ctx.reference}")

    # ==== 제목 ====
    if ctx.subject:
        _replace_line_start(paragraphs, "제   목", f"제   목 : {ctx.subject}")

    # ==== 인사말 ====
    if ctx.greeting:
        _replace_exact(paragraphs, "귀사의 무궁한 발전을 기원합니다.", ctx.greeting)

    # ==== 본문 전체 붙여넣기 ====
    if ctx.body_paragraphs:
        body_text = "\n".join(ctx.body_paragraphs)  # 여러 줄이면 \n으로 합침
        
        for p in paragraphs:
            if "<<본문>>" in p.text:
                # 기존 runs 비우고 텍스트 통째로 넣기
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
        # 1) '붙임' 이라는 문단의 위치를 찾는다
        butim_index = None
        for idx, p in enumerate(paragraphs):
            if p.text.strip().startswith("붙임"):
                butim_index = idx
                break

        if butim_index is not None:
            # 2) '붙임' 바로 아래 문단들에 순서대로 채워 넣는다
            attach_idx = 0
            for p in paragraphs[butim_index + 1 :]:
                if attach_idx >= len(ctx.attachments):
                    break

                # 비워주고 텍스트 채우기
                for r in p.runs:
                    r.text = ""
                if p.runs:
                    r = p.runs[0]
                else:
                    r = p.add_run()

                r.text = f"- 첨부 {attach_idx + 1}. {ctx.attachments[attach_idx]}"
                attach_idx += 1



    # ==== 하단 발신 정보 ====
    def fill_field(prefix: str, value: str | None):
        if not value:
            return
        _replace_line_start(paragraphs, prefix, f"{prefix} ㅣ {value}")

    fill_field("발    신", ctx.sender_company)
    fill_field("연 락 처", ctx.contact)
    fill_field(
        "담    당",
        f"{ctx.sender_dept} {ctx.sender_name}" if ctx.sender_dept or ctx.sender_name else None,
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
        # 템플릿에서 회사명 placeholder 문단만 찾아서 교체
        for p in paragraphs:
            if "회사명(자동입력)" in p.text:
                for r in p.runs:
                    r.text = ""
                if p.runs:
                    r = p.runs[0]
                else:
                    r = p.add_run()
                r.text = ctx.sender_company
                # 스타일은 템플릿 스타일 유지
                break



    # ==== DOCX를 bytes로 반환 ====
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as td:
        out_path = Path(td) / "official.docx"
        doc.save(str(out_path))
        return out_path.read_bytes()


# ======================
# FastAPI 라우터
# ======================

router = APIRouter()


@router.post("/official-doc")
async def create_official_doc(
    # --- 필수 ---
    jobId: str = Form(..., description="프론트에서 생성한 jobId"),
    body: str = Form(..., description="공문 본문 초안 텍스트 (여기에 글 전체를 붙여넣기)"),

    # --- 옵션 ---
    subject: Optional[str] = Form(None, description="공문 제목"),
    receiver: Optional[str] = Form(None, description="수신"),
        # --- 공문 상단 메타 ---
    docNumber: Optional[str] = Form(None, description="문서번호"),
    reference: Optional[str] = Form(None, description="참조"),
    greeting: Optional[str] = Form(None, description="인사말"),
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
):
    """
    공문 초안 텍스트 + 메타 정보를 받아서
    공문 양식 DOCX 파일을 바로 다운로드할 수 있게 반환하는 엔드포인트.
    (현재 버전은 ai-doc-checker 교정 없이 body 그대로 사용)
    """

    body_items = split_body_for_official_doc(body)
    attach_list = parse_attachments_str(attachments)
    issue_date = parse_date_str(issueDate, "시행일자")
    bottom_date = parse_date_str(bottomDate, "하단 날짜")

    ctx = OfficialDocContext(
        doc_number=docNumber,
        issue_date=issue_date,
        bottom_date=bottom_date,
        receiver=receiver,
        reference=reference,
        subject=subject,
        greeting=greeting,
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


# ======================
# 로컬 테스트용 엔트리포인트
# ======================

if __name__ == "__main__":
    # 간단 테스트용 컨텍스트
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
