# -*- coding: utf-8 -*-
# checker/planner.py
from __future__ import annotations
import os, json, re, time, typing as T
from dataclasses import dataclass, asdict

# ──────────────────────────────────────────────────────────────────────────────
# 0) 허용 액션(화이트리스트)
# ──────────────────────────────────────────────────────────────────────────────
ALLOWED_ACTIONS: list[str] = [
    "set_font",
    "set_font_size",
    "set_line_spacing",
    "set_margins",
    "apply_numbering",
    "normalize_heading",
    "normalize_date",
    "split_merged_cells",
    "set_as_header",
    "insert_image_marker",
]

# ──────────────────────────────────────────────────────────────────────────────
# 1) 간단 스키마 (pydantic 없어도 동작하도록 dataclass 사용)
# ──────────────────────────────────────────────────────────────────────────────
@dataclass
class EditOp:
    target: str
    action: str
    value: T.Any | None = None
    rationale: str | None = None

@dataclass
class EditPlan:
    plan_version: str
    ops: list[EditOp]
    constraints: dict[str, T.Any]

    def to_dict(self) -> dict:
        return {
            "plan_version": self.plan_version,
            "ops": [asdict(op) for op in self.ops],
            "constraints": self.constraints,
        }

# ──────────────────────────────────────────────────────────────────────────────
# 2) 규칙 요약: rules.json → Planner용 Target Spec 축약
#    (너의 rules 구조 키에 맞춰 필요한 최소 키만 추출)
# ──────────────────────────────────────────────────────────────────────────────
def build_target_spec(rules: dict, meta: dict | None = None) -> dict:
    meta = meta or {}
    # 존재하지 않는 경우를 대비한 폴백 처리
    typography = rules.get("typography", {})
    title = typography.get("title", {})
    body = typography.get("body", {})

    spec = {
        "typography": {
            "title": {
                "font": title.get("font") or title.get("font_name") or "바탕체",
                "size_pt": title.get("size_pt") or 16,
            },
            "body": {
                "font": body.get("font") or body.get("font_name") or "바탕체",
                "size_pt": body.get("size_pt") or 11,
            },
        },
        "line_spacing": {
            "percentage": (
                rules.get("line_spacing", {}).get("percentage")
                or rules.get("paragraph", {}).get("line_spacing_percent")
                or 160
            )
        },
        "margins": rules.get("margins", {"top_mm": 20, "bottom_mm": 20, "left_mm": 25, "right_mm": 25}),
        "numbering": {
            "levels": rules.get("numbering", {}).get("levels", ["1.", "가.", "1)", "가)"])
        },
        "patterns": {
            "date": rules.get("patterns", {}).get("date", {}).get("canonical", "YYYY.MM.DD")
        },
        "meta": {
            "doc_type": meta.get("doc_type"),
            "company": meta.get("company"),
        },
    }
    return spec

# ──────────────────────────────────────────────────────────────────────────────
# 3) 텍스트 → 아주 간단한 AST (문단 리스트만이라도)
#    DOCX AST가 아직 없더라도 우선 이렇게 시작 가능
# ──────────────────────────────────────────────────────────────────────────────
def to_ast_from_text(text: str) -> dict:
    # 빈 줄 기준으로 문단을 나누고, 공백만 있는 줄은 제거
    paras = [p.strip() for p in text.splitlines() if p.strip() != ""]
    return {
        "sections": [{"type": "paragraph", "text": p} for p in paras]
    }

