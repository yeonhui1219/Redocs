# /workspace/ai-doc-checker/checker/run_auto_fix.py

# ──────────────────────────────────────────────────────────────────────────────
# 1) 경로/환경 설정
# ──────────────────────────────────────────────────────────────────────────────

import sys, os
from pathlib import Path
sys.path.append(str(os.path.dirname(os.path.dirname(__file__))))  # retriever import 경로
# 프로젝트 루트 경로 추가 (app 모듈 import를 위해)
# run_auto_fix.py 위치: create-temp/ai-doc-checker/checker/run_auto_fix.py
# 프로젝트 루트: 4단계 위로 올라가야 함 (checker -> ai-doc-checker -> create-temp -> AI)
_project_root = Path(__file__).resolve().parents[3]  # 4단계 위로 (프로젝트 루트)
sys.path.insert(0, str(_project_root))

# .env 파일 로드 (환경변수 설정)
try:
    from dotenv import load_dotenv
    # 프로젝트 루트의 .env 파일 로드
    env_path = _project_root / ".env"
    if env_path.exists():
        load_dotenv(env_path)
        print(f"[Env] Loaded .env from {env_path}")
except ImportError:
    print("[Env] python-dotenv not installed, skipping .env load")

import re, json, argparse, traceback, time
import requests

# ──────────────────────────────────────────────────────────────────────────────
# 2) IO 유틸 (read/write)
# ──────────────────────────────────────────────────────────────────────────────

# txt_to_docx_bytes 함수 직접 구현 (app.main import 시 fastapi 의존성 문제 회피)
def txt_to_docx_bytes(text: str) -> bytes:
    """텍스트를 DOCX 바이트로 변환 (템플릿 지원)"""
    try:
        from docx import Document
        from docx.oxml.ns import qn
        from docx.shared import Pt
        import tempfile
        
        # 템플릿 경로 확인
        template_path = os.getenv("TEMPLATE_PATH")
        if template_path and Path(template_path).exists():
            # 템플릿에서 로드
            doc = Document(template_path)
            print(f"[Template] Loaded from {template_path}")
        else:
            # 빈 문서 생성
            doc = Document()
            # 한글 서체 설정
            style = doc.styles["Normal"]
            style.font.name = "맑은 고딕"
            style.font.size = Pt(11)
            r = style.element.rPr
            if r is None:
                r = style.element._add_rPr()  # type: ignore
            rFonts = r.rFonts
            if rFonts is None:
                rFonts = r._add_rPr().rFonts  # type: ignore
            rFonts.set(qn("w:eastAsia"), "맑은 고딕")
        
        # 문단 추가 (줄마다 새 문단 생성)
        for line in text.splitlines():
            if line.strip():  # 빈 줄 제외
                p = doc.add_paragraph(line.strip())
                p.paragraph_format.space_after = Pt(0)
        
        # 임시 파일로 저장 후 바이트 읽기
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "out.docx"
            doc.save(str(out))
            return out.read_bytes()
    except ImportError:
        # python-docx가 없으면 빈 바이트 반환
        return b""
    except Exception as e:
        print(f"[Template] Error loading template: {e}, falling back to empty document")
        # 템플릿 로드 실패 시 빈 문서로 fallback
        try:
            from docx import Document
            from docx.oxml.ns import qn
            from docx.shared import Pt
            import tempfile
            
            doc = Document()
            style = doc.styles["Normal"]
            style.font.name = "맑은 고딕"
            style.font.size = Pt(11)
            r = style.element.rPr
            if r is None:
                r = style.element._add_rPr()  # type: ignore
            rFonts = r.rFonts
            if rFonts is None:
                rFonts = r._add_rPr().rFonts  # type: ignore
            rFonts.set(qn("w:eastAsia"), "맑은 고딕")
            
            for line in text.splitlines():
                if line.strip():
                    p = doc.add_paragraph(line.strip())
                    p.paragraph_format.space_after = Pt(0)
            
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / "out.docx"
                doc.save(str(out))
                return out.read_bytes()
        except:
            return b""
from retriever.rag_llm import check_chunk, check_chunks_batch, GMS_URL, GMS_KEY
from checker.rules import load_rules, mask_protect, unmask, looks_safe, endings_violation, hard_fix_ending
from checker.planner import make_edit_plan
from checker.formatter_docx import apply_plan_to_docx
from checker.text_preprocessor import pre_normalize_text


try:
    # 패키지 형태로 사용할 때 (workspace 구조 등)
    from checker.convert_txt_to_word import txt_to_docx
except ImportError:
    # 현재 파일과 같은 폴더에서 직접 실행할 때
    from convert_txt_to_word import txt_to_docx


# BASE_DIR = Path("/workspace/ai-doc-checker")
# NUMBERING_DIR = BASE_DIR / "data" / "numbering"
BASE_DIR = Path(os.getenv("AIDC_HOME", Path(__file__).resolve().parents[1]))
NUMBERING_DIR = BASE_DIR / "data" / "numbering"
# ---------------- IO ----------------
def read_input_file(p: str) -> str:
    """
    입력 파일을 읽어 텍스트로 반환.
    
    전처리 레이어 분리:
    - .docx 파일: CLI에서 직접 DOCX를 넣는 경우 → DOCX 파싱 + pre_normalize_text() 적용
    - .txt 파일: API에서 넘어온 경우 (이미 normalize_input_text()로 전처리 완료) → 전처리 생략
    """
    path = Path(p)
    if not path.exists():
        raise FileNotFoundError(f"입력 파일이 없습니다: {path}")
    
    # 디버깅: 실제로 읽는 파일 경로와 내용 일부 출력
    print(f"[DEBUG] 입력 파일 읽기: {path.absolute()}")
    print(f"[DEBUG] 파일 존재 여부: {path.exists()}")
    print(f"[DEBUG] 파일 크기: {path.stat().st_size if path.exists() else 0} bytes")
    
    if path.suffix.lower() == ".docx":
        # CLI에서 직접 DOCX 넣는 경우만 DOCX → TEXT + pre_normalize_text 적용
        try:
            from docx import Document
        except Exception as e:
            raise RuntimeError("`.docx`를 읽으려면 python-docx가 필요합니다. `pip install python-docx` 후 재시도") from e
        doc = Document(str(path))
        text = "\n\n".join([para.text for para in doc.paragraphs])
        print(f"[DEBUG] DOCX 파일 읽기 완료: {len(text)}자 (처음 100자: {text[:100]}...)")
        # DOCX는 raw 텍스트이므로 전처리 필요
        text = pre_normalize_text(text)
        print(f"[DEBUG] DOCX 전처리 완료: {len(text)}자 (처음 100자: {text[:100]}...)")
    else:
        # .txt는 이미 FastAPI 쪽에서 normalize_input_text() 적용된 상태라고 가정
        text = path.read_text(encoding="utf-8")
        print(f"[DEBUG] 텍스트 파일 읽기 완료: {len(text)}자 (처음 100자: {text[:100]}...)")
        # 🔥 API에서 넘어온 .txt는 이미 전처리 완료 상태이므로 pre_normalize_text() 다시 호출하지 않음
        # (중복 전처리 방지)
        print(f"[DEBUG] 텍스트 파일은 이미 전처리 완료 상태로 가정 (전처리 생략)")
    
    return text

