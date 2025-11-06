import re

def split_paragraphs(text: str):
    # 빈 줄 기준 단락 나누기
    parts = re.split(r"\n\s*\n", text.strip())
    return [p.strip() for p in parts if p.strip()]
