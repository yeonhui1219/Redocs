from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn
import json, os
from pathlib import Path

HERE = Path(__file__).resolve().parent
INPUT_TXT = HERE / "input.txt"
OUTPUT_DOCX = HERE / "output.docx"

RULE_PATH = os.getenv("DOC_RULES_FILE")

def iter_candidates():
    # 1) 환경변수 최우선
    if RULE_PATH:
        p = Path(RULE_PATH)
        yield p
        return

    base = HERE.parent  # .../ai-doc-checker

    # 2) 현재 구조 기준 (data/rules/ 밑에 저장됨)
    yield base / "data" / "rules" / "base_public_v5.json"
    yield base / "data" / "rules" / "rules.json"  # 혹시 rules.json 쓸 때 대비

    # 3) 혹시 상위 폴더에서 찾는 경우 (로컬/EC2 둘 다 커버)
    root = base
    for _ in range(3):
        root = root.parent
        yield root / "data" / "rules" / "base_public_v5.json"
        yield root / "create-temp" / "ai-doc-checker" / "data" / "rules" / "base_public_v5.json"


    # 4) 최후의 수단: 프로젝트 트리 안에서 glob 탐색
    project_root = HERE
    for _ in range(6):
        project_root = project_root.parent
        try:
            for p in project_root.glob("**/ai-doc-checker/data/base_public_v5.json"):
                yield p
        except Exception:
            pass

def load_rules_array():
    tried = []
    for p in iter_candidates():
        tried.append(str(p))
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict) and "rules" in data:
                    print(f"🔎 rules load: {p} (dict.rules)")
                    return data["rules"], p
                if isinstance(data, list):
                    print(f"🔎 rules load: {p} (list)")
                    return data, p
            except Exception as e:
                print(f"⚠️ rules parse error: {p} -> {e}")
    print("⚠️ rules not found in candidates. Tried:")
    for t in tried:
        print("   -", t)
    return [], None

def pick_typography():
    rules, used = load_rules_array()

    def get_content(keys):
        keys = {str(k) for k in keys}
        for r in rules:
            if isinstance(r, dict) and str(r.get("section","")).strip() in keys:
                return str(r.get("content","")).strip()
        return ""

    font_name = get_content({"typography-body-font", "typography.font"})
    size_pt  = get_content({"typography-body-size_pt", "typography.size_pt"})

    if not font_name:
        font_name = "맑은 고딕"
    alias = {"굴림체":"굴림", "돋움체":"돋움", "바탕체":"바탕"}
    font_name = alias.get(font_name, font_name)

    try:
        size_pt = int(float(size_pt))
    except Exception:
        size_pt = 12

    print(f"📝 typography picked -> font='{font_name}', size={size_pt}pt (from: {used})")
    return font_name, size_pt

def apply_run_style(run, font_name, size_pt):
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    rpr = run._element.rPr
    for key in ("w:eastAsia", "w:ascii", "w:hAnsi"):
        rpr.rFonts.set(qn(key), font_name)

def txt_to_docx(input_path: Path, output_path: Path):
    if not input_path.exists():
        print(f"❌ 입력 파일 없음: {input_path}")
        return

    font_name, size_pt = pick_typography()

    lines = input_path.read_text(encoding="utf-8").splitlines()
    doc = Document()

    try:
        normal = doc.styles["Normal"]
        normal.font.name = font_name
        normal.font.size = Pt(size_pt)
        rpr = normal._element.rPr
        for key in ("w:eastAsia", "w:ascii", "w:hAnsi"):
            rpr.rFonts.set(qn(key), font_name)
    except Exception:
        pass

    for line in lines:
        if line.strip() == "":
            doc.add_paragraph("")
            continue
        para = doc.add_paragraph()
        run = para.add_run(line)
        apply_run_style(run, font_name, size_pt)

    doc.save(output_path)
    print(f"✅ '{input_path.name}' → '{output_path.name}' 변환 완료!")

if __name__ == "__main__":
    txt_to_docx(INPUT_TXT, OUTPUT_DOCX)
