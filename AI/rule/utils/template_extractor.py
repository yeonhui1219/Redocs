"""
템플릿 추출: 레이아웃 원시 요소 추출 및 정규화
- HWPX/DOCX → JSON 후 구조화된 요소 추출
- 텍스트 정규화 (숫자/일자/URL 마스킹)
- 지문(fingerprint) 생성
"""
import re
import hashlib
import json
from typing import Dict, List, Any, Optional, Tuple
from pathlib import Path
from dataclasses import dataclass, asdict
from datetime import datetime


@dataclass
class LayoutElement:
    """레이아웃 원시 요소"""
    id: str
    type: str  # text, line, box, table, logo, image
    page: int
    bbox: Dict[str, float]  # x, y, width, height (pt 단위)
    bbox_pct: Dict[str, float]  # x_pct, y_pct, width_pct, height_pct (페이지 대비 %)
    text: Optional[str] = None
    text_norm: Optional[str] = None  # 정규화된 텍스트
    font: Optional[Dict[str, Any]] = None  # name, size_pt, bold, color_hex
    style: Optional[Dict[str, Any]] = None  # line_width_pt, color_hex, align, etc.
    z_order: int = 0
    fingerprint: Optional[str] = None  # 해시값
    # Locator 정보 (템플릿 매칭용)
    bookmark: Optional[str] = None  # 책갈피 이름 (TITLE, CONTACT 등)
    style_name: Optional[str] = None  # 문단/문자 스타일명
    para_pr_id: Optional[str] = None  # paraPrIDRef
    char_pr_id: Optional[str] = None  # charPrIDRef