# ──────────────────────────────────────────────────────────────────────────────
# 4) LLM 호출 래퍼 (GMS 프록시/OPENAI 직접 호출 둘 중 하나 자동 선택)
#    run_auto_fix.py에 이미 GMS 사용 중이라면 이걸 그대로 써도 되고,
#    외부에서 콜백(llm_complete)로 주입해도 된다.
# ──────────────────────────────────────────────────────────────────────────────
def _gms_complete(system: str, user: str) -> str:
    """
    GMS 프록시를 통해 OpenAI Chat Completions 호춣.
    응답은 content(string)만 반환.
    """
    import requests
    GMS_URL = os.getenv("GMS_URL")
    GMS_KEY = os.getenv("GMS_KEY")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    if not GMS_URL or not GMS_KEY:
        raise RuntimeError("GMS_URL/GMS_KEY 가 .env에 필요합니다.")

    payload = {
        "model": model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    headers = {
        "Authorization": f"Bearer {GMS_KEY}",
        "Content-Type": "application/json",
    }
    r = requests.post(GMS_URL, json=payload, headers=headers, timeout=60)
    r.raise_for_status()
    data = r.json()
    return data["choices"][0]["message"]["content"]

def _openai_complete(system: str, user: str) -> str:
    """
    OpenAI 직통 호출(환경에 따라 미사용). GMS를 쓰고 있다면 필요 없음.
    """
    from openai import OpenAI
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    resp = client.chat.completions.create(
        model=model,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[{"role":"system","content":system},{"role":"user","content":user}],
    )
    return resp.choices[0].message.content

def default_llm_complete(system: str, user: str) -> str:
    # GMS가 있으면 GMS 우선, 없으면 OpenAI
    if os.getenv("GMS_URL") and os.getenv("GMS_KEY"):
        return _gms_complete(system, user)
    return _openai_complete(system, user)

# ──────────────────────────────────────────────────────────────────────────────
# 5) 프롬프트(Planner)
# ──────────────────────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """너는 공문서 형식 Planner다. 출력은 반드시 JSON(Edit Plan)만.
- 타깃 경로 문법: paragraph[i], heading[i], list[level=n], table[i], table[i].row[j]
- 허용 action: {allowed_actions}
- 각 op는 target/action/value/rationale를 포함한다.
- 애매하면 구체 규칙 우선. rationale에는 rules 키 경로를 남긴다.
- 실행은 하지 않는다. '계획'만 생성한다.
"""

USER_PROMPT = """[문서 AST]
{ast_excerpt}

[규칙 Target Spec]
{target_spec}

요구:
- 제목/본문/줄간격/여백/번호/날짜/표(헤더/병합) 위반을 찾아 ops로 계획을 만들어라.
- 긴 문서는 섹션별로 나눠 계획해도 좋지만, 최종 응답은 하나의 JSON에 합쳐서 반환.
- JSON 외 텍스트 금지.
"""

# ──────────────────────────────────────────────────────────────────────────────
# 6) JSON 블록만 추출 (모델이 여담을 붙였을 때 대비)
# ──────────────────────────────────────────────────────────────────────────────
_JSON_RE = re.compile(r"\{[\s\S]*\}\s*$")

def _extract_json_block(s: str) -> str:
    m = _JSON_RE.search(s)
    return m.group(0) if m else s  # 못 찾으면 원문 반환(나중에 json.loads에서 에러)

# ──────────────────────────────────────────────────────────────────────────────
# 7) 메인: Edit Plan 생성
# ──────────────────────────────────────────────────────────────────────────────
def make_edit_plan(
    text_or_ast: str | dict,
    rules: dict,
    meta: dict | None = None,
    llm_complete: T.Callable[[str, str], str] | None = None,
) -> dict:
    """
    입력: 원문 텍스트 또는 AST, 규칙(rules.json), 메타(doc_type/company 등), LLM 호출 콜백(선택)
    출력: plan(dict)  # {"plan_version":"1.0","ops":[...],"constraints":{...}}
    """
    ast = text_or_ast if isinstance(text_or_ast, dict) else to_ast_from_text(text_or_ast)
    target_spec = build_target_spec(rules, meta or {})

    system = SYSTEM_PROMPT.format(allowed_actions=ALLOWED_ACTIONS)
    user = USER_PROMPT.format(
        ast_excerpt=json.dumps(ast, ensure_ascii=False)[:8000],
        target_spec=json.dumps(target_spec, ensure_ascii=False),
    )

    complete = llm_complete or default_llm_complete

    # 재시도 2회까지
    last_err = None
    for _ in range(3):
        try:
            raw = complete(system=system, user=user)
            js = _extract_json_block(raw)
            data = json.loads(js)

            # 최소 검증/정규화
            ops = []
            for op in data.get("ops", []):
                action = op.get("action")
                if action not in ALLOWED_ACTIONS:
                    continue
                target = op.get("target")
                if not isinstance(target, str) or not target:
                    continue
                ops.append(EditOp(
                    target=target,
                    action=action,
                    value=op.get("value"),
                    rationale=op.get("rationale"),
                ))

            plan = EditPlan(
                plan_version=data.get("plan_version", "1.0"),
                ops=ops,
                constraints=data.get("constraints", {"idempotent": True, "allowed_actions": ALLOWED_ACTIONS}),
            )
            return plan.to_dict()
        except Exception as e:
            last_err = e
            time.sleep(0.7)

    raise RuntimeError(f"LLM plan 생성 실패: {last_err}")
