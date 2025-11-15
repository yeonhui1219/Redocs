# app/rules_service.py
from pathlib import Path
from typing import List, Dict
from collections import defaultdict
import json, datetime, re
from .config import RULE_DIR, WS_RULE_DIR, AIDC_HOME
from .worker import run

def deep_merge(base: dict, override: dict) -> dict:
    out = dict(base or {})
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out

# === 섹션리스트 → 트리(dict) 어댑터 =========================
def sections_to_tree(rows: List[dict]) -> dict:
    """
    [ {section:"a-b-c", content:"..."}, ... ] 형태를
    {"a": {"b": {"c": "..."}}} 트리로 변환.
    'key-1', 'key-2'처럼 인덱스가 붙은 항목은 배열로 수집.
    줄바꿈이 포함된 content는 list로 변환.
    """
    root: dict = {}

    def set_path(d: dict, path: List[str], value: str):
        key = path[0]
        m = re.match(r"^(.*)-(\d+)$", key)  # e.g. size_pt-1
        idx = int(m.group(2)) if m else None
        key = m.group(1) if m else key

        # leaf
        if len(path) == 1:
            val = value.split("\n") if "\n" in value else value
            if idx is None:
                d[key] = val
            else:
                lst = d.setdefault(key, [])
                lst.append(val)
                d[key] = lst
            return

        # descend
        nxt = d.setdefault(key, {})
        set_path(nxt, path[1:], value)

    for r in rows or []:
        sec = (r.get("section") or "").strip()
        if not sec:
            continue
        set_path(root, sec.split("-"), (r.get("content") or "").rstrip())
    return root

def compile_sections_markdown(rows: List[dict], out_dir: Path):
    """섹션리스트를 간단 MD로 컴파일(인덱서 참고용)"""
    by_title = defaultdict(list)
    for r in rows or []:
        by_title[r.get("title","공문서 규칙")].append(r)

    parts = []
    for title, items in by_title.items():
        parts.append(f"# {title}\n")
        for i in items:
            parts.append(f"## {i.get('section','').strip()}\n\n{(i.get('content') or '').strip()}\n")

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "default_compiled_sections.md").write_text("\n\n".join(parts), encoding="utf-8")

