# -*- coding: utf-8 -*-
from io import BytesIO
from typing import Dict, Any
from docx import Document
from docx.shared import Pt

def apply_plan_to_docx(input_docx: bytes, plan: Dict[str, Any]) -> bytes:
    doc = Document(BytesIO(input_docx))
    for op in plan.get("ops", []):
        action = op.get("action"); target = op.get("target",""); value = op.get("value")
        if action == "set_font":
            _set_font(doc, target, value)
        elif action == "set_font_size":
            _set_font_size(doc, target, value)
        elif action == "set_line_spacing":
            _set_line_spacing(doc, target, value)
    bio = BytesIO(); doc.save(bio); bio.seek(0)
    return bio.getvalue()

def _iter_paragraphs(doc):
    for i, p in enumerate(doc.paragraphs):
        yield i, p

def _match_target_paragraph(target: str, i: int) -> bool:
    if target == "paragraph[*]": return True
    if target.startswith("paragraph[") and target.endswith("]"):
        n = target[len("paragraph["):-1]
        return n.isdigit() and int(n) == i
    return False

def _set_font(doc, target: str, font_name: str):
    if not font_name: return
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        for r in p.runs: r.font.name = font_name

def _set_font_size(doc, target: str, size_pt: int):
    if not size_pt: return
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        for r in p.runs: r.font.size = Pt(size_pt)

def _set_line_spacing(doc, target: str, percent: int):
    if not percent: return
    for i, p in _iter_paragraphs(doc):
        if not _match_target_paragraph(target, i): continue
        p.paragraph_format.line_spacing = percent / 100.0
