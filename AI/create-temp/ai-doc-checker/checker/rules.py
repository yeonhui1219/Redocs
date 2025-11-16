from pathlib import Path
import os, json, re

# ---- 규칙 디렉터리 탐색: RULE_DIR(최우선) → AIDC_HOME/data/rules → /workspace/ai-doc-checker/data/rules ----
def _rules_root() -> Path:
    env_rule_dir = os.getenv("RULE_DIR")
    if env_rule_dir:
        p = Path(env_rule_dir)
        if p.exists():
            return p

    aidc_home = os.getenv("AIDC_HOME")
    if aidc_home:
        p = Path(aidc_home) / "data" / "rules"
        if p.exists():
            return p

    # 최후 폴백(기존 하드코드)
    return Path("/workspace/ai-doc-checker") / "data" / "rules"

# ---- 규칙 로더: org.json → default.json → rules.json 순서로 시도 ----
def load_rules(org: str) -> dict:
    root = _rules_root()
    cands = [root / f"{org}.json", root / "default.json", root / "rules.json"]
    for p in cands:
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                pass
    # 비어 있어도 안전 반환
    return {"system_prompt": "", "rules": [], "user_prompt_suffix": "", "protected_patterns": []}

# === 간단 보호 마스킹 ===
def mask_protect(s: str, patterns: list[str] | None):
    repls = []
    for idx, pat in enumerate(patterns or []):
        rx = re.compile(pat)
        def subfn(m):
            key = f"__PROT_{idx}_{len(repls)}__"
            repls.append((key, m.group(0)))
            return key
        s = rx.sub(subfn, s)
    return s, repls

def unmask(s: str, repls):
    for key, tok in repls:
        s = s.replace(key, tok)
    return s

# === 안전성 검증: 과대변환/수치유실 방지 ===
def looks_safe(original: str, fixed: str) -> bool:
    if not fixed or fixed.strip() == "":
        return False
    lo, lf = len(original), len(fixed)
    if lf > lo * 2.5 or lf < lo * 0.4:
        return False
    def finds(p, t): return re.findall(p, t)
    for pat in [r"\d+%", r"\b\d{4}\b", r"\b\d{1,3}(?:,\d{3})+\b"]:
        if finds(pat, original) and not finds(pat, fixed):
            return False
    return True

# === 종결어미 위반 탐지 ===
END_FORMS_FORMAL = ("습니다", "입니다", "바랍니다")
FORBIDDEN_IMPER = ("하시오", "하여야 한다", "하라")
FORBIDDEN_ASSERT = ("함이 옳다", "일 것이다")
# 비공식 어미 패턴 (정규식)
INFORMAL_ENDINGS = [
    r"음[\.\)]?$",  # "음", "음.", "음)"
    r"슴[\.\)]?$",  # "슴", "슴.", "슴)"
    r"어[\.\)]?$",  # "어", "어.", "어)"
    r"아[\.\)]?$",  # "아", "아.", "아)"
    r"지[\.\)]?$",  # "지", "지.", "지)"
    r"네[\.\)]?$",  # "네", "네.", "네)"
    r"게[\.\)]?$",  # "게", "게.", "게)"
]

def is_title_or_bullet(line: str) -> bool:
    # 제목/불릿/라벨은 종결어미 강제 금지
    return bool(re.match(r"^(\d+\.|[가-힣]\.|\(\d+\)|\([가-힣]\)|[□○•-])\s", line)) \
           or bool(re.match(r"^[\[\(〈<『\"'].*[〉>』\"']\s*$", line))

def endings_violation(line: str) -> bool:
    if is_title_or_bullet(line):
        return False
    if any(x in line for x in FORBIDDEN_IMPER + FORBIDDEN_ASSERT):
        return True
    # 비공식 어미 탐지 ("음", "슴" 등)
    for pattern in INFORMAL_ENDINGS:
        if re.search(pattern, line):
            return True
    # "다"로 끝나는 문장이면서 "습니다/입니다"가 없는 경우
    has_da = bool(re.search(r"[가-힣\w]\s*다[.\)]?$", line))
    has_sum = any(line.strip().endswith(f) for f in END_FORMS_FORMAL)
    return has_da and not has_sum  # "다"로 끝나는데 "습니다/입니다"가 없으면 위반
