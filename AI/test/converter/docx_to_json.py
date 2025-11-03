"""
DOCX → JSON 변환기
- DOCX(zip)에서 document.xml, styles.xml, fontTable.xml, header/footer, media 참조를 파싱
- 문단/런 텍스트, 기본 문단 서식, 런 폰트(eastAsia/ascii/hAnsi), 헤더/푸터, 이미지 참조를 수집
- analyzer.rule_extractor가 소비할 수 있도록 간단화된 JSON 구조로 출력
"""
from __future__ import annotations

import zipfile
import json
from pathlib import Path
from typing import Any, Dict, List, Optional
import xml.etree.ElementTree as ET


W_NS = {
    'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    'wp': 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing',
}


def _read_xml(zf: zipfile.ZipFile, path: str) -> Optional[ET.Element]:
    try:
        with zf.open(path) as f:
            data = f.read()
        return ET.fromstring(data)
    except KeyError:
        return None


def _text_of(elem: ET.Element) -> str:
    # 모든 w:t를 이어붙임
    parts: List[str] = []
    for t in elem.findall('.//w:t', W_NS):
        if t.text:
            parts.append(t.text)
    return ''.join(parts)


def _extract_paragraphs(doc_root: ET.Element, styles_map: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    paras: List[Dict[str, Any]] = []
    for p in doc_root.findall('.//w:body/w:p', W_NS):
        p_obj: Dict[str, Any] = {'runs': []}

        # 문단 스타일
        pPr = p.find('w:pPr', W_NS)
        if pPr is not None:
            pStyle = pPr.find('w:pStyle', W_NS)
            if pStyle is not None and pStyle.get(f'{{{W_NS["w"]}}}val'):
                p_style_id = pStyle.get(f'{{{W_NS["w"]}}}val')
                p_obj['pStyle'] = p_style_id
                if p_style_id in styles_map:
                    p_obj['pStyleDef'] = styles_map[p_style_id]

            # 정렬/간격/들여쓰기
            jc = pPr.find('w:jc', W_NS)
            if jc is not None and jc.get(f'{{{W_NS["w"]}}}val'):
                p_obj.setdefault('para', {})['align'] = jc.get(f'{{{W_NS["w"]}}}val').upper()
            spacing = pPr.find('w:spacing', W_NS)
            if spacing is not None:
                para = p_obj.setdefault('para', {})
                if spacing.get(f'{{{W_NS["w"]}}}before'):
                    para['spacing_before'] = int(spacing.get(f'{{{W_NS["w"]}}}before')) / 20
                if spacing.get(f'{{{W_NS["w"]}}}after'):
                    para['spacing_after'] = int(spacing.get(f'{{{W_NS["w"]}}}after')) / 20
            ind = pPr.find('w:ind', W_NS)
            if ind is not None and ind.get(f'{{{W_NS["w"]}}}left'):
                p_obj.setdefault('para', {})['indent'] = int(ind.get(f'{{{W_NS["w"]}}}left')) / 20

        # 런 수집
        for r in p.findall('w:r', W_NS):
            r_text = _text_of(r)
            if r_text == '':
                continue
            r_obj: Dict[str, Any] = {'text': r_text}
            rPr = r.find('w:rPr', W_NS)
            if rPr is not None:
                # 크기(half-point)
                sz = rPr.find('w:sz', W_NS)
                if sz is not None and sz.get(f'{{{W_NS["w"]}}}val'):
                    try:
                        r_obj.setdefault('font', {})['size'] = int(sz.get(f'{{{W_NS["w"]}}}val')) / 2
                    except Exception:
                        pass
                # 굵기
                if rPr.find('w:b', W_NS) is not None:
                    r_obj.setdefault('font', {})['bold'] = True
                # 폰트명(eastAsia/ascii/hAnsi 우선순위)
                rFonts = rPr.find('w:rFonts', W_NS)
                if rFonts is not None:
                    east = rFonts.get(f'{{{W_NS["w"]}}}eastAsia')
                    ascii_ = rFonts.get(f'{{{W_NS["w"]}}}ascii')
                    hAnsi = rFonts.get(f'{{{W_NS["w"]}}}hAnsi')
                    name = east or ascii_ or hAnsi
                    if name:
                        r_obj.setdefault('font', {})['name'] = name
            
            # 스타일 상속 처리: run에 폰트명이 없으면 상위 스타일에서 상속
            if 'font' not in r_obj or 'name' not in r_obj.get('font', {}):
                # 1단계: 문단 스타일(pStyleDef)에서 상속
                if 'pStyleDef' in p_obj and 'font' in p_obj['pStyleDef']:
                    if 'name' in p_obj['pStyleDef']['font']:
                        r_obj.setdefault('font', {})['name'] = p_obj['pStyleDef']['font']['name']
                
                # 2단계: 문단 스타일에도 없으면 Normal 스타일(styles.a)에서 상속
                elif 'a' in styles_map and 'font' in styles_map['a']:
                    if 'name' in styles_map['a']['font']:
                        r_obj.setdefault('font', {})['name'] = styles_map['a']['font']['name']
            
            # 폰트 크기도 상속 (없으면)
            if 'font' in r_obj and 'size' not in r_obj['font']:
                if 'pStyleDef' in p_obj and 'font' in p_obj['pStyleDef']:
                    if 'size' in p_obj['pStyleDef']['font']:
                        r_obj['font']['size'] = p_obj['pStyleDef']['font']['size']
                elif 'a' in styles_map and 'font' in styles_map['a']:
                    if 'size' in styles_map['a']['font']:
                        r_obj.setdefault('font', {})['size'] = styles_map['a']['font']['size']
            
            p_obj['runs'].append(r_obj)

        # 문단 전체 텍스트 캐시
        p_obj['text'] = ''.join(run.get('text', '') for run in p_obj['runs'])
        paras.append(p_obj)
    return paras


def _extract_styles(styles_root: Optional[ET.Element]) -> Dict[str, Dict[str, Any]]:
    styles: Dict[str, Dict[str, Any]] = {}
    if styles_root is None:
        return styles
    for st in styles_root.findall('.//w:style', W_NS):
        st_id = st.get(f'{{{W_NS["w"]}}}styleId')
        if not st_id:
            continue
        st_obj: Dict[str, Any] = {}
        name_el = st.find('w:name', W_NS)
        if name_el is not None and name_el.get(f'{{{W_NS["w"]}}}val'):
            st_obj['name'] = name_el.get(f'{{{W_NS["w"]}}}val')
        rPr = st.find('w:rPr', W_NS)
        if rPr is not None:
            rFonts = rPr.find('w:rFonts', W_NS)
            if rFonts is not None:
                east = rFonts.get(f'{{{W_NS["w"]}}}eastAsia')
                ascii_ = rFonts.get(f'{{{W_NS["w"]}}}ascii')
                hAnsi = rFonts.get(f'{{{W_NS["w"]}}}hAnsi')
                name = east or ascii_ or hAnsi
                if name:
                    st_obj.setdefault('font', {})['name'] = name
            sz = rPr.find('w:sz', W_NS)
            if sz is not None and sz.get(f'{{{W_NS["w"]}}}val'):
                try:
                    st_obj.setdefault('font', {})['size'] = int(sz.get(f'{{{W_NS["w"]}}}val')) / 2
                except Exception:
                    pass
            if rPr.find('w:b', W_NS) is not None:
                st_obj.setdefault('font', {})['bold'] = True
        styles[st_id] = st_obj
    return styles


def _extract_headers_footers(zf: zipfile.ZipFile) -> Dict[str, Any]:
    out: Dict[str, Any] = {'headers': [], 'footers': []}
    for name in list(zf.namelist()):
        if name.startswith('word/header') and name.endswith('.xml'):
            root = _read_xml(zf, name)
            if root is not None:
                out['headers'].append({'path': name, 'text': _text_of(root)})
        if name.startswith('word/footer') and name.endswith('.xml'):
            root = _read_xml(zf, name)
            if root is not None:
                out['footers'].append({'path': name, 'text': _text_of(root)})
    return out


def _extract_images(doc_root: Optional[ET.Element]) -> List[Dict[str, Any]]:
    imgs: List[Dict[str, Any]] = []
    if doc_root is None:
        return imgs
    # w:drawing → a:blip r:embed
    for blip in doc_root.findall('.//a:blip', W_NS):
        rId = blip.get(f'{{{W_NS["r"]}}}embed')
        if rId:
            imgs.append({'rel_id': rId})
    return imgs


def docx_to_json(docx_path: str, json_path: Optional[str] = None) -> str:
    docx_path = str(docx_path)
    if json_path is None:
        json_path = str(Path(docx_path).with_suffix('.json'))

    result: Dict[str, Any] = {
        'metadata': {
            'original_filename': Path(docx_path).name,
        },
        'sections': [],  # analyzer가 기대하는 루트 키와 호환되게 유지
        'styles': {},
        'fonts': {},
        '_docx': {
            'headers': [],
            'footers': [],
            'images': [],
        }
    }

    with zipfile.ZipFile(docx_path, 'r') as zf:
        doc_root = _read_xml(zf, 'word/document.xml')
        styles_root = _read_xml(zf, 'word/styles.xml')
        _ = _read_xml(zf, 'word/fontTable.xml')  # 필요 시 확장

        styles_map = _extract_styles(styles_root)
        result['styles'] = styles_map

        if doc_root is not None:
            paras = _extract_paragraphs(doc_root, styles_map)
            # 단일 섹션으로 래핑 (HWPX JSON과의 호환 목적)
            result['sections'].append({'content': {'paragraphs': paras}})

            # 이미지(관계 rId만 수집; 실제 media 매핑은 확장 시 구현)
            result['_docx']['images'] = _extract_images(doc_root)

        # 헤더/푸터 텍스트 수집
        hf = _extract_headers_footers(zf)
        result['_docx'].update(hf)

    # 저장
    Path(json_path).parent.mkdir(parents=True, exist_ok=True)
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return json_path


def convert_docx_to_json(docx_path: str, out_dir: str) -> Dict[str, Any]:
    out_dir = str(out_dir)
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    json_out = str(Path(out_dir) / 'docx_flattened.json')
    saved = docx_to_json(docx_path, json_out)
    return {'flattened': saved}


if __name__ == '__main__':
    import sys
    if len(sys.argv) < 3:
        print('사용법: python -m converter.docx_to_json <input.docx> <output_dir>')
        sys.exit(1)
    docx = sys.argv[1]
    out = sys.argv[2]
    outp = convert_docx_to_json(docx, out)
    print(f"[DOCX 변환 완료] {outp['flattened']}")