# === 섹션형 → 인덱싱 가능한 {"rules":[...]} 자동 변환 =======
def coerce_to_indexable_rules(doc: dict) -> dict:
    """
    base_public_v5 같은 섹션형 JSON을 RAG 인덱서가 읽는 {"rules":[...]} 스키마로 변환.
    이미 rules가 있으면 그대로 통과.
    """
    if isinstance(doc.get("rules"), list) and doc["rules"]:
        return doc  # 이미 규칙 배열이 있으면 그대로 사용

    out = {
        "system_prompt": "너는 한국어 공문서 문체·형식 교정 전문가다. 의미/수치/사실은 유지하고, 맞춤법·띄어쓰기·종결어미·표기만 최소 수정하라.",
        "user_prompt_suffix": "",
        "protected_patterns": [],
        "rules": []
    }

    # numbering (4-6단계만 추출)
    num = (doc.get("numbering") or {})
    levels = num.get("levels") or []
    if levels:
        # 4-6단계만 사용 (8개 → 6개로 축소)
        levels_limited = levels[:6] if len(levels) > 6 else levels
        out["rules"].append({
            "title": "항목 번호 체계",
            "rule": f"항목 번호는 {', '.join(map(str, levels_limited))} 순으로 사용한다.",
            "suggestion": "하위 항목은 상위 대비 2타 들여쓰기, 기호 뒤 1타 공백 유지.",
            "category": "numbering"
        })
        # 원본 doc에도 제한된 levels 저장 (Planner에서 사용)
        if "numbering" not in doc:
            doc["numbering"] = {}
        doc["numbering"]["levels"] = levels_limited

    # writing tone
    w = (doc.get("writing") or {})
    tone = w.get("tone")
    if tone:
        out["rules"].append({
            "title": "문장 종결 어미",
            "rule": f"{tone}를 기본으로 한다.",
            "suggestion": "'합니다/입니다/바랍니다'만 허용하고 혼용 금지.",
            "category": "style"
        })

    # endings forbidden
    ends = w.get("endings") or {}
    forb = (ends.get("forbidden") or {})
    forb_all = (forb.get("imperative") or []) + (forb.get("assertive") or [])
    if forb_all:
        out["rules"].append({
            "title": "금지 종결/표현",
            "rule": "명령형·단정형·추측형 어미 및 금지 표현을 사용하지 않는다.",
            "suggestion": f"피해야 할 예: {', '.join(forb_all[:8])}",
            "category": "style"
        })

    # orthography
    ort = (w.get("orthography") or {})
    for r in ort.get("rules", []):
        # 섹션 리스트 형식에서 content가 여러 줄이면 문자열 리스트로 변환됨
        if isinstance(r, str):
            # 문자열인 경우: 문자열을 그대로 rule로 사용
            out["rules"].append({
                "title": "띄어쓰기",
                "rule": r,
                "suggestion": "예시를 참고해 동일 패턴을 적용한다.",
                "category": "orthography"
            })
        elif isinstance(r, dict):
            # dict인 경우: 기존 로직 유지
            out["rules"].append({
                "title": f"띄어쓰기: {r.get('category','')}",
                "rule": r.get("rule",""),
                "suggestion": "예시를 참고해 동일 패턴을 적용한다.",
                "category": "orthography"
            })

    # punctuation
    punc = (doc.get("punctuation") or {})
    if (punc.get("period") or {}).get("ymd_requires_period"):
        out["rules"].append({
            "title": "날짜 표기 마침표",
            "rule": "날짜(YYYY. M. D.)는 'D.' 뒤에 마침표를 찍는다.",
            "suggestion": "예: 2025. 2. 28.",
            "category": "punctuation"
        })

    # typography (필수 필드 보장)
    typo = (doc.get("typography") or {})
    if not typo:
        typo = {}
        doc["typography"] = typo
    
    # body 필수 필드 보장
    body = typo.get("body") or {}
    if not body:
        body = {}
        typo["body"] = body
    if not body.get("font"):
        body["font"] = "맑은 고딕"
    if not body.get("size_pt"):
        body["size_pt"] = 11
    if not body.get("line_spacing"):
        body["line_spacing"] = 160  # percentage
    
    if body.get("font") or body.get("size_pt"):
        out["rules"].append({
            "title": "기본 본문 서체",
            "rule": f"본문은 {body.get('font','')} {body.get('size_pt','')}pt를 기본으로 한다.",
            "suggestion": "제목/표/각주 등의 서체·크기는 기관 표준을 따른다.",
            "category": "typography"
        })
    
    # title 필수 필드 보장
    title_typo = typo.get("title") or {}
    if not title_typo:
        title_typo = {}
        typo["title"] = title_typo
    if not title_typo.get("font"):
        title_typo["font"] = "맑은 고딕 Bold"
    if not title_typo.get("size_pt"):
        title_typo["size_pt"] = [13, 14]  # 리스트 형식 지원

    # attachments
    att = (doc.get("attachments") or {})
    if att.get("label"):
        out["rules"].append({
            "title": "붙임 표기",
            "rule": "본문 다음 줄에 '붙임'을 표기하고 명칭과 수량을 적는다.",
            "suggestion": "여러 개면 1,2,3…으로 열거하고 한 줄에 묶지 않는다.",
            "category": "layout"
        })

    # references
    if doc.get("references"):
        out["rules"].append({
            "title": "관련/근거 표기",
            "rule": "단일 근거는 '관련' 또는 '근거'로 표기하고 문서명을 포함한다.",
            "suggestion": "여러 개면 가./나.로 항목화하거나 한 줄에 '가…, 나…'로 열거한다.",
            "category": "layout"
        })

    # patterns.date (canonical 필수 필드 보장)
    patterns = doc.get("patterns") or {}
    if not patterns:
        patterns = {}
        doc["patterns"] = patterns
    
    date_pat = patterns.get("date") or {}
    if not date_pat:
        date_pat = {}
        patterns["date"] = date_pat
    if not date_pat.get("canonical"):
        date_pat["canonical"] = "YYYY년 M월 D일"  # 기본값
    
    if date_pat:
        canonical = date_pat.get("canonical", "YYYY. M. D.")
        out["rules"].append({
            "title": "날짜 표기",
            "rule": f"기본 표기는 '{canonical}'를 따른다.",
            "suggestion": "요일 금지, 범위 표기는 '~' 또는 '-', 끝 마침표 필수.",
            "category": "punctuation"
        })

    # patterns.time
    time_pat = (doc.get("patterns") or {}).get("time") or {}
    if time_pat:
        system = time_pat.get("system", "24h")
        out["rules"].append({
            "title": "시간 표기",
            "rule": f"{system} 형식을 사용한다.",
            "suggestion": "예: 14:30",
            "category": "format"
        })

    # patterns.currency
    currency_pat = (doc.get("patterns") or {}).get("currency") or {}
    if currency_pat:
        out["rules"].append({
            "title": "금액 표기",
            "rule": f"비계약: {currency_pat.get('non_contract', '')}, 계약: {currency_pat.get('contract', '')}",
            "suggestion": "숫자와 한글 금액을 함께 표기한다.",
            "category": "format"
        })

    # layout
    layout = doc.get("layout") or {}
    if layout.get("structure"):
        struct = layout.get("structure", [])
        if isinstance(struct, list):
            out["rules"].append({
                "title": "문서 구조",
                "rule": f"문서는 {' → '.join(struct)} 순서로 구성한다.",
                "suggestion": "각 섹션은 명확하게 구분한다.",
                "category": "layout"
            })

    # header
    header = doc.get("header") or {}
    if header:
        out["rules"].append({
            "title": "머리말/수신자",
            "rule": "수신자 표기는 기관명과 직책을 명확히 표기한다.",
            "suggestion": "예: 행정안전부장관(행정제도과장)",
            "category": "layout"
        })

    # title
    title_sect = doc.get("title") or {}
    if title_sect:
        if title_sect.get("suffix_rule", {}).get("require_geon"):
            out["rules"].append({
                "title": "제목 접미사",
                "rule": "문서 제목 말미에 '건'을 사용한다.",
                "suggestion": "예: ○○ 사업 추진 협조 요청 건",
                "category": "layout"
            })

    # items
    items = doc.get("items") or {}
    if items:
        out["rules"].append({
            "title": "항목 작성",
            "rule": items.get("first_item_semantics", "정보를 명확히 표시한다."),
            "suggestion": "대등 연결은 항목 분할, 종속 연결은 미분할",
            "category": "content"
        })

    # ending_marker
    ending = doc.get("ending_marker") or {}
    if ending.get("token"):
        out["rules"].append({
            "title": "끝 표기",
            "rule": f"본문 끝에 '{ending.get('token', '끝.')}'을 표기한다.",
            "suggestion": "본문 끝에서 1자(2타) 띄우고 표기",
            "category": "layout"
        })

    # emphasis
    emphasis = doc.get("emphasis") or {}
    if emphasis:
        palette = emphasis.get("color_policy", {}).get("allowed_palette", [])
        if palette:
            out["rules"].append({
                "title": "강조 색상",
                "rule": f"허용 색상: {', '.join(palette[:5])}",
                "suggestion": "과도한 색상 강조 금지",
                "category": "format"
            })

    # audience
    audience = doc.get("audience") or {}
    if audience:
        target = audience.get("target", {})
        if target.get("official_name_only"):
            out["rules"].append({
                "title": "대상 표기",
                "rule": "공식 명칭만 사용하고 약칭을 피한다.",
                "suggestion": "예: 행정안전부 (행안부 X)",
                "category": "content"
            })

    # pagination
    pagination = doc.get("pagination") or {}
    if pagination:
        when = pagination.get("when", [])
        if when:
            out["rules"].append({
                "title": "쪽번호",
                "rule": f"다음 경우에 쪽번호를 표기: {', '.join(when[:3])}",
                "suggestion": "중앙 하단에 일련번호 표기",
                "category": "layout"
            })

    # punctuation 확장
    if punc:
        # comma
        if punc.get("comma", {}).get("after_enumerator"):
            out["rules"].append({
                "title": "열거 쉼표",
                "rule": "열거 항목 뒤에 쉼표를 사용한다.",
                "suggestion": "예: 가, 나, 다",
                "category": "punctuation"
            })
        # middle_dot
        mid_dot = punc.get("middle_dot", {})
        if mid_dot.get("joint_institutions"):
            out["rules"].append({
                "title": "중점 사용",
                "rule": "기관 공동 표기 시 '·'를 사용한다.",
                "suggestion": "예: 행정안전부·서울특별시",
                "category": "punctuation"
            })
        # semicolon
        if punc.get("semicolon", {}).get("avoid"):
            out["rules"].append({
                "title": "세미콜론",
                "rule": "세미콜론 사용을 자제한다.",
                "suggestion": "문장을 분리하거나 다른 구두점 사용",
                "category": "punctuation"
            })

    # terminology
    terminology = doc.get("terminology") or {}
    if terminology:
        pairs = terminology.get("pairs", {})
        for key, value in list(pairs.items())[:5]:  # 최대 5개만
            out["rules"].append({
                "title": f"용어: {key}",
                "rule": str(value),
                "suggestion": "정확한 용어 사용",
                "category": "terminology"
            })

    # typography 확장
    if typo:
        # title
        title_typo = typo.get("title") or {}
        if title_typo.get("font") or title_typo.get("size_pt"):
            size_pt = title_typo.get("size_pt")
            if isinstance(size_pt, list):
                size_pt = size_pt[0] if size_pt else None
            out["rules"].append({
                "title": "제목 서체",
                "rule": f"제목은 {title_typo.get('font', '')} {size_pt or ''}pt를 사용한다.",
                "suggestion": "중앙 정렬, 강조",
                "category": "typography"
            })
        # table
        table_typo = typo.get("table") or {}
        if table_typo.get("font") or table_typo.get("size_pt"):
            out["rules"].append({
                "title": "표 서체",
                "rule": f"표는 {table_typo.get('font', '')} {table_typo.get('size_pt', '')}pt를 사용한다.",
                "suggestion": "좁은 공간용",
                "category": "typography"
            })
        # line_spacing
        line_spacing = typo.get("line_spacing", {})
        if line_spacing.get("percentage"):
            out["rules"].append({
                "title": "줄간격",
                "rule": f"줄간격은 {line_spacing.get('percentage', 160)}%를 사용한다.",
                "suggestion": "전자문서 표준 간격",
                "category": "typography"
            })

    # layout_settings
    layout_settings = doc.get("layout_settings") or {}
    if layout_settings:
        margins = layout_settings.get("margins_mm") or {}
        if margins:
            out["rules"].append({
                "title": "여백 설정",
                "rule": f"상: {margins.get('top', 20)}mm, 하: {margins.get('bottom', 15)}mm, 좌: {margins.get('left', 25)}mm, 우: {margins.get('right', 25)}mm",
                "suggestion": "전자결재 기본 서식 권장 여백",
                "category": "layout"
            })

    # signature_block
    signature = doc.get("signature_block") or {}
    if signature:
        out["rules"].append({
            "title": "결재선",
            "rule": f"결재선은 {signature.get('position', '본문 우상단')}에 표기한다.",
            "suggestion": "작성자, 검토자, 결재자 순서",
            "category": "layout"
        })

    # writing.expression 확장
    expr = w.get("expression") or {}
    if expr.get("sentence_length_limit_chars"):
        limit = expr.get("sentence_length_limit_chars")
        out["rules"].append({
            "title": "문장 길이",
            "rule": f"한 문장은 {limit}자 내외로 작성한다.",
            "suggestion": expr.get("sentence_length_note", "필요시 문장 분할"),
            "category": "style"
        })
    if expr.get("clarity_tips"):
        tips = expr.get("clarity_tips", [])
        if isinstance(tips, list):
            for tip in tips[:3]:  # 최대 3개
                out["rules"].append({
                    "title": "문장 명확성",
                    "rule": str(tip),
                    "suggestion": "육하원칙 준수",
                    "category": "style"
                })

    # writing.orthography.description, note
    if ort.get("description"):
        out["rules"].append({
            "title": "띄어쓰기 원칙",
            "rule": ort.get("description", ""),
            "suggestion": "표준국어대사전 기준",
            "category": "orthography"
        })
    if ort.get("note"):
        out["rules"].append({
            "title": "띄어쓰기 참고",
            "rule": ort.get("note", ""),
            "suggestion": "공문서 특례",
            "category": "orthography"
        })

    # writing.endings 확장
    if ends.get("formal", {}).get("allowed"):
        allowed = ends.get("formal", {}).get("allowed", [])
        if isinstance(allowed, list):
            out["rules"].append({
                "title": "허용 종결 어미",
                "rule": f"허용 종결 어미: {', '.join(allowed)}",
                "suggestion": "문서 내 혼용 금지",
                "category": "style"
            })
    if ends.get("forbidden_phrases"):
        phrases = ends.get("forbidden_phrases", [])
        if isinstance(phrases, list) and phrases:
            out["rules"].append({
                "title": "금지 표현",
                "rule": f"다음 표현 사용 금지: {', '.join(phrases)}",
                "suggestion": "공식 종결 어미만 사용",
                "category": "style"
        })

    return out

