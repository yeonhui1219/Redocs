# /workspace/ai-doc-checker/checker/run_auto_fix.py
import sys, os
sys.path.append(str(os.path.dirname(os.path.dirname(__file__))))  # retriever import 경로
# 프로젝트 루트 경로 추가 (app 모듈 import를 위해)
# run_auto_fix.py 위치: create-temp/ai-doc-checker/checker/run_auto_fix.py
# 프로젝트 루트: 3단계 위로 올라가야 함
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../"))
sys.path.insert(0, _project_root)

import re, json, argparse, traceback
from pathlib import Path
import requests

# txt_to_docx_bytes 함수 직접 구현 (app.main import 시 fastapi 의존성 문제 회피)
def txt_to_docx_bytes(text: str) -> bytes:
    """텍스트를 DOCX 바이트로 변환"""
    try:
        from docx import Document
        from docx.oxml.ns import qn
        from docx.shared import Pt
        import tempfile
        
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
        
        # 문단 추가
        for para in [p for p in text.split("\n\n") if p.strip()]:
            doc.add_paragraph(para)
        
        # 임시 파일로 저장 후 바이트 읽기
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "out.docx"
            doc.save(str(out))
            return out.read_bytes()
    except ImportError:
        # python-docx가 없으면 빈 바이트 반환
        return b""
from retriever.rag_llm import check_chunk, GMS_URL, GMS_KEY
from checker.rules import load_rules, mask_protect, unmask, looks_safe, endings_violation
from checker.planner import make_edit_plan
from checker.formatter_docx import apply_plan_to_docx


# BASE_DIR = Path("/workspace/ai-doc-checker")
# NUMBERING_DIR = BASE_DIR / "data" / "numbering"
BASE_DIR = Path(os.getenv("AIDC_HOME", Path(__file__).resolve().parents[1]))
NUMBERING_DIR = BASE_DIR / "data" / "numbering"
# ---------------- IO ----------------
def read_input_file(p: str) -> str:
    path = Path(p)
    if not path.exists():
        raise FileNotFoundError(f"입력 파일이 없습니다: {path}")
    if path.suffix.lower() == ".docx":
        try:
            from docx import Document
        except Exception as e:
            raise RuntimeError("`.docx`를 읽으려면 python-docx가 필요합니다. `pip install python-docx` 후 재시도") from e
        doc = Document(str(path))
        return "\n\n".join([para.text for para in doc.paragraphs])
    return path.read_text(encoding="utf-8")