class TemplateExtractor:
    """템플릿 원시 요소 추출기"""
    
    # 텍스트 정규화 패턴 (확장)
    NORMALIZATION_PATTERNS = [
        # 날짜 형식
        (r'\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\s*\([월화수목금토일]\)', '{DATE}'),  # 2025. 11. 11 (화)
        (r'\d{4}-\d{2}-\d{2}', '{DATE}'),  # 날짜
        (r'\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.', '{DATE}'),  # 날짜 (YYYY. M. D.)
        (r'\d{1,2}\s*월\s*\d{1,2}\s*일', '{DATE}'),  # M월 D일
        (r'공보\s*\d{4}-\d{2}-\d{2}\s*호', '공보 {DATE}호'),  # 공보번호
        (r'제\s*\d+\s*호', '제 {NUM}호'),  # 문서번호
        # 시간 형식
        (r'\d{1,2}[:시]\s*\d{1,2}\s*[분]?', '{TIME}'),  # 14:00, 14시 30분
        # 전화/팩스
        (r'0\d{1,2}-\d{3,4}-\d{4}', '{TEL}'),  # 전화
        (r'팩스\s*[:：]?\s*0\d{1,2}-\d{3,4}-\d{4}', '팩스 : {TEL}'),
        # URL/이메일
        (r'https?://[^\s]+', '{URL}'),  # URL
        (r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', '{EMAIL}'),  # 이메일
        # 숫자 (마지막에 배치하여 다른 패턴과 충돌 방지)
        (r'\d+', '{NUM}'),  # 숫자
    ]
    
    # 라벨 정규화 사전 (확장)
    LABEL_NORMALIZATION = {
        r'(자료문의|문의처|홍보담당|언론담당|공보관)\s*[:：]': '문의처 :',
        r'(배포일시|배포일자|일시)\s*[:：]': '배포일시 :',
        r'(담당부서|부서)\s*[:：]': '부서 :',
        r'(담당자)\s*[:：]': '담당자 :',
        r'(연락처|전화)\s*[:：]': '연락처 :',
        r'문의\s*처\s*[:：]': '문의처 :',
        r'공보\s*관\s*[:：]': '공보관 :',
    }
    
    def __init__(self, page_width_pt: float = 595.0, page_height_pt: float = 842.0):
        """
        Args:
            page_width_pt: 페이지 너비 (A4 기본값)
            page_height_pt: 페이지 높이 (A4 기본값)
        """
        self.page_width_pt = page_width_pt
        self.page_height_pt = page_height_pt
    
    def normalize_text(self, text: str) -> str:
        """텍스트 정규화 (변하는 값 마스킹)"""
        if not text:
            return ""
        
        normalized = text.strip()
        
        # 라벨 정규화
        for pattern, replacement in self.LABEL_NORMALIZATION.items():
            normalized = re.sub(pattern, replacement, normalized, flags=re.IGNORECASE)
        
        # 패턴 기반 마스킹
        for pattern, mask in self.NORMALIZATION_PATTERNS:
            normalized = re.sub(pattern, mask, normalized)
        
        return normalized
    
    def calculate_bbox_percentage(self, bbox: Dict[str, float]) -> Dict[str, float]:
        """bbox를 페이지 대비 퍼센트로 변환"""
        return {
            'x_pct': (bbox.get('x', 0) / self.page_width_pt) * 100,
            'y_pct': (bbox.get('y', 0) / self.page_height_pt) * 100,
            'width_pct': (bbox.get('width', 0) / self.page_width_pt) * 100,
            'height_pct': (bbox.get('height', 0) / self.page_height_pt) * 100,
        }
    
    def bin_bbox(self, bbox_pct: Dict[str, float], bin_size: float = 1.5) -> Dict[str, float]:
        """bbox를 버킷으로 반올림 (오차 허용)
        
        Args:
            bbox_pct: 페이지 대비 퍼센트 bbox
            bin_size: 버킷 크기 (기본값 1.5%, 레이아웃 미세 차이 허용)
        """
        return {
            'x_pct': round(bbox_pct['x_pct'] / bin_size) * bin_size,
            'y_pct': round(bbox_pct['y_pct'] / bin_size) * bin_size,
            'width_pct': round(bbox_pct['width_pct'] / bin_size) * bin_size,
            'height_pct': round(bbox_pct['height_pct'] / bin_size) * bin_size,
        }
    
    def generate_fingerprint(self, element: LayoutElement) -> str:
        """지문(fingerprint) 생성 (강화: style/para/char/bookmark 포함, bin 좌표 사용)"""
        # 이미지/로고의 경우: SHA1 해시 + 위치 정보 (bin 좌표 사용)
        if element.type in ['image', 'logo'] and element.text_norm:
            # text_norm에 SHA1 해시가 저장되어 있음
            # 같은 이미지라도 위치가 다르면 다른 템플릿 요소로 간주
            bbox_bin = self.bin_bbox(element.bbox_pct, bin_size=1.5)
            components = [
                element.type,
                element.text_norm,  # SHA1 해시
                str(round(bbox_bin.get('x_pct', 0) / 1.5) * 1.5),
                str(round(bbox_bin.get('y_pct', 0) / 1.5) * 1.5),
                str(round(bbox_bin.get('width_pct', 0) / 1.5) * 1.5),
                str(round(bbox_bin.get('height_pct', 0) / 1.5) * 1.5),
            ]
            fingerprint_str = '|'.join(components)
            return hashlib.md5(fingerprint_str.encode('utf-8')).hexdigest()
        
        # 텍스트 요소: bin 좌표 사용 + style/para/char/bookmark 포함
        bbox_bin = self.bin_bbox(element.bbox_pct, bin_size=1.5)
        components = [
            element.type,
            element.text_norm or "",
            (element.font or {}).get('name', ''),
            str(round((element.font or {}).get('size_pt', 0) * 2) / 2),  # 0.5pt 단위 반올림
            (element.font or {}).get('color_hex', ''),
            element.style_name or '',
            element.para_pr_id or '',
            element.char_pr_id or '',
            element.bookmark or '',
            # 좌표는 bin 값 사용
            str(round(bbox_bin.get('x_pct', 0) / 1.5) * 1.5),
            str(round(bbox_bin.get('y_pct', 0) / 1.5) * 1.5),
        ]
        
        fingerprint_str = '|'.join(components)
        return hashlib.md5(fingerprint_str.encode('utf-8')).hexdigest()
    
    def _extract_text_from_hwpx_run(self, run: Dict[str, Any]) -> str:
        """HWPX run에서 텍스트 추출"""
        text_parts = []
        
        def traverse(obj):
            if isinstance(obj, dict):
                if '#text' in obj:
                    text_parts.append(str(obj['#text']))
                if 'hp:t' in obj:
                    t_val = obj['hp:t']
                    if isinstance(t_val, str):
                        text_parts.append(t_val)
                    elif isinstance(t_val, list):
                        for item in t_val:
                            if isinstance(item, str):
                                text_parts.append(item)
                            elif isinstance(item, dict) and '#text' in item:
                                text_parts.append(str(item['#text']))
                for v in obj.values():
                    traverse(v)
            elif isinstance(obj, list):
                for item in obj:
                    traverse(item)
        
        traverse(run)
        return ' '.join(text_parts).strip()
    
    def _extract_font_from_hwpx(self, para: Dict[str, Any], char_pr_map: Dict[str, Any] = None) -> Dict[str, Any]:
        """HWPX paragraph에서 폰트 정보 추출"""
        font = {
            'name': '',
            'size_pt': 0,
            'bold': False,
            'color_hex': '#000000',
        }
        
        # charPrIDRef에서 폰트 정보 찾기
        char_pr_id = para.get('@charPrIDRef', '')
        if char_pr_id and char_pr_map:
            char_pr = char_pr_map.get(char_pr_id, {})
            if isinstance(char_pr, dict):
                # 폰트 이름
                if 'hp:face' in char_pr:
                    face = char_pr['hp:face']
                    if isinstance(face, dict):
                        font['name'] = face.get('@hangul', '') or face.get('@latin', '') or ''
                # 폰트 크기 (HWPUnit -> pt 변환: 100 HWPUnit = 1pt)
                if 'hp:sz' in char_pr:
                    sz = char_pr['hp:sz']
                    if isinstance(sz, dict):
                        size_hwpunit = int(sz.get('@value', 0))
                        font['size_pt'] = size_hwpunit / 100.0
                # 볼드
                if 'hp:bold' in char_pr:
                    bold = char_pr['hp:bold']
                    if isinstance(bold, dict):
                        font['bold'] = bold.get('@value', '0') == '1'
                # 색상
                if 'hp:color' in char_pr:
                    color = char_pr['hp:color']
                    if isinstance(color, dict):
                        font['color_hex'] = color.get('@value', '#000000')
        
        return font
    
    def _hwpunits_to_pt(self, hwpunits: int) -> float:
        """HWPUnit을 pt로 변환
        참고: 283.46 HWPUnit = 1mm, 1mm = 2.83465 pt
        따라서 1 HWPUnit ≈ 0.01 pt
        """
        if not hwpunits:
            return 0.0
        # HWPUnit -> mm -> pt
        mm = hwpunits / 283.46
        pt = mm * 2.83465
        return pt
    
    def _extract_bbox_from_shape(self, shape: Dict[str, Any]) -> Dict[str, float]:
        """hp:shape에서 bbox 추출"""
        bbox = {'x': 0, 'y': 0, 'width': 0, 'height': 0}
        
        # 위치 정보 추출
        x = shape.get('@x') or shape.get('@left') or 0
        y = shape.get('@y') or shape.get('@top') or 0
        width = shape.get('@width') or 0
        height = shape.get('@height') or 0
        
        try:
            bbox['x'] = self._hwpunits_to_pt(int(x)) if x else 0
            bbox['y'] = self._hwpunits_to_pt(int(y)) if y else 0
            bbox['width'] = self._hwpunits_to_pt(int(width)) if width else 0
            bbox['height'] = self._hwpunits_to_pt(int(height)) if height else 0
        except (ValueError, TypeError):
            pass
        
        return bbox
    
    def _extract_images_from_hwpx(self, json_data: Dict[str, Any], doc_id: str = None) -> List[LayoutElement]:
        """HWPX JSON에서 이미지 요소 추출 (위치 정보 포함)"""
        elements = []
        
        # index.json에서 이미지 정보 가져오기
        index = json_data.get('index', {})
        images_list = index.get('images', [])
        
        if not images_list:
            return elements
        
        # 이미지 정보를 딕셔너리로 변환 (SHA1 -> 이미지 정보)
        images_by_sha1 = {}
        for img_info in images_list:
            sha1_hash = img_info.get('sha1', '')
            if sha1_hash:
                images_by_sha1[sha1_hash] = img_info
        
        # 페이지 크기 가져오기 (기본값 A4)
        page_width_pt = self.page_width_pt
        page_height_pt = self.page_height_pt
        
        # HWPX sections에서 이미지 찾기
        def find_images_in_obj(obj, collector, depth=0, section_idx=1):
            if depth > 15:
                return
            
            if isinstance(obj, dict):
                # hp:picture 찾기 (inline)
                if 'hp:picture' in obj:
                    pic = obj.get('hp:picture')
                    if isinstance(pic, dict):
                        bin_ref = pic.get('@binItemRef') or pic.get('@ref', '')
                        if bin_ref:
                            for sha1_hash, img_info in images_by_sha1.items():
                                zip_path = img_info.get('zip_path', '')
                                if bin_ref in zip_path or zip_path.endswith(bin_ref):
                                    # 위치 정보 추출 (hp:shape에서)
                                    bbox = {'x': 0, 'y': 0, 'width': 0, 'height': 0}
                                    if 'hp:shape' in pic:
                                        shape = pic.get('hp:shape')
                                        if isinstance(shape, dict):
                                            bbox = self._extract_bbox_from_shape(shape)
                                    
                                    # 크기 정보가 있으면 사용
                                    width_hwp = pic.get('@width') or (shape.get('@width') if isinstance(shape, dict) else None)
                                    height_hwp = pic.get('@height') or (shape.get('@height') if isinstance(shape, dict) else None)
                                    if width_hwp and not bbox['width']:
                                        bbox['width'] = self._hwpunits_to_pt(int(width_hwp))
                                    if height_hwp and not bbox['height']:
                                        bbox['height'] = self._hwpunits_to_pt(int(height_hwp))
                                    
                                    bbox_pct = self.calculate_bbox_percentage(bbox)
                                    bbox_bin = self.bin_bbox(bbox_pct, bin_size=1.5)
                                    
                                    # 상단 20%에 있으면 logo로 강제 캐스팅
                                    elem_type = 'logo' if (section_idx == 1 and bbox_bin.get('y_pct', 0) < 20) else 'image'
                                    
                                    element = LayoutElement(
                                        id=f"{doc_id}_img_{sha1_hash[:8]}" if doc_id else f"img_{sha1_hash[:8]}",
                                        type=elem_type,
                                        page=section_idx,
                                        bbox=bbox,
                                        bbox_pct=bbox_bin,
                                        text=None,
                                        text_norm=sha1_hash,  # SHA1 해시를 text_norm에 저장
                                        font=None,
                                        style=None,
                                        z_order=0,
                                    )
                                    
                                    element.fingerprint = self.generate_fingerprint(element)
                                    collector.append(element)
                                    break
                
                # hp:ctrl (anchored control) 찾기
                if 'hp:ctrl' in obj:
                    ctrl = obj.get('hp:ctrl')
                    if isinstance(ctrl, dict):
                        # hp:shape에서 위치 정보 추출
                        shape = ctrl.get('hp:shape')
                        if isinstance(shape, dict):
                            bbox = self._extract_bbox_from_shape(shape)
                            bbox_pct = self.calculate_bbox_percentage(bbox)
                            bbox_bin = self.bin_bbox(bbox_pct)
                            
                            # hp:picture 찾기
                            pic = ctrl.get('hp:picture')
                            if isinstance(pic, dict):
                                bin_ref = pic.get('@binItemRef') or pic.get('@ref', '')
                                if bin_ref:
                                    for sha1_hash, img_info in images_by_sha1.items():
                                        zip_path = img_info.get('zip_path', '')
                                        if bin_ref in zip_path or zip_path.endswith(bin_ref):
                                            # 크기 정보 보정
                                            width_hwp = shape.get('@width') or pic.get('@width')
                                            height_hwp = shape.get('@height') or pic.get('@height')
                                            if width_hwp and not bbox['width']:
                                                bbox['width'] = self._hwpunits_to_pt(int(width_hwp))
                                            if height_hwp and not bbox['height']:
                                                bbox['height'] = self._hwpunits_to_pt(int(height_hwp))
                                            
                                            bbox_pct = self.calculate_bbox_percentage(bbox)
                                            bbox_bin = self.bin_bbox(bbox_pct, bin_size=1.5)
                                            
                                            # 상단 20%에 있으면 logo로 강제 캐스팅
                                            elem_type = 'logo' if (section_idx == 1 and bbox_bin.get('y_pct', 0) < 20) else 'image'
                                            
                                            element = LayoutElement(
                                                id=f"{doc_id}_img_{sha1_hash[:8]}" if doc_id else f"img_{sha1_hash[:8]}",
                                                type=elem_type,
                                                page=section_idx,
                                                bbox=bbox,
                                                bbox_pct=bbox_bin,
                                                text=None,
                                                text_norm=sha1_hash,
                                                font=None,
                                                style=None,
                                                z_order=0,
                                            )
                                            
                                            element.fingerprint = self.generate_fingerprint(element)
                                            collector.append(element)
                                            break
                
                # 재귀 탐색
                for v in obj.values():
                    find_images_in_obj(v, collector, depth + 1, section_idx)
            elif isinstance(obj, list):
                for item in obj:
                    find_images_in_obj(item, collector, depth + 1, section_idx)
        
        # sections에서 이미지 찾기
        sections = json_data.get('sections', [])
        for section_idx, section in enumerate(sections, start=1):
            content = section.get('content', {})
            if content:
                find_images_in_obj(content, elements, section_idx=section_idx)
        
        return elements
    
    def _extract_tables_from_hwpx(self, json_data: Dict[str, Any], doc_id: str = None) -> List[LayoutElement]:
        """HWPX JSON에서 표 요소 추출 (문의처/메타 영역)
        
        Args:
            json_data: HWPX JSON 데이터
            doc_id: 문서 ID
            
        Returns:
            LayoutElement 리스트 (type='table')
        """
        elements = []
        sections = json_data.get('sections', [])
        
        for section_idx, section in enumerate(sections, start=1):
            content = section.get('content', {})
            if not content:
                continue
            
            hs_sec = content.get('hs:sec', {})
            if not hs_sec:
                continue
            
            # hp:tbl 찾기
            tbls = hs_sec.get('hp:tbl', [])
            if not isinstance(tbls, list):
                if isinstance(tbls, dict):
                    tbls = [tbls]
                else:
                    continue
            
            for tbl_idx, tbl in enumerate(tbls):
                if not isinstance(tbl, dict):
                    continue
                
                # 셀 텍스트 합치기
                rows = tbl.get('hp:tr', [])
                if not isinstance(rows, list):
                    if isinstance(rows, dict):
                        rows = [rows]
                    else:
                        continue
                
                cells_text = []
                for r in rows:
                    if not isinstance(r, dict):
                        continue
                    
                    tcs = r.get('hp:tc', [])
                    if not isinstance(tcs, list):
                        if isinstance(tcs, dict):
                            tcs = [tcs]
                        else:
                            continue
                    
                    line = []
                    for c in tcs:
                        if not isinstance(c, dict):
                            continue
                        
                        cell_ps = c.get('hp:p', [])
                        if not isinstance(cell_ps, list):
                            if isinstance(cell_ps, dict):
                                cell_ps = [cell_ps]
                            else:
                                continue
                        
                        txt = []
                        for p in cell_ps:
                            if not isinstance(p, dict):
                                continue
                            
                            runs = p.get('hp:run', [])
                            if not isinstance(runs, list):
                                if isinstance(runs, dict):
                                    runs = [runs]
                                else:
                                    continue
                            
                            for run in runs:
                                if isinstance(run, dict):
                                    run_text = self._extract_text_from_hwpx_run(run)
                                    if run_text:
                                        txt.append(run_text)
                        
                        line.append(' '.join([t for t in txt if t]).strip())
                    
                    cells_text.append(' | '.join(line))
                
                text = '\n'.join(cells_text)
                if not text:
                    continue
                
                # 텍스트 정규화
                text_norm = self.normalize_text(text)
                
                # 표는 보통 상단 또는 하단에 위치 (근사치)
                # 문의처/메타 영역은 보통 상단 20-30% 또는 하단 80-90%
                y_slot = 25 if section_idx == 1 else 85  # 첫 페이지는 상단, 나머지는 하단
                
                bbox = {'x': 0, 'y': 0, 'width': 0, 'height': 0}
                bbox_pct = {
                    'x_pct': 0,
                    'y_pct': y_slot,
                    'width_pct': 0,
                    'height_pct': 0,
                }
                bbox_bin = self.bin_bbox(bbox_pct, bin_size=1.5)
                
                element = LayoutElement(
                    id=f"{doc_id}_s{section_idx}_tbl{tbl_idx}" if doc_id else f"s{section_idx}_tbl{tbl_idx}",
                    type='table',
                    page=section_idx,
                    bbox=bbox,
                    bbox_pct=bbox_bin,
                    text=text,
                    text_norm=text_norm,
                    font=None,
                    z_order=0,
                )
                
                element.fingerprint = self.generate_fingerprint(element)
                elements.append(element)
        
        return elements
    
    def _extract_bookmark_from_run(self, run: Dict[str, Any]) -> Optional[str]:
        """run에서 bookmark(책갈피) 추출"""
        # hp:fieldStart 또는 hp:fieldEnd에서 bookmark 찾기
        if 'hp:fieldStart' in run:
            field_start = run.get('hp:fieldStart')
            if isinstance(field_start, dict):
                # hp:name 또는 @name에서 bookmark 이름 추출
                name = field_start.get('hp:name') or field_start.get('@name')
                if name:
                    return str(name)
        
        if 'hp:fieldEnd' in run:
            field_end = run.get('hp:fieldEnd')
            if isinstance(field_end, dict):
                name = field_end.get('hp:name') or field_end.get('@name')
                if name:
                    return str(name)
        
        return None
    
    def _extract_style_name_from_para(self, para: Dict[str, Any]) -> Optional[str]:
        """paragraph에서 스타일명 추출"""
        # @styleIDRef 또는 @paraPrIDRef에서 스타일 ID 추출
        style_id = para.get('@styleIDRef') or para.get('@paraPrIDRef')
        return str(style_id) if style_id else None
    
    def _build_hwpx_style_maps(self, json_data: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """HWPX JSON에서 paraPr/charPr 맵 빌드
        
        Returns:
            (para_pr_map, char_pr_map) 튜플
        """
        para_pr_map = {}
        char_pr_map = {}
        
        # index.json에서 paraPr/charPr 찾기
        index = json_data.get('index', {})
        
        # paraPr 맵 구축
        para_pr_list = index.get('paraPr', [])
        if not isinstance(para_pr_list, list):
            if isinstance(para_pr_list, dict):
                para_pr_list = [para_pr_list]
            else:
                para_pr_list = []
        
        for item in para_pr_list:
            if isinstance(item, dict):
                pid = item.get('@id') or item.get('id')
                if pid:
                    para_pr_map[str(pid)] = item
        
        # charPr 맵 구축
        char_pr_list = index.get('charPr', [])
        if not isinstance(char_pr_list, list):
            if isinstance(char_pr_list, dict):
                char_pr_list = [char_pr_list]
            else:
                char_pr_list = []
        
        for item in char_pr_list:
            if isinstance(item, dict):
                cid = item.get('@id') or item.get('id')
                if cid:
                    char_pr_map[str(cid)] = item
        
        return para_pr_map, char_pr_map
    
    def _extract_hwpx_sections(self, sections: List[Dict[str, Any]], doc_id: str = None, 
                               para_pr_map: Dict[str, Any] = None, char_pr_map: Dict[str, Any] = None) -> List[LayoutElement]:
        """HWPX sections에서 레이아웃 요소 추출 (locator 정보 포함, 폰트/스타일 맵 주입, bbox 근사치 적용)
        
        Args:
            sections: HWPX sections 리스트
            doc_id: 문서 ID
            para_pr_map: paraPr 맵 (스타일 정보)
            char_pr_map: charPr 맵 (폰트 정보)
        """
        elements = []
        
        for section_idx, section in enumerate(sections, start=1):
            content = section.get('content', {})
            if not content:
                continue
            
            # hs:sec 구조에서 hp:p 찾기
            hs_sec = content.get('hs:sec', {})
            if not hs_sec:
                continue
            
            # hp:p 배열 찾기
            hp_p_list = hs_sec.get('hp:p', [])
            if not isinstance(hp_p_list, list):
                if isinstance(hp_p_list, dict):
                    hp_p_list = [hp_p_list]
                else:
                    continue
            
            # 페이지 정보 추출 (첫 번째 paragraph의 secPr에서)
            page_width_pt = self.page_width_pt
            page_height_pt = self.page_height_pt
            
            for para_idx, para in enumerate(hp_p_list):
                if not isinstance(para, dict):
                    continue
                
                # 스타일명 추출
                style_name = self._extract_style_name_from_para(para)
                para_pr_id = para.get('@paraPrIDRef')
                
                # 텍스트 추출
                text_parts = []
                runs = para.get('hp:run', [])
                bookmark = None
                char_pr_id = None
                
                if not isinstance(runs, list):
                    if isinstance(runs, dict):
                        runs = [runs]
                    else:
                        continue
                
                for run in runs:
                    if not isinstance(run, dict):
                        continue
                    
                    # bookmark 추출 (우선순위 높음)
                    if not bookmark:
                        bookmark = self._extract_bookmark_from_run(run)
                    
                    # charPrIDRef 추출
                    if not char_pr_id:
                        char_pr_id = run.get('@charPrIDRef')
                    
                    run_text = self._extract_text_from_hwpx_run(run)
                    if run_text:
                        text_parts.append(run_text)
                
                text = ' '.join(text_parts).strip()
                if not text:
                    continue
                
                # 폰트 정보 추출 (charPr 맵 사용)
                font = self._extract_font_from_hwpx({'@charPrIDRef': char_pr_id}, char_pr_map) if char_pr_map else {
                    'name': '',
                    'size_pt': 11.0,  # 기본값
                    'bold': False,
                    'color_hex': '#000000',
                }
                
                # 텍스트 정규화
                text_norm = self.normalize_text(text)
                
                # bbox 근사치: 페이지 상대 슬롯 사용
                # 문단 순서 + 스타일로 대략의 y 슬롯 추정
                # TOP 15%, HEADER BAND, BODY, FOOTER 10%
                if para_idx < 5:
                    y_slot = 10  # 상단 (TOP 15%)
                elif para_idx < 50:
                    y_slot = 50  # 본문 (BODY)
                else:
                    y_slot = 90  # 하단 (FOOTER 10%)
                
                # 폰트 크기와 볼드로 제목/본문 구분 보정
                if font.get('size_pt', 11.0) >= 14.0 or font.get('bold', False):
                    y_slot = max(5, y_slot - 5)  # 제목은 더 위쪽
                
                bbox = {
                    'x': 0,
                    'y': 0,
                    'width': 0,
                    'height': 0,
                }
                bbox_pct = {
                    'x_pct': 0,
                    'y_pct': y_slot,  # 근사치 적용
                    'width_pct': 0,
                    'height_pct': 0,
                }
                # bin 적용
                bbox_bin = self.bin_bbox(bbox_pct, bin_size=1.5)
                
                element = LayoutElement(
                    id=f"{doc_id}_s{section_idx}_p{para_idx}" if doc_id else f"s{section_idx}_p{para_idx}",
                    type='text',
                    page=section_idx,
                    bbox=bbox,
                    bbox_pct=bbox_bin,  # bin 적용된 값 사용
                    text=text,
                    text_norm=text_norm,
                    font=font,
                    z_order=0,
                    bookmark=bookmark,
                    style_name=style_name,
                    para_pr_id=para_pr_id,
                    char_pr_id=char_pr_id,
                )
                
                element.fingerprint = self.generate_fingerprint(element)
                elements.append(element)
        
        return elements
    
    def extract_from_json(self, json_data: Dict[str, Any], doc_id: str = None) -> List[LayoutElement]:
        """
        JSON 데이터에서 레이아웃 요소 추출
        
        Args:
            json_data: HWPX/DOCX 변환된 JSON 데이터
            doc_id: 문서 ID
            
        Returns:
            LayoutElement 리스트
        """
        elements = []
        
        # 페이지 정보 추출
        pages = json_data.get('pages', [])
        sections = json_data.get('sections', [])
        
        # HWPX 구조인지 확인 (sections에 hs:sec가 있는지)
        is_hwpx = False
        if sections:
            for section in sections:
                content = section.get('content', {})
                if content.get('hs:sec'):
                    is_hwpx = True
                    break
        
        if is_hwpx:
            # HWPX 구조 처리
            # 1. 스타일 맵 빌드
            para_pr_map, char_pr_map = self._build_hwpx_style_maps(json_data)
            
            # 2. 요소 추출
            text_elements = self._extract_hwpx_sections(sections, doc_id, para_pr_map, char_pr_map)
            image_elements = self._extract_images_from_hwpx(json_data, doc_id)
            table_elements = self._extract_tables_from_hwpx(json_data, doc_id)
            
            return text_elements + image_elements + table_elements
        
        # DOCX 또는 표준 구조 처리
        if not pages and sections:
            pages = [{'content': sections}]
        
        for page_idx, page in enumerate(pages, start=1):
            page_content = page.get('content', {})
            
            # 텍스트 요소 추출
            paragraphs = page_content.get('paragraphs', [])
            for para in paragraphs:
                text = para.get('text', '').strip()
                if not text:
                    continue
                
                # bbox 추출
                bbox = para.get('bbox', {})
                if not bbox:
                    continue
                
                bbox_pct = self.calculate_bbox_percentage(bbox)
                bbox_bin = self.bin_bbox(bbox_pct)
                
                # 폰트 정보
                font_info = para.get('font', {})
                font = {
                    'name': font_info.get('name', ''),
                    'size_pt': font_info.get('size_pt', 0),
                    'bold': font_info.get('bold', False),
                    'color_hex': font_info.get('color', '#000000'),
                }
                
                # 텍스트 정규화
                text_norm = self.normalize_text(text)
                
                element = LayoutElement(
                    id=f"{doc_id}_p{page_idx}_text_{len(elements)}" if doc_id else f"p{page_idx}_text_{len(elements)}",
                    type='text',
                    page=page_idx,
                    bbox=bbox,
                    bbox_pct=bbox_bin,
                    text=text,
                    text_norm=text_norm,
                    font=font,
                    z_order=para.get('z_order', 0),
                )
                
                element.fingerprint = self.generate_fingerprint(element)
                elements.append(element)
            
            # 선 요소 추출
            lines = page_content.get('lines', [])
            for line in lines:
                bbox = line.get('bbox', {})
                if not bbox:
                    continue
                
                bbox_pct = self.calculate_bbox_percentage(bbox)
                bbox_bin = self.bin_bbox(bbox_pct)
                
                style = {
                    'line_width_pt': line.get('width_pt', 1.0),
                    'color_hex': line.get('color', '#000000'),
                    'length_pct': bbox_bin['width_pct'] if line.get('horizontal', True) else bbox_bin['height_pct'],
                }
                
                element = LayoutElement(
                    id=f"{doc_id}_p{page_idx}_line_{len(elements)}" if doc_id else f"p{page_idx}_line_{len(elements)}",
                    type='line',
                    page=page_idx,
                    bbox=bbox,
                    bbox_pct=bbox_bin,
                    style=style,
                    z_order=line.get('z_order', 0),
                )
                
                element.fingerprint = self.generate_fingerprint(element)
                elements.append(element)
            
            # 박스/상자 요소 추출
            boxes = page_content.get('boxes', [])
            for box in boxes:
                bbox = box.get('bbox', {})
                if not bbox:
                    continue
                
                bbox_pct = self.calculate_bbox_percentage(bbox)
                bbox_bin = self.bin_bbox(bbox_pct)
                
                style = {
                    'fill_color_hex': box.get('fill_color', ''),
                    'stroke_color_hex': box.get('stroke_color', '#000000'),
                    'stroke_width_pt': box.get('stroke_width_pt', 0),
                }
                
                element = LayoutElement(
                    id=f"{doc_id}_p{page_idx}_box_{len(elements)}" if doc_id else f"p{page_idx}_box_{len(elements)}",
                    type='box',
                    page=page_idx,
                    bbox=bbox,
                    bbox_pct=bbox_bin,
                    style=style,
                    z_order=box.get('z_order', 0),
                )
                
                element.fingerprint = self.generate_fingerprint(element)
                elements.append(element)
        
        return elements
    
    def extract_from_file(self, json_path: str) -> List[LayoutElement]:
        """JSON 파일에서 요소 추출"""
        with open(json_path, 'r', encoding='utf-8') as f:
            json_data = json.load(f)
        
        doc_id = Path(json_path).stem
        return self.extract_from_json(json_data, doc_id=doc_id)


def extract_layout_primitives(json_data: Dict[str, Any], doc_id: str = None) -> List[Dict[str, Any]]:
    """
    레이아웃 원시 요소 추출 (외부 인터페이스)
    
    Returns:
        LayoutElement를 dict로 변환한 리스트
    """
    extractor = TemplateExtractor()
    elements = extractor.extract_from_json(json_data, doc_id)
    return [asdict(elem) for elem in elements]