# === JSON → Markdown 덤프(인덱서용 md 생성) ===============
def _md_from_rules_json(rules_json: dict) -> str:
    lines = []

    # Header
    meta = rules_json.get("metadata", {})
    title = meta.get("title", "Compiled Rules")
    version = meta.get("version", "")
    compiled_at = meta.get("compiled_at", "")
    lines.append(f"# {title}")
    if version or compiled_at:
        lines.append(f"- 버전: {version}  ")
        lines.append(f"- 컴파일 시각: {compiled_at}  ")
    if meta.get("description"):
        lines.append(f"> {meta['description']}")
    lines.append("")

    # rules[]
    rules = rules_json.get("rules", [])
    if isinstance(rules, list) and rules:
        lines.append(f"## 규칙 목록 ({len(rules)}개)")
        for i, r in enumerate(rules, 1):
            name = r.get("name") or r.get("title") or f"Rule {i}"
            desc = r.get("description") or r.get("desc") or r.get("rule","")
            ex = r.get("examples") or r.get("example") or []
            lines.append(f"### {i}. {name}")
            if desc:
                lines.append(str(desc))
            if ex:
                lines.append("**예시**")
                if isinstance(ex, list):
                    for e in ex:
                        lines.append(f"- {e}")
                else:
                    lines.append(f"- {ex}")
            lines.append("")
    else:
        lines.append("## 규칙 목록 (rules[] 없음)")
        lines.append("본 문서는 섹션 기반 규칙(JSON 섹션)을 인덱싱합니다.")
        lines.append("")

    # helper
    def add_section(title, obj):
        if not obj:
            return
        lines.append(f"## {title}")
        if isinstance(obj, dict):
            for k, v in obj.items():
                lines.append(f"### {k}")
                if isinstance(v, (str, int, float, bool)):
                    lines.append(f"- {v}")
                elif isinstance(v, list):
                    for it in v:
                        lines.append(f"- {it}")
                elif isinstance(v, dict):
                    for kk, vv in v.items():
                        lines.append(f"- **{kk}**: {vv}")
                lines.append("")
        elif isinstance(obj, list):
            for it in obj:
                lines.append(f"- {it}")
            lines.append("")
        else:
            lines.append(f"- {obj}")
            lines.append("")

    # unfold major sections
    doc = rules_json
    add_section("문서 구조(layout)", doc.get("layout"))
    add_section("번호/기호(numbering)", doc.get("numbering"))
    add_section("문체(writing)", doc.get("writing"))
    add_section("패턴(patterns)", doc.get("patterns"))
    add_section("타이포그래피(typography)", doc.get("typography"))
    add_section("머리말(header)", doc.get("header"))
    add_section("제목(title)", doc.get("title"))
    add_section("항목(items)", doc.get("items"))
    add_section("붙임(attachments)", doc.get("attachments"))
    add_section("끝표식(ending_marker)", doc.get("ending_marker"))
    add_section("관련/근거(references)", doc.get("references"))
    add_section("강조(emphasis)", doc.get("emphasis"))
    add_section("대상/수신자(audience)", doc.get("audience"))
    add_section("쪽번호(pagination)", doc.get("pagination"))
    add_section("구두점(punctuation)", doc.get("punctuation"))
    add_section("용어(terminology)", doc.get("terminology"))
    add_section("평가지표(metrics)", doc.get("metrics"))
    add_section("레이아웃 설정(layout_settings)", doc.get("layout_settings"))
    add_section("결재선(signature_block)", doc.get("signature_block"))

    return "\n".join(lines)

def dump_compiled_markdown(rules_json: dict, org: str = "default"):
    """인덱서가 읽을 *_compiled_rules.md 파일 생성"""
    RULE_DIR.mkdir(parents=True, exist_ok=True)
    WS_RULE_DIR.mkdir(parents=True, exist_ok=True)
    md = _md_from_rules_json(rules_json)
    for base in (RULE_DIR, WS_RULE_DIR):
        (base / f"{org}_compiled_rules.md").write_text(md, encoding="utf-8")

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
    from .config import PY
    run([PY, str(build_py)], cwd=AIDC_HOME)