def write_text(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")

def write_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

# ──────────────────────────────────────────────────────────────────────────────
# 3) numbering schema & recognizers
# ──────────────────────────────────────────────────────────────────────────────

def load_numbering_schema(org: str) -> dict:
    p = NUMBERING_DIR / f"{org}.json"
    if not p.exists():
        p = NUMBERING_DIR / "default.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

def normalize_levels(levels_raw):
    levels = []
    for lv in levels_raw or []:
        if isinstance(lv, list):
            levels.append([str(x) for x in lv])
        elif isinstance(lv, str):
            levels.append([lv])
    return levels

# ---- symbol helpers (index -> symbol) ----
_HANG = ["가","나","다","라","마","바","사","아","자","차","카","타","파","하"]
def hang(n: int) -> str:
    return _HANG[n-1] if 1 <= n <= len(_HANG) else str(n)

def idx_to_circled_num(n: int) -> str:
    # ①(0x2460) ~ ⑳(0x2473)
    return chr(0x2460 + n - 1) if 1 <= n <= 20 else f"({n})"

def idx_to_circled_hangul(n: int) -> str:
    # ㉮(0x326E)=1, ㉯=2 ...
    base = ord("㉮")
    return chr(base + n - 1) if 1 <= n <= 14 else f"({hang(n)})"

def make_symbol(sample: str, n: int) -> str:
    """샘플(예: '1.', '가.', '1)', '(1)', '①', '㉮')을 보고 n번째 심볼 생성"""
    s = sample
    if s == "1.":  return f"{n}."
    if s == "1)":  return f"{n})"
    if s == "(1)": return f"({n})"
    if s == "가.": return f"{hang(n)}."
    if s == "가)": return f"{hang(n)})"
    if s == "①":  return idx_to_circled_num(n)
    if s == "㉮":  return idx_to_circled_hangul(n)
    # fallback
    return f"{n}."

# ---- symbol recognizers (symbol -> (depth, idx, matched_text)) ----
def _hang_to_idx(ch: str) -> int | None:
    try:
        return _HANG.index(ch) + 1
    except ValueError:
        return None

def _circled_num_to_idx(ch: str) -> int | None:
    cp = ord(ch)
    if 0x2460 <= cp <= 0x2473:
        return cp - 0x2460 + 1
    return None

def _circled_hangul_to_idx(ch: str) -> int | None:
    cp = ord(ch)
    if 0x326E <= cp <= 0x327B:  # ㉮~㉻ (여유)
        return cp - 0x326E + 1
    return None

def build_recognizers(levels):
    """
    각 depth의 샘플을 보고 해당 depth에서 쓸 정규식/파서 생성
    반환: [(depth, sample, regex, parser_func), ...]
    parser_func(s) -> (idx or None, matched_text or None)
    """
    recs = []
    for depth, syms in enumerate(levels):
        sample = syms[0] if syms else "1."
        if sample == "1.":
            rx = re.compile(r"^(\d+)\.\s*")
            def parser(s):
                m = rx.match(s)
                if not m: return None, None
                return int(m.group(1)), m.group(0).strip()
        elif sample == "1)":
            rx = re.compile(r"^(\d+)\)\s*")
            def parser(s):
                m = rx.match(s)
                if not m: return None, None
                return int(m.group(1)), m.group(0).strip()
        elif sample == "(1)":
            rx = re.compile(r"^\((\d+)\)\s*")
            def parser(s):
                m = rx.match(s)
                if not m: return None, None
                return int(m.group(1)), m.group(0).strip()
        elif sample == "가.":
            rx = re.compile(r"^([가-힣])\.\s*")
            def parser(s):
                m = rx.match(s)
                if not m: return None, None
                idx = _hang_to_idx(m.group(1))
                return (idx if idx else None), m.group(0).strip()
        elif sample == "가)":
            rx = re.compile(r"^([가-힣])\)\s*")
            def parser(s):
                m = rx.match(s)
                if not m: return None, None
                idx = _hang_to_idx(m.group(1))
                return (idx if idx else None), m.group(0).strip()
        elif sample == "①":
            rx = re.compile(r"^([\u2460-\u2473])\s*")
            def parser(s):
                m = rx.match(s)
                if not m: return None, None
                idx = _circled_num_to_idx(m.group(1))
                return (idx if idx else None), m.group(0).strip()
        elif sample == "㉮":
            rx = re.compile(r"^([\u326E-\u327B])\s*")
            def parser(s):
                m = rx.match(s)
                if not m: return None, None
                idx = _circled_hangul_to_idx(m.group(1))
                return (idx if idx else None), m.group(0).strip()
        else:
            # 알 수 없으면 숫자. 패턴으로 폴백
            rx = re.compile(r"^(\d+)\.\s*")
            def parser(s):
                m = rx.match(s)
                if not m: return None, None
                return int(m.group(1)), m.group(0).strip()

        recs.append((depth, sample, rx, parser))
    return recs

# ──────────────────────────────────────────────────────────────────────────────
# 4) paragraph parsing / classify_kind
# ──────────────────────────────────────────────────────────────────────────────

def split_paragraphs(text: str):
    t = text.replace("\r\n", "\n").strip()
    # 환경변수로 단일 청크 모드 토글
    if os.getenv("SINGLE_CHUNK", "0") == "1":
        return [t]
    parts = re.split(r"\n\s*\n", t)
    return [p.strip("\n") for p in parts if p.strip()]

def leading_indent_units(line: str, unit: int = 2) -> int:
    m = re.match(r"^(\s*)", line)
    spaces = len(m.group(1)) if m else 0
    return spaces // unit

def strip_leading_spaces(line: str) -> str:
    return re.sub(r"^\s+", "", line)

def parse_paragraph(text: str, recognizers):
    """
    각 depth 인식기를 돌려서 가장 먼저 매칭되는 것을 채택
    반환: (depth, idx, symbol_text, rest_text)
    """
    s = strip_leading_spaces(text)
    for depth, sample, rx, parser in recognizers:
        idx, matched = parser(s)
        if idx is not None:
            rest = s[len(matched):].lstrip()
            return depth, idx, matched, rest
    return None, None, None, text.strip()

# ---------------- PASS1: numbering rewrite ----------------
def renumber(doc_text: str, schema: dict):
    levels = normalize_levels(schema.get("levels"))
    recognizers = build_recognizers(levels)
    paras = split_paragraphs(doc_text)

    counters = {}  # depth -> running idx
    out = []
    log = []
    
    # 보고서식 → 공문서식 변환을 위한 패턴
    # "3.1" → "가.", "3.2" → "나." 등
    # 맨 앞에 "- "나 "• " 같은 불릿이 있어도 허용
    REPORT_PATTERN = re.compile(r"^(?:[-•·]\s*)?(\d+)\.(\d+)\s+(.+)")  # "3.1 제목" 또는 "- 3.1 제목" 형식
    # □ 불릿 → 공문서식 변환을 위한 패턴
    # "□ 웹사이트" → "가. 웹사이트" 등
    BOX_BULLET_PATTERN = re.compile(r"^□\s*(.+)")  # "□ 제목" 형식
    
    # □ 불릿 카운터 (각 상위 항목별로 관리)
    box_bullet_counter = {}  # {parent_key: counter}
    current_parent = None  # 현재 상위 항목 추적

    for i, p in enumerate(paras, 1):
        indent = leading_indent_units(p, unit=2)
        
        # □ 불릿 감지 및 변환 (예: "□ 웹사이트" → "가. 웹사이트")
        box_match = BOX_BULLET_PATTERN.match(p.strip())
        if box_match:
            body_text = box_match.group(1)  # 제목
            
            # 공문서식 2단계 번호로 변환 (가., 나., 다. ...)
            if len(levels) >= 2:
                # 상위 항목이 바뀌면 카운터 리셋
                # 상위 항목은 바로 앞의 heading_lv1 또는 이전 □ 항목
                if current_parent is None or i == 1:
                    current_parent = "default"
                    box_bullet_counter[current_parent] = 0
                
                box_bullet_counter[current_parent] += 1
                minor_idx = box_bullet_counter[current_parent]
                
                # 공문서식 2단계 번호 생성 (가., 나., 다. ...)
                new_sym = make_symbol(levels[1][0], minor_idx)  # levels[1] = "가."
                new_line = f"{new_sym} {body_text}"
                
                log.append({
                    "paragraph": i,
                    "from": "□",
                    "to": new_sym,
                    "reason": "box_bullet_to_official_format"
                })
                out.append(new_line)
                continue
        
        # 보고서식 번호 체계 감지 및 변환 (예: "3.1" → "가.")
        report_match = REPORT_PATTERN.match(p.strip())
        if report_match:
            major_num = int(report_match.group(1))  # 3
            minor_num = int(report_match.group(2))  # 1
            body_text = report_match.group(3)  # 제목
            
            # 공문서식 2단계 번호로 변환 (가., 나., 다. ...)
            # levels[1]이 "가." 형식이어야 함
            if len(levels) >= 2:
                # 상위 번호(3)에 해당하는 하위 번호 카운터 관리
                if major_num not in counters:
                    counters[major_num] = {}
                if "minor" not in counters[major_num]:
                    counters[major_num]["minor"] = 0
                
                counters[major_num]["minor"] += 1
                minor_idx = counters[major_num]["minor"]
                
                # 공문서식 2단계 번호 생성 (가., 나., 다. ...)
                new_sym = make_symbol(levels[1][0], minor_idx)  # levels[1] = "가."
                new_line = f"{new_sym} {body_text}"
                
                log.append({
                    "paragraph": i,
                    "from": f"{major_num}.{minor_num}",
                    "to": new_sym,
                    "reason": "report_to_official_format"
                })
                out.append(new_line)
                continue
        
        # 기존 로직 (공문서식 번호 처리)
        d, idx, symtxt, body = parse_paragraph(p, recognizers)
        
        # 상위 항목 추적 (heading_lv1이 나오면 □ 카운터 리셋)
        if d == 0:  # 1단계 제목 (1., 2., 3. 등)
            current_parent = f"parent_{idx}" if idx else "default"
            box_bullet_counter[current_parent] = 0

        # 번호가 없으면 그대로
        if d is None:
            out.append(p)
            continue

        # 들여쓰기가 더 깊으면 들여쓰기 기준으로 깊이 강제
        if indent > 0:
            d = min(indent, len(levels)-1)

        # 상위가 바뀌면 하위 카운터 리셋
        for k in list(counters):
            if isinstance(k, int) and k > d:
                counters.pop(k, None)

        # 기대 인덱스 = 이전 + 1
        counters[d] = counters.get(d, 0) + 1
        new_sym = make_symbol(levels[d][0], counters[d])
        new_line = f"{new_sym} {body}"

        if symtxt and not new_line.lstrip().startswith(symtxt):
            log.append({"paragraph": i, "from": symtxt, "to": new_sym, "reason": "renumbered"})

        out.append(new_line)

    return "\n\n".join(out), log

# ──────────────────────────────────────────────────────────────────────────────
# 5) LLM 체크 / plan 생성 glue
# ──────────────────────────────────────────────────────────────────────────────

def generate_fix(original: str, rule: str, suggestion: str, symbol_prefix: str | None,
                 system_prompt: str, user_prompt_suffix: str, protected_patterns: list[str],
                 endings_allowed: list[str] | None = None, endings_forbidden: list[str] | None = None,
                 node_kind: str | None = None):
    if not (rule and suggestion):
        return original

    # 넘버링 패턴 자동 보호
    numbering_patterns = re.findall(r'\d+(?:\.\d+)*[\.\)]', original)
    protected_patterns = list(set((protected_patterns or []) + numbering_patterns))
    
    masked, repls = mask_protect(original, protected_patterns)

    # 어미 규칙을 system_prompt에 명시적으로 추가
    endings_instruction = ""
    if endings_allowed or endings_forbidden:
        endings_instruction = "\n\n[종결 어미 규칙]\n"
        
        # role 기반 정책 명시 (node_kind보다 더 정확)
        role = "body"  # 기본값
        if node_kind:
            # 임시 노드로 role 감지
            temp_node = {"kind": node_kind, "text": original[:100]}  # 원문 일부만 사용
            role = detect_role(temp_node)
        
        if role == "heading":
            endings_instruction += "⚠️ 이 문단은 제목/소제목입니다. '입니다/합니다'를 붙이지 말고 명사형으로 유지하세요. 번호(예: '3.', '3.1')는 절대 변경하지 마세요.\n"
        elif role == "label":
            endings_instruction += "✅ 이 문단은 라벨 형식입니다. 콜론(:) 뒤의 내용을 자연스러운 공문서 문장으로 재작성하되, 라벨 부분은 유지하세요.\n"
        else:
            endings_instruction += f"✅ 이 문단의 kind는 '{node_kind or 'body'}'입니다. 본문 계열이므로 종결 어미를 수정해야 합니다.\n"
        
        if endings_allowed:
            allowed_str = ", ".join(endings_allowed)
            endings_instruction += f"✅ 허용 종결 어미: {allowed_str}\n"
            endings_instruction += "   문장은 반드시 위 허용 어미 중 하나로 끝나야 합니다.\n"
        if endings_forbidden:
            forbidden_str = ", ".join(endings_forbidden)
            endings_instruction += f"❌ 금지 종결 어미: {forbidden_str}\n"
            endings_instruction += "   위 금지 어미로 끝나는 문장은 반드시 허용 어미로 바꿔야 합니다.\n"
        endings_instruction += "\n⚠️ 중요: 모든 문장은 예외 없이 ~습니다 / ~입니다 / ~됩니다 / ~바랍니다로 끝나야 합니다.\n"
        endings_instruction += "   '다', '한다', '하다', '된다' 등으로 끝나는 문장은 반드시 존댓말로 바꾸세요.\n"
        endings_instruction += "\n예시:\n"
        endings_instruction += "  - '~함' → '~합니다'\n"
        endings_instruction += "  - '~임' → '~입니다'\n"
        endings_instruction += "  - '~것임' → '~것입니다'\n"
        endings_instruction += "  - '~함이 옳다' → '~하는 것이 옳습니다'\n"
        endings_instruction += "  - '올해 단풍은 색감과 지속 기간이 예년보다 우수하다.' → '올해 단풍은 색감과 지속 기간이 예년보다 우수합니다.'\n"
        endings_instruction += "  - '이번 조사에서 중요한 결과가 나왔다.' → '이번 조사에서 중요한 결과가 나왔습니다.'\n"
        endings_instruction += "  - '향후 지속적으로 관찰할 필요가 있다.' → '향후 지속적으로 관찰할 필요가 있습니다.'\n"

    sysmsg = system_prompt or (
        "너는 한국어 공문서/조직 보고서 스타일 편집기다.\n"
        "역할:\n"
        "- 문장은 존댓말 공문서체(합니다/입니다/됩니다/바랍니다)를 사용한다.\n"
        "- 다만 제목/소제목/라벨은 가능하면 명사형으로 유지하고, '입니다/합니다'를 붙이지 않는다.\n"
        "- 번호(예: '3.', '3.1', '①', '가.')는 절대 변경하거나 삭제하지 않는다.\n"
        "- 핵심 정보(숫자, 기관명, 기간 등)는 절대로 삭제하지 않는다.\n"
        "의미, 수치, 사실 관계는 그대로 유지하되, 공문서에 어울리는 자연스러운 문체로 다듬어라."
    )
    sysmsg += endings_instruction

    usermsg = (
        f"[규칙]\n{rule}\n\n[세부 지침]\n{suggestion}\n\n"
        f"[원문]\n{masked}\n\n"
        "위 문장에서 문체(어미, 조사, 띄어쓰기, 공백)를 규칙에 맞게 수정하세요. "
        "특히 종결 어미는 반드시 허용된 어미로 바꿔야 합니다. "
        "'다', '한다', '하다', '된다' 등으로 끝나는 문장은 예외 없이 ~습니다/~입니다/~됩니다/~바랍니다로 바꾸세요. "
        "문장 내용(사실, 수치, 고유명사)은 바꾸지 않지만, 문체(어미, 존대 표현)는 규칙에 어긋나면 자유롭게 수정해도 됩니다. "
        "의미, 수치, 내용, 어순, 문장 추가/삭제 금지. "
        "특히 요약, 재작성, 정리, 수정된 문장 외 다른 출력 금지. "
        "원문과 최대한 유사하게 유지하고 수정된 문장만 출력하세요."
    )




    try:
        r = requests.post(
            GMS_URL,
            headers={"Authorization": f"Bearer {GMS_KEY}", "Content-Type": "application/json"},
            json={"model": "gpt-4o-mini", "messages": [
                {"role": "system", "content": sysmsg},
                {"role": "user", "content": usermsg},
            ], "max_tokens": 1600},
            timeout=(10, 180),
        )
        if r.status_code != 200:
            print(f"[LLM] HTTP {r.status_code}: {r.text[:200]}")
            return original
        data = r.json()
        fixed = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
        print("[LLM 교정 미리보기]", fixed[:150])

        if symbol_prefix and fixed and not fixed.lstrip().startswith(symbol_prefix):
            fixed = f"{symbol_prefix} {fixed.lstrip()}"
        fixed = unmask(fixed or "", repls)
        return fixed if looks_safe(original, fixed) else original
    except Exception as e:
        print("[LLM] ERROR:", e)
        return original

# ──────────────────────────────────────────────────────────────────────────────
# 어미 수정 관련 헬퍼 함수들
# ──────────────────────────────────────────────────────────────────────────────

# 1단계: 타겟 노드 필터링
ALLOWED_KINDS_FOR_ENDING = {"body", "bullet_item", "labeled"}

def looks_like_heading(text: str) -> bool:
    """
    제목/소제목처럼 보이는 텍스트인지 판단
    
    Args:
        text: 확인할 텍스트
    
    Returns:
        True면 제목/소제목으로 보임, False면 본문
    """
    text_stripped = text.strip()
    
    # 너무 짧으면 (3~15자) 거의 제목일 확률이 큼
    if len(text_stripped) <= 15:
        return True
    
    # '3.1 현황 분석' 같은 패턴
    if re.match(r"^\d+(\.\d+)*\s+\S+", text_stripped):
        HEADING_KEYWORDS = ["개요", "현황 분석", "문제점 도출", "결론", "시사점", "목적", "배경", "방법", "결과", "토의"]
        for kw in HEADING_KEYWORDS:
            if kw in text_stripped:
                return True
    
    return False

def detect_role(node: dict) -> str:
    """
    노드의 역할 판단 (heading/label/body)
    
    Args:
        node: AST 노드 dict
    
    Returns:
        "heading", "label", 또는 "body"
    """
    text = node.get("text", "").strip()
    kind = node.get("kind", "")
    
    if kind in ("title", "section_title", "subsection_title") or looks_like_heading(text):
        return "heading"
    if kind == "labeled" or (":" in text[:20] and len(text) < 50):
        return "label"
    return "body"

def cleanup_headings_in_ast(ast: dict) -> int:
    """
    AST에서 제목에 붙은 '입니다/합니다' 및 원본 번호 패턴 제거
    
    Args:
        ast: AST 구조
    
    Returns:
        정리된 노드 개수
    """
    cleaned_count = 0
    for node in ast.get("sections", []):
        kind = node.get("kind", "")
        text = node.get("text", "").strip()
        
        if kind in ("title", "section_title", "subsection_title") or looks_like_heading(text):
            original = text
            
            # 1) '입니다/합니다' 제거
            text = re.sub(r"(입니다|합니다)[\.\s]*$", "", text).strip()
            
            # 2) 원본 번호 패턴 제거 (중복 방지)
            # 예: "가. 3.1 현황 분석" → "가. 현황 분석", "가. 1 현황 분석" → "가. 현황 분석"
            # 패턴: 이미 올바른 번호(가., 나., 1., 2. 등) 뒤에 원본 번호가 붙은 경우
            # "가. 3.1 ", "가. 1 ", "1. 3. " 같은 패턴 제거
            text = re.sub(r'^([가-힣\d]+[\.\)])\s+\d+(?:\.\d+)*[\.\)]?\s+', r'\1 ', text)  # "가. 3.1 ", "가. 1 " → "가. "
            text = re.sub(r'^(\d+[\.\)])\s+\d+[\.\)]?\s+', r'\1 ', text)  # "1. 3. ", "1. 1 " → "1. "
            
            if text != original:
                node["text"] = text
                cleaned_count += 1
                print(f"[DEBUG cleanup_headings] 제목 정리: '{original[:50]}...' → '{text[:50]}...'")
    
    return cleaned_count

def is_ending_target_node(node: dict) -> bool:
    """
    어미 수정 대상 노드인지 확인.
    
    Args:
        node: AST 노드 dict
    
    Returns:
        True면 어미 수정 대상, False면 제외
    """
    kind = node.get("kind")
    if kind not in ALLOWED_KINDS_FOR_ENDING:
        return False
    text = (node.get("text") or "").strip()
    if not text:
        return False
    
    # 제목/소제목처럼 보이면 제외
    if looks_like_heading(text):
        return False
    
    return True

# 2단계: 문장 분리/결합
def split_sentences(text: str) -> list[str]:
    """
    텍스트를 문장 단위로 분리.
    마침표/물음표/느낌표 + 공백 기준으로 분리.
    
    Args:
        text: 분리할 텍스트
        
    Returns:
        문장 리스트
    """
    text = text.strip()
    if not text:
        return []
    # "문장. 문장. 문장" → ["문장.", "문장.", "문장"]
    parts = re.split(r'(?<=[\.!?])\s+', text)
    return [p for p in parts if p.strip()]

def join_sentences(sentences: list[str]) -> str:
    """
    문장 리스트를 다시 한 줄로 합치기.
    
    Args:
        sentences: 문장 리스트
        
    Returns:
        합쳐진 텍스트
    """
    return " ".join(s.strip() for s in sentences if s.strip())

# 3단계: 문장 리스트를 LLM에 보내는 래퍼
def fix_sentences_with_llm(
    sentences: list[str],
    node_kind: str,
    org: str,
    rules: dict,
    rule_txt: str,
    sugg_txt: str,
    symbol_prefix: str | None,
    system_prompt: str,
    user_prompt_suffix: str,
    protected_patterns: list[str],
    endings_allowed: list[str] | None = None,
    endings_forbidden: list[str] | None = None,
) -> list[str]:
    """
    문장 리스트를 LLM에 보내서 수정하고, 수정된 문장 리스트를 반환.
    
    Args:
        sentences: 수정할 문장 리스트
        node_kind: 노드 종류 ("body", "bullet_item", "labeled")
        org: 기관 코드
        rules: 규칙 dict
        rule_txt: 규칙 텍스트
        sugg_txt: 제안 텍스트
        symbol_prefix: 심볼 접두사 (불릿 등)
        system_prompt: 시스템 프롬프트
        user_prompt_suffix: 사용자 프롬프트 접미사
        protected_patterns: 보호 패턴 리스트
        endings_allowed: 허용 종결 어미 리스트
        endings_forbidden: 금지 종결 어미 리스트
        
    Returns:
        수정된 문장 리스트
    """
    if not sentences:
        return []
    
    # 문장 리스트를 하나의 텍스트로 합치기 (LLM에 전달)
    combined_text = join_sentences(sentences)
    
    # 기존 generate_fix() 호출
    fixed_text = generate_fix(
        combined_text,
        rule_txt,
        sugg_txt,
        symbol_prefix,
        system_prompt=system_prompt,
        user_prompt_suffix=user_prompt_suffix,
        protected_patterns=protected_patterns,
        endings_allowed=endings_allowed,
        endings_forbidden=endings_forbidden,
        node_kind=node_kind,
    )
    
    # 수정된 텍스트를 다시 문장 단위로 분리
    fixed_sentences = split_sentences(fixed_text)
    
    # 원본 문장 수와 맞추기 (LLM이 문장을 추가/삭제했을 경우 대비)
    if len(fixed_sentences) != len(sentences):
        # 문장 수가 다르면 전체를 하나의 문장으로 처리
        return [fixed_text] if fixed_text else sentences
    
    return fixed_sentences

# 1-1단계: 노드용 어미 위반 검사 함수
def endings_violation_for_node(node: dict) -> bool:
    """
    노드의 어미 규칙 위반 여부를 확인.
    kind와 text를 함께 고려하여 검사.
    
    Args:
        node: AST 노드 dict
        
    Returns:
        True면 위반, False면 정상
    """
    from checker.rules import endings_violation
    
    kind = node.get("kind")
    if kind not in ALLOWED_KINDS_FOR_ENDING:
        return False
    
    text = (node.get("text") or "").strip()
    if not text:
        return False
    
    # text만 검사 (label은 이미 분리되어 있음)
    return endings_violation(text)

# 5단계: 사후 검증
def verify_endings_on_ast(ast: dict) -> list[dict]:
    """
    AST에서 어미 규칙 위반 노드를 찾아 반환.
    
    Args:
        ast: AST 구조
        
    Returns:
        위반 노드 리스트
    """
    bad_nodes = []
    for node in ast.get("sections", []):
        if not is_ending_target_node(node):
            continue
        if endings_violation_for_node(node):
            bad_nodes.append({
                "node": node,
                "kind": node.get("kind"),
                "text": (node.get("text", "") or "")[:100],  # 처음 100자만
                "index": node.get("index", 0),
            })
    return bad_nodes

def _normalize_rules(rules_obj):
    """rules.json이 list/dict 어떤 형태여도 안전하게 정규화"""
    if isinstance(rules_obj, list):
        return {"system_prompt": "", "rules": rules_obj}
    if isinstance(rules_obj, dict):
        if "rules" not in rules_obj:
            # 호환 키들
            rules_obj["rules"] = rules_obj.get("checks") or rules_obj.get("items") or []
        if "system_prompt" not in rules_obj:
            rules_obj["system_prompt"] = ""
        # 옵션 키 기본값
        rules_obj.setdefault("user_prompt_suffix", "")
        rules_obj.setdefault("protected_patterns", [])
        return rules_obj
    # 최후 방어
    return {"system_prompt": "", "rules": [], "user_prompt_suffix": "", "protected_patterns": []}

def fix_style_from_ast(ast: dict, org: str, rules: dict):
    """
    AST를 기반으로 문체를 수정하고 수정된 AST와 로그를 반환.
    body, bullet_item, labeled만 어미 수정 대상에 포함.
    문장 단위로 분리하여 LLM에 전달하고, 수정된 결과를 AST에 반영.
    
    Args:
        ast: AST 구조
        org: 기관 코드
        rules: 병합된 규칙 dict (S3에서 가져와 병합한 규칙, --rules로 전달된 규칙)
        
    Returns:
        (수정된 AST, 로그 dict)
    """
    print("[DEBUG] fix_style_from_ast() 진입")
    from checker.rules import endings_violation
    
    logs = []
    try:
        # 전달받은 규칙 사용 (S3에서 가져와 병합한 규칙)
        if rules:
            rules_normalized = _normalize_rules(rules)
        else:
            # fallback: 규칙이 없으면 로컬에서 로드
            rules_raw = load_rules(org)
            rules_normalized = _normalize_rules(rules_raw)
        
        # 어미 규칙 추출 (전달받은 규칙에서)
        endings_allowed = None
        endings_forbidden = None
        
        # 전달받은 규칙에서 어미 규칙 추출
        if isinstance(rules, dict) and "_original_structure" in rules:
            original = rules["_original_structure"]
            writing = original.get("writing", {})
            endings = writing.get("endings", {})
            formal = endings.get("formal", {})
            if formal:
                endings_allowed = formal.get("allowed", ["합니다", "입니다", "바랍니다"])
                forbidden_obj = endings.get("forbidden", {})
                if forbidden_obj:
                    endings_forbidden = forbidden_obj.get("imperative", []) + forbidden_obj.get("assertive", [])
        
        if not endings_allowed:
            if isinstance(rules, dict):
                writing = rules.get("writing", {})
                endings = writing.get("endings", {})
                formal = endings.get("formal", {})
                if formal:
                    endings_allowed = formal.get("allowed", ["합니다", "입니다", "바랍니다"])
                    forbidden_obj = endings.get("forbidden", {})
                    if forbidden_obj:
                        endings_forbidden = forbidden_obj.get("imperative", []) + forbidden_obj.get("assertive", [])
        
        if not endings_allowed:
            endings_allowed = ["합니다", "입니다", "바랍니다"]
        if not endings_forbidden:
            endings_forbidden = ["함", "임", "것임", "하시오", "하여야 한다", "하라"]
        
        ALWAYS_FIX = os.getenv("ALWAYS_FIX", "0") == "1"
        SKIP_RAG = os.getenv("SKIP_RAG", "0") == "1"
        RAG_BATCH_SIZE = int(os.getenv("RAG_BATCH_SIZE", "5"))
        
        # 1) 어미 위반 노드만 수집 (is_ending_target_node() 사용)
        targets = []
        total_sections = len(ast.get("sections", []))
        print(f"[DEBUG fix_style_from_ast] 전체 섹션 수: {total_sections}")
        
        for idx, node in enumerate(ast.get("sections", [])):
            kind = node.get("kind", "body")
            text = node.get("text", "")
            
            if not is_ending_target_node(node):
                if kind in ("body", "bullet_item", "labeled"):
                    print(f"[DEBUG fix_style_from_ast] 노드 {idx} 스킵: kind={kind}, text가 비어있거나 is_ending_target_node=False")
                continue
            
            # 어미 위반 체크 (endings_violation_for_node 사용)
            is_violation = endings_violation_for_node(node)
            if ALWAYS_FIX or is_violation:
                if kind == "labeled":
                    print(f"[DEBUG fix_style_from_ast] labeled 노드 {idx} 타겟 추가: label={node.get('label', '')}, text={text[:50]}..., violation={is_violation}")
                targets.append({
                    "node": node,
                    "index": idx,
                    "kind": kind,
                    "text": text,
                })
        
        print(f"[fix_style_from_ast] 어미 수정 대상: {len(targets)}개 노드 (전체 {total_sections}개 중)")
        
        if not targets:
            return ast, {"fixed": 0, "targets": 0}
        
        # 2) RAG 배치 처리 (위반 여부 확인)
        if SKIP_RAG:
            rag_results = [{"result": "OK"} for _ in targets]
        elif ALWAYS_FIX:
            rag_results = [{
                "result": "VIOLATION",
                "rule": rules_normalized.get("llm_rule", "문체 교정: 맞춤법, 띄어쓰기, 종결어미 수정"),
                "suggestion": rules_normalized.get("llm_suggestion", "공문서 문체에 맞게 종결어미를 '합니다/입니다/바랍니다'로 통일하고, 맞춤법/띄어쓰기/조사만 최소 수정"),
            } for _ in targets]
        else:
            rag_results = []
            chunks = [t["text"] for t in targets]
            
            for batch_start in range(0, len(chunks), RAG_BATCH_SIZE):
                batch_end = min(batch_start + RAG_BATCH_SIZE, len(chunks))
                batch_chunks = chunks[batch_start:batch_end]
                
                try:
                    batch_responses = check_chunks_batch(batch_chunks)
                    for res in batch_responses:
                        try:
                            parsed = json.loads(res)
                            rag_results.append(parsed)
                        except json.JSONDecodeError:
                            rag_results.append({"result": "ERROR", "raw": res})
                except Exception as e:
                    print(f"[RAG BATCH] 배치 처리 실패 ({batch_start}-{batch_end}), 개별 호출로 폴백: {e}")
                    for chunk in batch_chunks:
                        try:
                            res = check_chunk(chunk)
                            parsed = json.loads(res)
                            rag_results.append(parsed)
                        except Exception as e2:
                            print(f"[RAG] 개별 호출도 실패: {e2}")
                            rag_results.append({"result": "ERROR", "raw": res if 'res' in locals() else str(e2)})
        
        # 3) 문장 단위로 LLM에 전달하여 수정
        fixed_count = 0
        for i, target in enumerate(targets):
            node = target["node"]
            text = target["text"]
            kind = target["kind"]
            parsed = rag_results[i] if i < len(rag_results) else {"result": "OK"}
            
            parsed["paragraph_index"] = target["index"]
            parsed["original"] = text
            parsed["org"] = org
            parsed["kind"] = kind
            
            if parsed.get("result") == "VIOLATION" or ALWAYS_FIX:
                rule_txt = parsed.get("rule", "") or rules_normalized.get("llm_rule", "문체 교정: 맞춤법, 띄어쓰기, 종결어미 수정")
                sugg_txt = parsed.get("suggestion", "") or rules_normalized.get("llm_suggestion", "공문서 문체에 맞게 종결어미를 '합니다/입니다/바랍니다'로 통일하고, 맞춤법/띄어쓰기/조사만 최소 수정")
                
                # symbol_prefix 추출 (있으면)
                symtxt = None
                if kind == "bullet_item":
                    # 불릿 심볼 추출 시도
                    m = re.match(r"^([□○•\-]\s*)", text)
                    if m:
                        symtxt = m.group(1)
                
                # role 감지
                role = detect_role(node)
                
                # 문장 단위로 분리
                sentences = split_sentences(text)
                
                if sentences:
                    # 문장 리스트를 LLM에 전달하여 수정
                    fixed_sentences = fix_sentences_with_llm(
                        sentences=sentences,
                        node_kind=kind,
                        org=org,
                        rules=rules,
                        rule_txt=rule_txt,
                        sugg_txt=sugg_txt,
                        symbol_prefix=symtxt,
                        system_prompt=rules_normalized.get("system_prompt", ""),
                        user_prompt_suffix=rules_normalized.get("user_prompt_suffix", ""),
                        protected_patterns=rules_normalized.get("protected_patterns", []),
                        endings_allowed=endings_allowed,
                        endings_forbidden=endings_forbidden,
                    )
                    
                    # 수정된 문장 리스트를 다시 텍스트로 합치기
                    new_text = join_sentences(fixed_sentences)
                    
                    # AST 노드 업데이트
                    node["text"] = new_text
                    fixed_count += 1
                else:
                    # 문장 분리가 안 되면 원본 유지
                    new_text = text
            else:
                new_text = text
            
            parsed["fixed_preview"] = (new_text or "")[:160]
            logs.append(parsed)
        
        # 4) 하드 치환 패스: LLM 처리 후에도 여전히 위반인 노드들에 강제 적용
        hard_fixed_count = 0
        for node in ast.get("sections", []):
            # kind/body/labeled 필터링은 endings_violation_for_node가 해줌
            if not endings_violation_for_node(node):
                continue
            
            text = (node.get("text") or "").strip()
            if not text:
                continue
            
            new_text = hard_fix_ending(text)
            if new_text != text:
                node["text"] = new_text
                hard_fixed_count += 1
                if node.get("kind") == "labeled":
                    print(f"[DEBUG fix_style_from_ast] 하드 치환 적용: label={node.get('label', '')}, {text[:30]}... → {new_text[:30]}...")
        
        if hard_fixed_count:
            print(f"[fix_style_from_ast] 하드 어미 치환 적용: {hard_fixed_count}개 문단")
        
        # 5) 제목 정리 패스: LLM이 제목에 '입니다/합니다'를 붙인 경우 제거
        heading_cleaned_count = cleanup_headings_in_ast(ast)
        if heading_cleaned_count:
            print(f"[fix_style_from_ast] 제목 정리: {heading_cleaned_count}개 노드")
        
        log_summary = {
            "fixed": fixed_count,
            "hard_fixed": hard_fixed_count,
            "heading_cleaned": heading_cleaned_count,
            "targets": len(targets),
            "details": logs
        }
        
        return ast, log_summary
        
    except Exception as e:
        errlog = {
            "result": "ERROR",
            "error": str(e),
            "traceback": traceback.format_exc()
        }
        logs.append(errlog)
        return ast, logs

def fix_style(doc_text: str, org: str, schema: dict):
    """
    텍스트를 규칙에 맞게 수정하고 (수정된 텍스트, 로그 리스트) 튜플을 반환.
    어떤 경우에도 None을 반환하지 않도록 방어.
    기존 호환성을 위해 유지 (내부에서 AST 생성 후 fix_style_from_ast 호출)
    """
    logs = []
    try:
        levels = normalize_levels(schema.get("levels"))
        recognizers = build_recognizers(levels)
        paras = split_paragraphs(doc_text)

        # 규칙 로드 & 정규화
        rules_raw = load_rules(org)
        rules = _normalize_rules(rules_raw)

        # 어미 규칙 추출 (규칙 JSON의 _original_structure 또는 직접 구조에서)
        endings_allowed = None
        endings_forbidden = None
        
        # _original_structure에서 추출 시도
        if isinstance(rules_raw, dict) and "_original_structure" in rules_raw:
            original = rules_raw["_original_structure"]
            writing = original.get("writing", {})
            endings = writing.get("endings", {})
            formal = endings.get("formal", {})
            if formal:
                endings_allowed = formal.get("allowed", ["합니다", "입니다", "바랍니다"])
                forbidden_obj = endings.get("forbidden", {})
                if forbidden_obj:
                    endings_forbidden = forbidden_obj.get("imperative", []) + forbidden_obj.get("assertive", [])
        
        # 직접 구조에서 추출 시도 (fallback)
        if not endings_allowed:
            if isinstance(rules_raw, dict):
                writing = rules_raw.get("writing", {})
                endings = writing.get("endings", {})
                formal = endings.get("formal", {})
                if formal:
                    endings_allowed = formal.get("allowed", ["합니다", "입니다", "바랍니다"])
                    forbidden_obj = endings.get("forbidden", {})
                    if forbidden_obj:
                        endings_forbidden = forbidden_obj.get("imperative", []) + forbidden_obj.get("assertive", [])
        
        # 기본값 설정
        if not endings_allowed:
            endings_allowed = ["합니다", "입니다", "바랍니다"]
        if not endings_forbidden:
            endings_forbidden = ["함", "임", "것임", "하시오", "하여야 한다", "하라"]

        ALWAYS_FIX = os.getenv("ALWAYS_FIX", "0") == "1"
        SKIP_RAG = os.getenv("SKIP_RAG", "0") == "1"  # RAG 호출 (기본값: 실행)
        RAG_BATCH_SIZE = int(os.getenv("RAG_BATCH_SIZE", "5"))  # 배치 크기 (기본값: 5)

        fixed = []
        
        # 제목 패턴 (HEADING_RX와 동일)
        HEADING_RX = re.compile(r"^(\d+(\.\d+)*\s+.+)")
        # 섹션 제목 패턴: "1.", "2." 등 (단일 번호)
        SECTION_TITLE_RX = re.compile(r"^(\d+)\.\s+(.+)$")
        # 하위 섹션 제목 패턴: "1.1", "1.2" 등
        SUBSECTION_TITLE_RX = re.compile(r"^(\d+)\.(\d+)\s+(.+)$")
        # 섹션 마커 패턴: "<설문 결과>", "<개선사항>" 등
        SECTION_MARKER_RX = re.compile(r"^<[^>]+>\s*$")

        # 문단 전처리: 제목 감지 및 종결어미 제거
        processed_paras = []
        for i, p in enumerate(paras, 1):
            # 번호 심볼(있으면) 보존용
            _, _, symtxt, _ = parse_paragraph(p, recognizers)
            
            # 제목 감지: "1. 조사 개요", "2. 조사 결과입니다.", "1.1", "<설문 결과>" 등
            is_heading = bool(HEADING_RX.match(p.strip()) or 
                            SECTION_TITLE_RX.match(p.strip()) or 
                            SUBSECTION_TITLE_RX.match(p.strip()) or
                            SECTION_MARKER_RX.match(p.strip()))
            
            # 제목인 경우 종결어미 제거 (공문서 규칙: 제목에는 종결어미 사용 안 함)
            if is_heading:
                # 종결어미 패턴 제거: "입니다", "합니다", "바랍니다", "다." 등
                p_cleaned = p.strip()
                # 종결어미 제거 (뒤에서부터)
                endings_to_remove = ["입니다.", "합니다.", "바랍니다.", "다.", "입니다", "합니다", "바랍니다"]
                for ending in endings_to_remove:
                    if p_cleaned.endswith(ending):
                        p_cleaned = p_cleaned[:-len(ending)].rstrip()
                        # 마침표가 남아있으면 제거
                        if p_cleaned.endswith("."):
                            p_cleaned = p_cleaned[:-1].rstrip()
                        break
                p = p_cleaned
            
            processed_paras.append({
                "index": i,
                "text": p,
                "symtxt": symtxt,
                "is_heading": is_heading,
            })

        # RAG 배치 처리
        if SKIP_RAG:
            # RAG 호출 스킵 (성능 최적화)
            rag_results = [
                {"result": "OK", "rule": "", "suggestion": ""}
                for _ in processed_paras
            ]
        elif ALWAYS_FIX:
            # 강제 교정 모드
            rag_results = [
                {
                    "result": "VIOLATION",
                    "rule": rules.get("llm_rule", "문체 교정: 맞춤법, 띄어쓰기, 종결어미 수정"),
                    "suggestion": rules.get("llm_suggestion", "공문서 문체에 맞게 종결어미를 '합니다/입니다/바랍니다'로 통일하고, 맞춤법/띄어쓰기/조사만 최소 수정"),
                }
                for _ in processed_paras
            ]
        else:
            # RAG 배치 호출 (SKIP_RAG=0일 때만)
            rag_results = []
            chunks = [item["text"] for item in processed_paras]
            
            # 배치 단위로 처리
            for batch_start in range(0, len(chunks), RAG_BATCH_SIZE):
                batch_end = min(batch_start + RAG_BATCH_SIZE, len(chunks))
                batch_chunks = chunks[batch_start:batch_end]
                
                try:
                    batch_responses = check_chunks_batch(batch_chunks)
                    for res in batch_responses:
                        try:
                            parsed = json.loads(res)
                            rag_results.append(parsed)
                        except json.JSONDecodeError:
                            rag_results.append({"result": "ERROR", "raw": res})
                except Exception as e:
                    print(f"[RAG BATCH] 배치 처리 실패 ({batch_start}-{batch_end}), 개별 호출로 폴백: {e}")
                    # 실패 시 개별 호출로 폴백
                    for chunk in batch_chunks:
                        try:
                            res = check_chunk(chunk)
                            parsed = json.loads(res)
                            rag_results.append(parsed)
                        except Exception as e2:
                            print(f"[RAG] 개별 호출도 실패: {e2}")
                            rag_results.append({"result": "ERROR", "raw": res if 'res' in locals() else str(e2)})

        # RAG 결과를 기반으로 문체 교정 수행
        for i, item in enumerate(processed_paras):
            p = item["text"]
            symtxt = item["symtxt"]
            is_heading = item["is_heading"]
            parsed = rag_results[i] if i < len(rag_results) else {"result": "OK"}

            parsed["paragraph_index"] = item["index"]
            parsed["original"] = p
            parsed["org"] = org

            # 종결어미 관련 규칙은 실제 위반시에만 적용
            if parsed.get("result") == "VIOLATION":
                rule_txt = parsed.get("rule", "")
                sugg_txt = parsed.get("suggestion", "")

                # 제목인 경우 종결어미 제거 지시 추가
                if is_heading:
                    # 제목에는 종결어미를 사용하지 않으므로, 제목 전용 프롬프트 사용
                    title_rule = "제목·장·절·항에는 종결 어미를 사용하지 않습니다. 종결어미(입니다, 합니다, 바랍니다, 다 등)를 모두 제거하세요."
                    title_suggestion = "제목은 명사형으로 끝나야 합니다. 예: '조사 결과입니다.' → '조사 결과'"
                    newp = generate_fix(
                        p, title_rule, title_suggestion, symtxt,
                        system_prompt="너는 공문서 제목 교정 전문가다. 문서의 제목, 섹션 제목(1., 2., 1.1, 1.2 등), <…> 형태의 중간 제목에는 '합니다, 입니다'를 붙이지 않는다. 종결어미를 제거하고 명사형으로 끝나게 하라.",
                        user_prompt_suffix="",
                        protected_patterns=rules.get("protected_patterns", []),
                        endings_allowed=None,  # 제목은 종결어미 규칙 적용 안 함
                        endings_forbidden=None,
                        node_kind="section_title",  # 제목으로 처리
                    )
                elif ALWAYS_FIX or ("종결" in rule_txt) or ("어미" in rule_txt) or ("ending" in rule_txt.lower()):
                    newp = generate_fix(
                        p, rule_txt, sugg_txt, symtxt,
                        system_prompt=rules.get("system_prompt", ""),
                        user_prompt_suffix=rules.get("user_prompt_suffix", ""),
                        protected_patterns=rules.get("protected_patterns", []),
                        endings_allowed=endings_allowed,
                        endings_forbidden=endings_forbidden,
                        node_kind=None,  # 텍스트 기반이므로 kind 정보 없음
                    )
                else:
                    newp = generate_fix(
                        p, rule_txt, sugg_txt, symtxt,
                        system_prompt=rules.get("system_prompt", ""),
                        user_prompt_suffix=rules.get("user_prompt_suffix", ""),
                        protected_patterns=rules.get("protected_patterns", []),
                        endings_allowed=endings_allowed,
                        endings_forbidden=endings_forbidden,
                        node_kind=None,  # 텍스트 기반이므로 kind 정보 없음
                    )
            else:
                newp = p

            parsed["fixed_preview"] = (newp or "")[:160]
            logs.append(parsed)
            fixed.append(newp)

        return "\n\n".join(fixed), logs

    except Exception as e:
        # 예외가 나도 항상 (원문, 에러로그) 튜플 반환
        errlog = {
            "result": "ERROR",
            "error": str(e),
            "traceback": traceback.format_exc()
        }
        logs.append(errlog)
        return doc_text, logs

# ---------------- 검증 함수 ----------------
def _verify_document(docx_bytes: bytes, rules: dict) -> dict:
    """문서 자동 점검: 여백, 스타일, 번호 체계 등"""
    try:
        from docx import Document
        from docx.shared import Mm
        from io import BytesIO
        
        doc = Document(BytesIO(docx_bytes))
        checks = {}
        
        # 문서 레벨 검증
        if doc.sections:
            section = doc.sections[0]
            checks["margins"] = {
                "top_mm": section.top_margin.mm if section.top_margin else None,
                "bottom_mm": section.bottom_margin.mm if section.bottom_margin else None,
                "left_mm": section.left_margin.mm if section.left_margin else None,
                "right_mm": section.right_margin.mm if section.right_margin else None,
            }
        
        # 첫 3문단 검증
        para_checks = []
        for i, p in enumerate(doc.paragraphs[:3]):
            style_name = p.style.name if p.style else "Normal"
            font_name = p.runs[0].font.name if p.runs and p.runs[0].font.name else None
            font_size = p.runs[0].font.size.pt if p.runs and p.runs[0].font.size else None
            para_checks.append({
                "index": i,
                "style": style_name,
                "font": font_name,
                "size_pt": font_size,
            })
        checks["first_3_paragraphs"] = para_checks
        
        # 번호 체계 검증 (첫 10개 문단에서 번호 패턴 찾기)
        numbering_found = []
        numbering_levels = rules.get("numbering", {}).get("levels", [])
        for i, p in enumerate(doc.paragraphs[:10]):
            text = p.text.strip()
            for level_idx, pattern in enumerate(numbering_levels[:4]):  # 4단계만
                if text.startswith(pattern):
                    numbering_found.append({
                        "index": i,
                        "level": level_idx,
                        "pattern": pattern,
                    })
                    break
        checks["numbering"] = numbering_found
        
        # 기본 스타일 확인
        default_style = doc.styles.get("Normal", None)
        if default_style:
            checks["default_style"] = {
                "name": "Normal",
                "font": default_style.font.name if default_style.font else None,
            }
        
        return checks
    except Exception as e:
        return {"error": str(e)}

# ──────────────────────────────────────────────────────────────────────────────
# 6) CLI / main
# ──────────────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="점검할 파일 경로 (txt/docx)")
    ap.add_argument("--org", required=True, help="번호 규칙 적용할 기관 코드 (예: kdi, default)")
    ap.add_argument("--mode", choices=["numbering", "fix", "all"], default="all",
                    help="numbering: 번호만 재작성, fix: 문체만 교정, all: 둘 다")
    ap.add_argument("--output-dir", default="output")
    ap.add_argument("--output-prefix", default="공문")
    ap.add_argument("--rules", type=str, default=None, help="path to merged rules.json")
    args = ap.parse_args()

    print(f"[Run] mode={args.mode}, org={args.org}")
    text = read_input_file(args.input)
    schema = load_numbering_schema(args.org)
    outdir = Path(args.output_dir); outdir.mkdir(parents=True, exist_ok=True)

    # 규칙 로드 (--rules가 있으면 우선, 없으면 기존 로직)
    if args.rules:
        rules_path = Path(args.rules)
        if rules_path.exists():
            loaded = json.loads(rules_path.read_text(encoding="utf-8"))
            # 원본 구조 보존: _original_structure가 있으면 우선 사용
            if "_original_structure" in loaded and isinstance(loaded["_original_structure"], dict):
                rules_normalized = loaded["_original_structure"]  # 원본 구조 사용
                print(f"[Rules] Loaded from {args.rules} (using _original_structure)")
            else:
                rules_normalized = _normalize_rules(loaded)  # 정규화 보장
                print(f"[Rules] Loaded from {args.rules}")
        else:
            print(f"[Rules] File not found: {args.rules}, falling back to load_rules()")
            rules_raw = load_rules(args.org)
            rules_normalized = _normalize_rules(rules_raw)
    else:
        rules_raw = load_rules(args.org)
        rules_normalized = _normalize_rules(rules_raw)
    
    # numbering schema를 규칙에 병합 (numbering 정보가 규칙에 없을 경우 대비)
    if "numbering" not in rules_normalized or not rules_normalized.get("numbering"):
        rules_normalized["numbering"] = schema.get("numbering", {})
    if schema.get("levels"):
        if "numbering" not in rules_normalized:
            rules_normalized["numbering"] = {}
        if "levels" not in rules_normalized["numbering"]:
            rules_normalized["numbering"]["levels"] = schema["levels"]

    # PASS1: 번호 재작성 (텍스트 레벨)
    if args.mode in ("numbering", "all"):
        ntext, nlog = renumber(text, schema)
        print(f"[DEBUG] 번호 재작성 후 앞 300자:\n{ntext[:300]}")
        write_text(outdir / f"{args.output_prefix}_번호수정본_{args.org}.txt", ntext)
        write_json(outdir / f"{args.output_prefix}_번호수정_로그_{args.org}.json", nlog)
        print("🔢 번호 재작성 완료")
    else:
        ntext = text

    # ✅ 형식 적용 (PASS1 완료된 텍스트 사용)
    # 규칙 로드 & 정규화 (이미 위에서 했지만 명확성을 위해)
    meta = {"doc_type": args.mode, "company": args.org} if args.mode == "all" else {}
    
    # 구조화 파서 시도 (AST 생성) - fix_style 이전에 수행
    ast = None
    if args.mode in ("fix", "all"):
        try:
            # light 모드로 전처리
            from checker.text_preprocessor import pre_normalize_text
            normalized_text = pre_normalize_text(ntext)
            
            text = normalized_text.replace("\r\n", "\n").strip()
            
            # 구조화 파싱
            from checker.structured_parser import parse_report
            from checker.planner import convert_structured_to_ast
            
            print("[DEBUG] parse_report() 호출 전")
            structured = parse_report(text)
            print(f"[DEBUG] parse_report() 결과: {structured is not None} (structured가 None이면 False)")
            
            if structured:
                ast = convert_structured_to_ast(structured, rules=rules_normalized)
                print("[Parser] 구조화 파서 성공, AST 경로 사용")
                print(f"[DEBUG] AST 생성 완료: sections 개수={len(ast.get('sections', []))}")
                
                # 서술형 변환 적용 (fix_style_from_ast 전에)
                NARRATIVE_MODE = os.getenv("NARRATIVE_MODE", "0")
                NARRATIVE_MODE_TEST = os.getenv("NARRATIVE_MODE_TEST", "0")
                
                if NARRATIVE_MODE == "1" or NARRATIVE_MODE_TEST == "1":
                    from checker.narrative_transformer import apply_narrative_transforms, dump_narrative_test
                    
                    # 테스트 모드: 변환 전 AST 백업
                    ast_before = None
                    if NARRATIVE_MODE_TEST == "1":
                        import copy
                        ast_before = copy.deepcopy(ast)
                    
                    # 서술형 변환 적용
                    ast = apply_narrative_transforms(ast)
                    print("[Narrative] 서술형 변환 완료")
                    
                    # 테스트 모드: Before/After 비교 파일 생성
                    if NARRATIVE_MODE_TEST == "1" and ast_before:
                        test_output_path = outdir / f"{args.output_prefix}_서술형변환_테스트_{args.org}.txt"
                        dump_narrative_test(ast_before, ast, path=str(test_output_path))
            else:
                print("[Parser] 구조화 파서 실패 (섹션 없음), 기존 경로 사용")
                print("[DEBUG] structured가 None이므로 AST 생성 안 됨, fix_style()로 폴백 예정")
        except Exception as e:
            print(f"[WARN] 구조화 파서 예외: {e}, 기존 경로 사용")
            import traceback
            traceback.print_exc()
    
    # PASS2: 문체 교정 (AST 기반 또는 텍스트 레벨, LLM 사용)
    if args.mode in ("fix", "all"):
        print(f"[DEBUG] PASS2 진입: ast={ast is not None} (ast가 None이면 False)")
        if ast:
            # AST 기반 문체 교정
            print("[DEBUG] AST 기반 경로 선택, fix_style_from_ast() 호출 예정")
            ast, flog = fix_style_from_ast(ast, args.org, rules_normalized)
            
            # 사후 검증: 어미 규칙 위반 노드 확인
            bad_nodes = verify_endings_on_ast(ast)
            if bad_nodes:
                print(f"[WARN] 어미 규칙 위반 문단 {len(bad_nodes)}개 발견 (LLM 수정 후에도 남아 있음)")
                for bad in bad_nodes:
                    print(f"  - kind={bad['kind']}, index={bad['index']}, text={bad['text']}...")
                # 로그에 추가
                if isinstance(flog, dict):
                    flog["ending_violations_after_fix"] = bad_nodes
                elif isinstance(flog, list):
                    flog.append({"result": "WARNING", "ending_violations_after_fix": bad_nodes})
            
            # AST를 텍스트로 변환
            ftext = "\n\n".join([node.get("text", "") for node in ast.get("sections", []) if node.get("text")])
            print("[fix_style] AST 기반 문체 교정 완료")
        else:
            # 기존 텍스트 기반 문체 교정
            print("[DEBUG] AST가 None이므로 텍스트 기반 경로 선택, fix_style() 호출 예정")
            ftext, flog = fix_style(ntext, args.org, schema)
            print("[fix_style] 텍스트 기반 문체 교정 완료")
        
        write_json(outdir / f"{args.output_prefix}_검사결과_{args.org}.json", flog)

        # 최종 txt 경로
        fixed_txt_path = outdir / f"{args.output_prefix}_수정본_{args.org}.txt"
        
        # ✅ 문체 교정 결과에 오늘 날짜 적용
        from checker.date_updater import update_created_date
        # 규칙에서 날짜 형식 가져오기 (없으면 기본값 "YYYY.MM.DD" 사용)
        date_format = None
        if rules_normalized and isinstance(rules_normalized, dict):
            patterns = rules_normalized.get("patterns", {})
            date_pattern = patterns.get("date", {})
            date_format = date_pattern.get("canonical")
        ftext = update_created_date(ftext, date_format=date_format)
        
        # ✅ 적용된 텍스트를 저장
        write_text(fixed_txt_path, ftext)
        print("✅ 문체 교정 및 작성일자 업데이트 완료")
    else:
        ftext = ntext

    # ✅ 형식 적용 (PASS2 완료된 텍스트/AST 사용)
    if args.mode == "all":
        
        print(f"[DEBUG] make_edit_plan 입력 텍스트 앞 300자:\n{ftext[:300]}")
        t0 = time.time()
        
        # plan 생성
        if ast is not None:
            plan = make_edit_plan(
                text_or_ast=ast,  # AST 전달
                rules=rules_normalized,
                meta=meta
            )
        else:
            plan = make_edit_plan(
                text_or_ast=ftext,  # 기존 텍스트 전달
                rules=rules_normalized,
                meta=meta
            )
        
        planner_ms = int((time.time() - t0) * 1000)
        
        write_json(outdir / "plan.json", plan)
        print("[Planner] plan.json 생성 완료")

        t1 = time.time()
        
        # DOCX 생성
        # AST 기반이면 새 DOCX 생성, 아니면 기존 방식
        if ast is not None and plan.get("ast"):
            # AST 기반 DOCX 생성은 apply_plan_to_docx 내부에서 처리
            # 빈 DOCX를 넘기면 됨
            from docx import Document
            from docx.oxml.ns import qn
            from docx.shared import Pt
            doc = Document()
            # 한글 서체 설정
            style = doc.styles["Normal"]
            style.font.name = "맑은 고딕"
            style.font.size = Pt(11)
            r = style.element.rPr
            if r is None:
                r = style.element._add_rPr()  # type: ignore
            rFonts = r.rFonts
            if rFonts is None:
                rFonts = r._add_rPr().rFonts  # type: ignore
            rFonts.set(qn("w:eastAsia"), "맑은 고딕")
            
            import tempfile
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / "empty.docx"
                doc.save(str(out))
                docx_bytes = out.read_bytes()
        else:
            # 기존 방식: 텍스트 기반 DOCX 생성
            docx_bytes = txt_to_docx_bytes(ftext)
        
        result_docx = apply_plan_to_docx(docx_bytes, plan)
        formatter_ms = int((time.time() - t1) * 1000)
        
        # docx 미설치/빈 바이트 방어
        if not result_docx:
            print("[Formatter] ⚠️ DOCX bytes empty (python-docx 미설치?) — 스타일 적용 스킵")
        else:
            with open(outdir / f"{args.output_prefix}_포맷적용.docx", "wb") as f:
                f.write(result_docx)
            print("[Formatter] 포맷 적용 DOCX 생성 완료")
    else:
        # 형식 적용 안 함
        planner_ms = 0
        formatter_ms = 0
        result_docx = None
        plan = {"ops": [], "plan_version": "1.0"}

    # 결과 리포트 저장 (형식 적용한 경우만)
    if args.mode == "all" and result_docx:
        result_report = {
            "planner_ms": planner_ms,
            "formatter_ms": formatter_ms,
            "ops": len(plan.get("ops", [])),
            "plan_version": plan.get("plan_version", "1.0")
        }
        write_json(outdir / "result.json", result_report)
        print(f"[Report] planner={planner_ms}ms, formatter={formatter_ms}ms, ops={result_report['ops']}")

        # 문서 검증
        verify_result = _verify_document(result_docx, rules_normalized)
        print("[Check] 문서 검증 결과:")
        if "margins" in verify_result:
            m = verify_result["margins"]
            print(f"  [Check] margins: top={m.get('top_mm')}mm, bottom={m.get('bottom_mm')}mm, left={m.get('left_mm')}mm, right={m.get('right_mm')}mm")
        if "first_3_paragraphs" in verify_result:
            print(f"  [Check] 첫 3문단:")
            for p_check in verify_result["first_3_paragraphs"]:
                print(f"    para[{p_check['index']}]: style={p_check.get('style')}, font={p_check.get('font')}, size={p_check.get('size_pt')}pt")
        if "numbering" in verify_result:
            num_found = verify_result["numbering"]
            print(f"  [Check] 번호 체계: {len(num_found)}개 발견")
            if num_found:
                for n in num_found[:3]:
                    print(f"    para[{n['index']}]: level={n['level']}, pattern={n['pattern']}")
        write_json(outdir / "verify.json", verify_result)
        
        # 최종 검증 (빠른 셀프체크)
        ops_cnt = len(plan.get('ops', []))
        print(f"[Check] plan ops count: {ops_cnt}")
        if ops_cnt == 0:
            print("[Check] ❗ plan이 비었습니다. --rules에 merged_rules.json을 전달했는지, "
                  "planner에서 target 표준화/fallback이 켜져 있는지 확인하세요.")
        
        # result.docx 첫 문단 검사
        try:
            from docx import Document
            from io import BytesIO
            d = Document(BytesIO(result_docx))
            if d.paragraphs:
                p0 = d.paragraphs[0]
                font_name = None
                font_size = None
                line_spacing = None
                
                if p0.runs:
                    font_name = p0.runs[0].font.name if p0.runs[0].font.name else None
                    font_size = p0.runs[0].font.size.pt if (p0.runs[0].font.size) else None
                if p0.paragraph_format.line_spacing:
                    line_spacing = p0.paragraph_format.line_spacing
                
                print(f"[Check] font = {font_name}")
                print(f"[Check] size = {font_size}")
                print(f"[Check] line_spacing = {line_spacing}")
                
                if font_name or font_size or line_spacing:
                    print("[Check] ✅ 스타일 적용 확인됨")
                else:
                    print("[Check] ⚠️ WARNING: 스타일이 적용되지 않았을 수 있음")
            else:
                print("[Check] ⚠️ WARNING: 문서에 문단이 없음")
        except Exception as e:
            print(f"[Check] ⚠️ 검증 중 오류: {e}")

        # 🔥 여기서 규칙 기반 Word 변환 실행
        try:
            fixed_docx_path = outdir / f"{args.output_prefix}_수정본_{args.org}.docx"
            txt_to_docx(fixed_txt_path, fixed_docx_path)
            print(f"✅ Word 변환 완료: {fixed_docx_path}")
        except Exception as e:
            print("[DOCX 변환 오류]", e)


if __name__ == "__main__":
    main()
