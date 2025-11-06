from pathlib import Path
import json, re

BASE_DIR = Path("/workspace/ai-doc-checker")
RULES_DIR = BASE_DIR / "data" / "rules"

def load_rules(org: str) -> dict:
    p = RULES_DIR / f"{org}.json"
    if not p.exists():
        p = RULES_DIR / "rules.json"  # convert_rules.py가 생성하는 통합 규칙
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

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

# === 종결어미 위반 ‘탐지기’ (룰 적용 여부 결정) ===
END_FORMS_FORMAL = ("습니다", "입니다")
FORBIDDEN_IMPER = ("하시오", "하여야 한다", "하라")
FORBIDDEN_ASSERT = ("함이 옳다", "일 것이다")

def is_title_or_bullet(line: str) -> bool:
    # 제목/불릿/라벨은 종결어미 강제 금지
    return bool(re.match(r"^(\d+\.|[가-힣]\.|\(\d+\)|\([가-힣]\)|[□○•-])\s", line)) \
           or bool(re.match(r"^[\[\(〈<『“\"'].*[〉>』”\"']\s*$", line))

def endings_violation(line: str) -> bool:
    if is_title_or_bullet(line):
        return False
    # 금지형/추측형이 들어있으면 위반
    if any(x in line for x in FORBIDDEN_IMPER + FORBIDDEN_ASSERT):
        return True
    # 혼용 탐지: 문단 내부에 '다.' 체와 '습니다/입니다' 체가 섞였을 때만
    has_da = bool(re.search(r"[가-힣\w]\s*다[.\)]?$", line))
    has_sum = any(line.strip().endswith(f) for f in END_FORMS_FORMAL)
    return has_da and has_sum