def write_text(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")

def write_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

# ------------- numbering schema -------------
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

# ------------ paragraph utils ------------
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

    for i, p in enumerate(paras, 1):
        indent = leading_indent_units(p, unit=2)
        d, idx, symtxt, body = parse_paragraph(p, recognizers)

        # 번호가 없으면 그대로
        if d is None:
            out.append(p)
            continue

        # 들여쓰기가 더 깊으면 들여쓰기 기준으로 깊이 강제
        if indent > 0:
            d = min(indent, len(levels)-1)

        # 상위가 바뀌면 하위 카운터 리셋
        for k in list(counters):
            if k > d:
                counters.pop(k, None)

        # 기대 인덱스 = 이전 + 1
        counters[d] = counters.get(d, 0) + 1
        new_sym = make_symbol(levels[d][0], counters[d])
        new_line = f"{new_sym} {body}"

        if symtxt and not new_line.lstrip().startswith(symtxt):
            log.append({"paragraph": i, "from": symtxt, "to": new_sym, "reason": "renumbered"})

        out.append(new_line)

    return "\n\n".join(out), log

# --------------- PASS2: LLM style fix ---------------
def generate_fix(original: str, rule: str, suggestion: str, symbol_prefix: str | None,
                 system_prompt: str, user_prompt_suffix: str, protected_patterns: list[str]):
    if not (rule and suggestion):
        return original

    masked, repls = mask_protect(original, protected_patterns or [])

    sysmsg = system_prompt or (
        "너는 한국어 공문서 문체 교정 전문가다. "
        "의미, 수치, 사실 관계는 그대로 유지하되, "
        "공문서에 어울리는 자연스러운 문체로 다듬어라. "
        "맞춤법, 띄어쓰기, 조사, 종결어미, 문장 흐름을 매끄럽게 수정할 수 있다. "
        "문장 순서나 단락 구조를 바꾸거나 요약하지 말라."
    )

    usermsg = (
        f"[규칙]\n{rule}\n\n[세부 지침]\n{suggestion}\n\n"
        f"[원문]\n{masked}\n\n"   # ← f 추가!
        "위 문장에서 문체(어미, 조사, 띄어쓰기, 공백)만 최소 수정하세요. "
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

def fix_style(doc_text: str, org: str, schema: dict):
    """
    텍스트를 규칙에 맞게 수정하고 (수정된 텍스트, 로그 리스트) 튜플을 반환.
    어떤 경우에도 None을 반환하지 않도록 방어.
    """
    logs = []
    try:
        levels = normalize_levels(schema.get("levels"))
        recognizers = build_recognizers(levels)
        paras = split_paragraphs(doc_text)

        # 규칙 로드 & 정규화
        rules_raw = load_rules(org)
        rules = _normalize_rules(rules_raw)

        ALWAYS_FIX = os.getenv("ALWAYS_FIX", "0") == "1"

        fixed = []

        for i, p in enumerate(paras, 1):
            # 번호 심볼(있으면) 보존용
            _, _, symtxt, _ = parse_paragraph(p, recognizers)

            # RAG 점검 or 강제 교정
            if ALWAYS_FIX:
                parsed = {
                    "result": "VIOLATION",
                    "rule": rules.get("llm_rule", "문체 교정"),
                    "suggestion": rules.get("llm_suggestion", "맞춤법/띄어쓰기/조사/공백만 최소 수정"),
                }
            else:
                res = check_chunk(p)
                try:
                    parsed = json.loads(res)
                except json.JSONDecodeError:
                    parsed = {"result": "ERROR", "raw": res}

            parsed["paragraph_index"] = i
            parsed["original"] = p
            parsed["org"] = org

            # 종결어미 관련 규칙은 실제 위반시에만 적용
            if parsed.get("result") == "VIOLATION":
                rule_txt = parsed.get("rule", "")
                sugg_txt = parsed.get("suggestion", "")

                if ("종결" in rule_txt) or ("어미" in rule_txt) or ("ending" in rule_txt.lower()):
                    if not endings_violation(p):
                        newp = p
                    else:
                        newp = generate_fix(
                            p, rule_txt, sugg_txt, symtxt,
                            system_prompt=rules.get("system_prompt", ""),
                            user_prompt_suffix=rules.get("user_prompt_suffix", ""),
                            protected_patterns=rules.get("protected_patterns", []),
                        )
                else:
                    newp = generate_fix(
                        p, rule_txt, sugg_txt, symtxt,
                        system_prompt=rules.get("system_prompt", ""),
                        user_prompt_suffix=rules.get("user_prompt_suffix", ""),
                        protected_patterns=rules.get("protected_patterns", []),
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

# ---------------- CLI ----------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="점검할 파일 경로 (txt/docx)")
    ap.add_argument("--org", required=True, help="번호 규칙 적용할 기관 코드 (예: kdi, default)")
    ap.add_argument("--mode", choices=["numbering", "fix", "all"], default="all",
                    help="numbering: 번호만 재작성, fix: 문체만 교정, all: 둘 다")
    ap.add_argument("--output-dir", default="output")
    ap.add_argument("--output-prefix", default="공문")
    args = ap.parse_args()

    print(f"[Run] mode={args.mode}, org={args.org}")
    text = read_input_file(args.input)
    schema = load_numbering_schema(args.org)
    outdir = Path(args.output_dir); outdir.mkdir(parents=True, exist_ok=True)

    # 규칙 로드 (Planner에 실제 규칙 전달을 위해)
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

    # ✅ Planner 호출 (Edit Plan 생성)
    meta = {"doc_type": args.mode, "company": args.org}

    plan = make_edit_plan(
        text_or_ast=text,   # 문서 본문
        rules=rules_normalized,  # 실제 규칙 객체 전달
        meta=meta
    )

    write_json(outdir / "plan.json", plan)
    print("[Planner] plan.json 생성 완료")

    docx_bytes = txt_to_docx_bytes(text)   # 이미 있는 함수면 사용, 없으면 간단 변환 함수 사용
    result_docx = apply_plan_to_docx(docx_bytes, plan)

    with open(outdir / "result.docx", "wb") as f:
        f.write(result_docx)
    print("[Formatter] result.docx 생성 완료")

    # PASS1
    if args.mode in ("numbering", "all"):
        ntext, nlog = renumber(text, schema)
        write_text(outdir / f"{args.output_prefix}_번호수정본_{args.org}.txt", ntext)
        write_json(outdir / f"{args.output_prefix}_번호수정_로그_{args.org}.json", nlog)
        print("🔢 번호 재작성 완료")
    else:
        ntext = text

    # PASS2
    if args.mode in ("fix", "all"):
        ftext, flog = fix_style(ntext, args.org, schema)
        write_json(outdir / f"{args.output_prefix}_검사결과_{args.org}.json", flog)
        write_text(outdir / f"{args.output_prefix}_수정본_{args.org}.txt", ftext)
        print("✅ 문체 교정 완료")

if __name__ == "__main__":
    main()
