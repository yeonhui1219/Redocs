"""JSON에서 서식 규칙 추출"""
import re
from typing import Dict, Any
from analyzer.rules import (
    DocumentRules, FontRule, SpacingRule, IndentationRule, DateFormatRule, PunctuationRule,
    LayoutRule, StyleRule, HeadingStyle, NumberFormatRule, ReplacementRule
)
from config import DATE_PATTERNS


def extract_rules(json_data: Dict[str, Any]) -> DocumentRules:
    """
    JSON 데이터에서 서식 규칙 추출
    
    Args:
        json_data: HWPX에서 변환된 JSON 데이터
        
    Returns:
        추출된 규칙 객체
    """
    # 폰트 규칙 추출
    font_rule = extract_font_rule(json_data)
    
    # 띄어쓰기 규칙 추출
    spacing_rule = extract_spacing_rule(json_data)
    
    # 들여쓰기 규칙 추출
    indentation_rule = extract_indentation_rule(json_data)
    
    # 날짜 형식 추출
    date_format_rule = extract_date_format_rule(json_data)
    
    # 문장부호 규칙 추출
    punctuation_rule = extract_punctuation_rule(json_data)
    
    # 레이아웃 규칙 추출
    layout_rule = extract_layout_rule(json_data)
    
    # 스타일 규칙 추출
    style_rule = extract_style_rule(json_data)
    
    # 숫자 포맷 규칙 추출
    number_format_rule = extract_number_format_rule(json_data)
    
    # 치환 규칙 추출
    replacement_rule = extract_replacement_rule(json_data)
    
    doc_rules = DocumentRules(
        font=font_rule,
        spacing=spacing_rule,
        indentation=indentation_rule,
        date_format=date_format_rule,
        punctuation=punctuation_rule,
        layout=layout_rule,
        styles=style_rule,
        number_format=number_format_rule,
        replacements=replacement_rule
    )

    # 확장: 다폰트/이미지 규칙 추출
    fonts_by_style, fonts_by_script, fonts_by_region = extract_multi_font_rules(json_data)
    images_rules = extract_image_rules(json_data)

    if fonts_by_style:
        doc_rules.fonts_by_style = fonts_by_style
    if fonts_by_script:
        doc_rules.fonts_by_script = fonts_by_script
    if fonts_by_region:
        doc_rules.fonts_by_region = fonts_by_region
    if images_rules:
        doc_rules.images = images_rules

    return doc_rules


def extract_font_rule(json_data: Dict[str, Any]) -> FontRule:
    """폰트 정보 추출(보강): DocInfo/Styles/charPr에서 실제 폰트명 추정"""
    default_name = "Malgun Gothic"
    default_size = 11
    bold = False
    italic = False
    underline = False

    # 1) DocInfo/Fonts 테이블에서 fontRef(id)->name 매핑 수집
    font_ref_map = {}

    def collect_font_table(obj, depth=0):
        if depth > 12:
            return
        if isinstance(obj, dict):
            # 다양한 네임스페이스 대응: fontfaces/fonts/font
            for key in [
                'hh:fontfaces', 'fontfaces', 'Fonts', 'hh:fonts', 'fonts'
            ]:
                if key in obj:
                    table = obj[key]
                    items = []
                    if isinstance(table, dict):
                        # 흔한 구조: {'hh:font': [ {...}, {...} ]}
                        for k2 in ['hh:font', 'font', 'hh:face', 'face']:
                            if k2 in table:
                                val = table[k2]
                                if isinstance(val, list):
                                    items.extend(val)
                                elif isinstance(val, dict):
                                    items.append(val)
                    elif isinstance(table, list):
                        items.extend(table)
                    for it in items:
                        if isinstance(it, dict):
                            fid = it.get('@id') or it.get('@faceid') or it.get('@faceID')
                            fname = it.get('@name') or it.get('@face')
                            if fid and fname:
                                font_ref_map[fid] = fname
            for v in obj.values():
                collect_font_table(v, depth + 1)
        elif isinstance(obj, list):
            for it in obj:
                collect_font_table(it, depth + 1)

    merged = json_data.get('_merged', {})
    if merged:
        for k, v in merged.items():
            # DocInfo.xml / Styles.xml에서 우선 탐색
            if 'DocInfo' in k or 'Styles' in k or 'header.xml' in k:
                collect_font_table(v)

    # 2) 폰트 참조와 크기 수집 (HWPX + DOCX 구조 모두 처리)
    font_freq = {}
    size_samples = []

    def pt_from_height(h):
        try:
            return int(h) / 100
        except Exception:
            return None

    def collect_char_pr(obj, depth=0):
        """HWPX 구조에서 폰트 수집"""
        if depth > 12:
            return
        if isinstance(obj, dict):
            for key in ['hh:charPr', 'charPr', 'hp:charPr']:
                if key in obj:
                    items = obj[key]
                    if isinstance(items, dict):
                        items = [items]
                    if isinstance(items, list):
                        for it in items:
                            if not isinstance(it, dict):
                                continue
                            # 폰트 이름
                            face = it.get('@face') or it.get('@font')
                            font_ref = it.get('@fontRef') or it.get('@fontRefId')
                            name = None
                            if face:
                                name = face
                            elif font_ref and font_ref in font_ref_map:
                                name = font_ref_map.get(font_ref)
                            # 크기
                            h = pt_from_height(it.get('@height'))
                            if h:
                                size_samples.append(h)
                            if name:
                                font_freq[name] = font_freq.get(name, 0) + 1
            for v in obj.values():
                collect_char_pr(v, depth + 1)
        elif isinstance(obj, list):
            for it in obj:
                collect_char_pr(it, depth + 1)

    def collect_docx_fonts(obj, depth=0):
        """DOCX 구조에서 폰트 수집"""
        if depth > 15:
            return
        
        if isinstance(obj, dict):
            # DOCX 구조 1: runs[].font.name (런별 폰트)
            if 'runs' in obj:
                runs = obj['runs']
                if isinstance(runs, list):
                    for run in runs:
                        if isinstance(run, dict) and 'font' in run:
                            font_info = run['font']
                            if isinstance(font_info, dict):
                                # 폰트 이름 수집
                                if 'name' in font_info:
                                    name = font_info['name']
                                    if name:
                                        font_freq[name] = font_freq.get(name, 0) + 1
                                # 폰트 크기 수집
                                if 'size' in font_info:
                                    try:
                                        size_val = float(font_info['size'])
                                        size_samples.append(size_val)
                                    except (ValueError, TypeError):
                                        pass
            
            # DOCX 구조 2: pStyleDef.font.name (문단 스타일 정의)
            if 'pStyleDef' in obj:
                p_style = obj['pStyleDef']
                if isinstance(p_style, dict) and 'font' in p_style:
                    font_info = p_style['font']
                    if isinstance(font_info, dict):
                        # 폰트 이름 수집
                        if 'name' in font_info:
                            name = font_info['name']
                            if name:
                                # 스타일 정의는 빈도에 더 큰 가중치
                                font_freq[name] = font_freq.get(name, 0) + 5
                        # 폰트 크기 수집
                        if 'size' in font_info:
                            try:
                                size_val = float(font_info['size'])
                                size_samples.append(size_val)
                            except (ValueError, TypeError):
                                pass
            
            # 재귀 탐색
            for v in obj.values():
                collect_docx_fonts(v, depth + 1)
        elif isinstance(obj, list):
            for item in obj:
                collect_docx_fonts(item, depth + 1)

    # DOCX styles 섹션에서 전역 스타일 폰트 수집 (우선 처리)
    if 'styles' in json_data:
        styles = json_data['styles']
        # Normal 스타일(a)이 문서 기본 폰트이므로 높은 가중치
        if 'a' in styles and isinstance(styles['a'], dict):
            if 'font' in styles['a'] and isinstance(styles['a']['font'], dict):
                if 'name' in styles['a']['font']:
                    name = styles['a']['font']['name']
                    if name:
                        # Normal 스타일은 문서 기본 폰트이므로 매우 높은 가중치
                        font_freq[name] = font_freq.get(name, 0) + 20
                # 크기도 수집
                if 'size' in styles['a']['font']:
                    try:
                        size_val = float(styles['a']['font']['size'])
                        size_samples.append(size_val)
                    except (ValueError, TypeError):
                        pass
        
        # 다른 스타일들도 수집 (낮은 가중치)
        for style_id, style_def in styles.items():
            if isinstance(style_def, dict) and 'font' in style_def:
                font_info = style_def['font']
                if isinstance(font_info, dict) and 'name' in font_info:
                    name = font_info['name']
                    if name and style_id != 'a':  # Normal 스타일은 이미 처리
                        # 다른 스타일은 중간 가중치
                        font_freq[name] = font_freq.get(name, 0) + 3
                    # 크기도 수집
                    if 'size' in font_info:
                        try:
                            size_val = float(font_info['size'])
                            size_samples.append(size_val)
                        except (ValueError, TypeError):
                            pass
    
    # 섹션에서 폰트 수집 (HWPX + DOCX 모두 처리)
    for section in json_data.get('sections', []):
        content = section.get('content', {})
        
        # DOCX 구조 감지: paragraphs가 있으면 DOCX
        if 'paragraphs' in content:
            collect_docx_fonts(content)
        else:
            # HWPX 구조
            collect_char_pr(content)
    
    # merged 데이터도 처리
    if merged:
        for v in merged.values():
            # DOCX인지 HWPX인지 확인 후 처리
            if isinstance(v, dict) and 'paragraphs' in v:
                collect_docx_fonts(v)
            else:
                collect_char_pr(v)

    # 3) 최빈 폰트와 최빈/최소 크기로 기본 폰트 추정
    name = default_name
    if font_freq:
        name = max(font_freq.keys(), key=lambda k: font_freq[k])
    size = default_size
    if size_samples:
        try:
            # 본문 기본 크기: 중앙값에 가깝게 선택(없으면 최소)
            sorted_sizes = sorted(int(s) for s in size_samples)
            size = sorted_sizes[len(sorted_sizes)//2]
        except Exception:
            size = int(size_samples[0])

    return FontRule(
        name=name,
        size=int(size),
        bold=bold,
        italic=italic,
        underline=underline
    )


def extract_spacing_rule(json_data: Dict[str, Any]) -> SpacingRule:
    """띄어쓰기 정보 추출"""
    return SpacingRule(
        word_spacing=1.0,
        character_spacing=0.0,
        line_spacing=160.0
    )


def extract_indentation_rule(json_data: Dict[str, Any]) -> IndentationRule:
    """들여쓰기 정보 추출"""
    return IndentationRule(
        first_line_indent=0,
        left_indent=0,
        right_indent=0
    )


def extract_date_format_rule(json_data: Dict[str, Any]) -> DateFormatRule:
    """날짜 형식 추출"""
    patterns = []
    all_text = ""
    
    # 텍스트에서 날짜 패턴 찾기
    sections = json_data.get('sections', [])
    for section in sections:
        content = section.get('content', {})
        text = extract_text_from_content(content)
        all_text += " " + text
        
    # 텍스트에서 날짜 패턴 찾기
    all_patterns = list(DATE_PATTERNS) + [
        # 한국식 날짜 패턴들
        r'\d{4}\.\s*\d{1,2}\.\s*\d{1,2}',  # 2025. 10. 24
        r'\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.',  # 2025. 10. 24.
        r'\d{4}년\s*\d{1,2}월\s*\d{1,2}일',
        r'\d{1,2}월\s*\d{1,2}일',
        r'\d{4}/\d{1,2}/\d{1,2}',
        r'\d{1,2}/\d{1,2}/\d{4}',
    ]
    
    for pattern in all_patterns:
        matches = re.findall(pattern, all_text)
        if matches:
            patterns.extend(matches)
    
    # 가장 많이 사용된 패턴 선택
    if patterns:
        unique_patterns = list(set(patterns))
        most_common = max(unique_patterns, key=patterns.count)
        date_format = classify_date_format(most_common)
        print(f"   [찾은 날짜 패턴] {unique_patterns[0]} 등 {len(unique_patterns)}가지")
    else:
        date_format = "YYYY-MM-DD"
        print(f"   [경고] 날짜 패턴을 찾지 못했습니다.")
    
    return DateFormatRule(
        format=date_format,
        patterns=list(set(patterns))
    )


def extract_punctuation_rule(json_data: Dict[str, Any]) -> PunctuationRule:
    """문장부호 규칙 추출"""
    # TODO: 실제 문장부호 사용 패턴 분석
    return PunctuationRule(
        comma=",",
        period=".",
        question="?",
        exclamation="!"
    )


def extract_text_from_content(content: Dict[str, Any]) -> str:
    """JSON content에서 텍스트 추출"""
    text_parts: List[str] = []

    def append_text(val: Any):
        # 안전하게 문자열만 추가
        if isinstance(val, str):
            if val.strip() != "":
                text_parts.append(val)
        elif isinstance(val, dict):
            # 딕셔너리 내부에 #text가 있을 수 있음
            t = val.get('#text')
            if isinstance(t, str) and t.strip() != "":
                text_parts.append(t)
        elif isinstance(val, list):
            for it in val:
                append_text(it)

    def traverse(obj: Any, depth: int = 0):
        if depth > 20:
            return
        if isinstance(obj, dict):
            # HWPX는 #text 키를 사용
            if '#text' in obj:
                append_text(obj['#text'])
            # HWPX는 hp:t 키에 텍스트가 저장됨 (값이 str/list/dict 가능)
            if 'hp:t' in obj and obj['hp:t'] is not None:
                append_text(obj['hp:t'])
            for value in obj.values():
                traverse(value, depth + 1)
        elif isinstance(obj, list):
            for item in obj:
                traverse(item, depth + 1)
        else:
            append_text(obj)

    traverse(content)
    return ' '.join(text_parts)


def classify_date_format(date_str: str) -> str:
    """날짜 문자열을 형식 코드로 분류"""
    if re.match(r'\d{4}\.\s*\d{1,2}\.\s*\d{1,2}', date_str):
        return "YYYY. MM. DD"
    elif re.match(r'\d{4}[-./]\s*\d{1,2}[-./]\s*\d{1,2}', date_str):
        return "YYYY-MM-DD"
    elif re.match(r'\d{1,2}[-./]\s*\d{1,2}[-./]\s*\d{4}', date_str):
        return "MM-DD-YYYY"
    elif '년' in date_str and '월' in date_str:
        return "YYYY년 M월 D일"
    return "YYYY-MM-DD"


# ===== 새로 추가: 1, 2, 5, 8번 규칙 추출 함수들 =====

def extract_layout_rule(json_data: Dict[str, Any]) -> LayoutRule:
    """문서 레이아웃 규칙 추출"""
    default_rule = LayoutRule()
    found = {'margin_found': False}
    
    # sections에서 페이지 정보 찾기
    sections = json_data.get('sections', [])
    for section in sections:
        if found['margin_found']:
            break
        content = section.get('content', {})
        
        # 페이지 속성 찾기
        def find_page_info(obj):
            if found['margin_found']:
                return
                
            if isinstance(obj, dict):
                if 'hp:pagePr' in obj:
                    page_pr = obj['hp:pagePr']
                    if isinstance(page_pr, dict):
                        width = int(page_pr.get('@width', 0))
                        height = int(page_pr.get('@height', 0))
                        # HWPUnit을 mm로 변환
                        # 참고: HWPUnit은 720 = 0.5mm 또는 283.5 = 0.1mm
                        # 실제 변환: 2835 HWPUnit = 1mm
                        
                if 'hp:margin' in obj:
                    margin = obj['hp:margin']
                    if isinstance(margin, dict):
                        # HWPX는 EMU(English Metric Unit) 사용
                        # 1mm = 36000 EMU 또는 28346 EMU
                        # 실제 테스트 결과: 5669 = 약 20mm
                        # 따라서 5669 / 20 ≈ 283.5 단위 = 1mm
                        left = int(margin.get('@left', 0))
                        right = int(margin.get('@right', 0))
                        top = int(margin.get('@top', 0))
                        bottom = int(margin.get('@bottom', 0))
                        
                        if left > 0:
                            # 추정 변환: 283.46 단위 = 1mm
                            # 실제 값으로 보정
                            default_rule.margin_left = round(left / 283.46) 
                            default_rule.margin_right = round(right / 283.46)
                            default_rule.margin_top = round(top / 283.46)
                            default_rule.margin_bottom = round(bottom / 283.46)
                            
                            # 원본 값도 표시
                            print(f"   [발견된 여백] 원본값: L={left}, R={right}, T={top}, B={bottom}")
                            print(f"   [변환된 여백] 왼쪽:{default_rule.margin_left}mm, 오른쪽:{default_rule.margin_right}mm, 상:{default_rule.margin_top}mm, 하:{default_rule.margin_bottom}mm")
                            found['margin_found'] = True
                            return
                
                for value in obj.values():
                    if found['margin_found']:
                        return
                    find_page_info(value)
            elif isinstance(obj, list):
                for item in obj:
                    if found['margin_found']:
                        return
                    find_page_info(item)
        
        find_page_info(content)
        if found['margin_found']:
            break
    
    return default_rule


def extract_style_rule(json_data: Dict[str, Any]) -> StyleRule:
    """제목·본문 스타일 규칙 추출"""
    style_rule = StyleRule()
    
    font_sizes = []
    char_pr_map = {}
    
    def find_char_properties(obj, depth=0):
        if depth > 10:  # 무한 재귀 방지
            return
            
        if isinstance(obj, dict):
            if 'hh:charPr' in obj or 'charPr' in obj:
                char_prs = obj.get('hh:charPr') or obj.get('charPr')
                if isinstance(char_prs, list):
                    for cp in char_prs:
                        if isinstance(cp, dict):
                            char_id = cp.get('@id')
                            height = cp.get('@height')
                            # height는 1000 = 10pt, 1100 = 11pt 등
                            if height:
                                try:
                                    size = int(height) / 100  # 1000 -> 10pt
                                    font_sizes.append(size)
                                    if char_id:
                                        char_pr_map[char_id] = size
                                except:
                                    pass
            
            for value in obj.values():
                find_char_properties(value, depth + 1)
        elif isinstance(obj, list):
            for item in obj:
                find_char_properties(item, depth + 1)
    
    # 섹션들에서 charPr 찾기
    sections = json_data.get('sections', [])
    for section in sections:
        content = section.get('content', {})
        find_char_properties(content)
    
    # settings에서도 찾기
    settings = json_data.get('settings', {})
    find_char_properties(settings)
    
    # _merged 데이터도 확인 (merged_json.json 내용)
    merged = json_data.get('_merged', {})
    if merged:
        # Contents/header.xml에서 찾기
        header = merged.get('Contents/header.xml', {})
        find_char_properties(header)
    
    # 사용된 폰트 크기 분석
    if font_sizes:
        unique_sizes = sorted(set(font_sizes), reverse=True)
        print(f"   [발견된 폰트 크기] {unique_sizes[:5]}pt")
        
        # 가장 큰 3개를 제목으로 추정
        if len(unique_sizes) >= 3:
            style_rule.heading1.font_size = int(unique_sizes[0])
            style_rule.heading2.font_size = int(unique_sizes[1])
            style_rule.heading3.font_size = int(unique_sizes[2])
        elif len(unique_sizes) >= 1:
            # 본문 폰트 크기
            default_size = int(unique_sizes[-1])
            style_rule.heading1.font_size = int(default_size * 1.45)  # 1.45배
            style_rule.heading2.font_size = int(default_size * 1.18)  # 1.18배
            style_rule.heading3.font_size = default_size
            style_rule.body_text = FontRule("Malgun Gothic", default_size, False)
            print(f"   [설정된 제목 크기] H1:{style_rule.heading1.font_size}pt, H2:{style_rule.heading2.font_size}pt, H3:{style_rule.heading3.font_size}pt")
    
    return style_rule


def extract_number_format_rule(json_data: Dict[str, Any]) -> NumberFormatRule:
    """숫자·단위·날짜·시간 포맷 규칙 추출"""
    rule = NumberFormatRule()
    all_text = ""
    
    # 전체 텍스트 수집
    sections = json_data.get('sections', [])
    for section in sections:
        content = section.get('content', {})
        text = extract_text_from_content(content)
        all_text += " " + text
    
    # 숫자 패턴 찾기 (천 단위 구분)
    number_patterns = re.findall(r'\d{1,3}(?:,\d{3})*', all_text)
    if number_patterns:
        rule.number_patterns = list(set(number_patterns))
    
    # 시간 패턴 찾기
    time_patterns = re.findall(r'\d{1,2}:\d{2}', all_text)
    if time_patterns:
        rule.time_patterns = list(set(time_patterns))
    
    # 통화 패턴 찾기
    currency_patterns = re.findall(r'[₩$€]\s*\d{1,3}(?:,\d{3})*', all_text)
    if currency_patterns:
        rule.currency_patterns = list(set(currency_patterns))
    
    # 퍼센트 패턴 찾기
    percent_patterns = re.findall(r'\d+(?:\.\d+)?%', all_text)
    if percent_patterns:
        rule.percent_format = "%"  # 공백 없음 확인
        print(f"   [찾은 퍼센트 패턴] {percent_patterns[:3]}")
    
    return rule


def extract_replacement_rule(json_data: Dict[str, Any]) -> ReplacementRule:
    """금칙/치환 규칙 추출"""
    rule = ReplacementRule()
    
    # 텍스트에서 금칙어 발견 여부 확인
    all_text = ""
    sections = json_data.get('sections', [])
    for section in sections:
        content = section.get('content', {})
        text = extract_text_from_content(content)
        all_text += " " + text
    
    # 발견된 금칙어 표시
    found_forbidden = []
    for word in rule.forbidden_words:
        if word in all_text:
            found_forbidden.append(word)
    
    if found_forbidden:
        print(f"   [발견된 금칙어] {found_forbidden}")
    
    return rule


# ===== 확장: 다폰트/이미지 규칙 추출 =====

def extract_multi_font_rules(json_data: Dict[str, Any]):
    """HWPX JSON에서 다폰트 규칙(스타일/문자군/영역)을 추정하여 반환
    Returns: (fonts_by_style, fonts_by_script, fonts_by_region)
    """
    fonts_by_style = {}
    fonts_by_script = {}
    fonts_by_region = {}

    # 1) 문자 속성 테이블 추정 (charPr 높이/폰트 이름)
    char_pr_list = []

    def collect_char_pr(obj, depth=0):
        if depth > 10:
            return
        if isinstance(obj, dict):
            # 다양한 네임스페이스를 고려한 키 접근
            for key in ['hh:charPr', 'charPr', 'hp:charPr']:
                if key in obj:
                    items = obj[key]
                    if isinstance(items, list):
                        for it in items:
                            if isinstance(it, dict):
                                char_pr_list.append(it)
                    elif isinstance(items, dict):
                        char_pr_list.append(items)
            for v in obj.values():
                collect_char_pr(v, depth + 1)
        elif isinstance(obj, list):
            for it in obj:
                collect_char_pr(it, depth + 1)

    # 섹션과 병합 JSON에서 수집
    for section in json_data.get('sections', []):
        collect_char_pr(section.get('content', {}))
    merged = json_data.get('_merged', {})
    if merged:
        for k, v in merged.items():
            collect_char_pr(v)

    # charPr에서 폰트 이름/크기 확인
    def pt_from_height(h):
        try:
            return int(h) / 100
        except:
            return None

    seen_fonts = {}
    for cp in char_pr_list:
        name = cp.get('@face', cp.get('@fontRef', ''))
        height = pt_from_height(cp.get('@height'))
        if name or height:
            key = name or 'Unknown'
            seen_fonts.setdefault(key, set())
            if height:
                seen_fonts[key].add(int(height))

    # 간단한 휴리스틱: 가장 큰 크기군을 Heading, 가장 작은 크기군을 Body로 매핑
    if seen_fonts:
        # 폰트 이름 우선 선택: 한글 사용자 문서에서는 대부분 동일 폰트 이름
        primary_font = max(seen_fonts.keys(), key=lambda n: (len(seen_fonts[n]), n))
        sizes = sorted(seen_fonts[primary_font]) if seen_fonts[primary_font] else [11]
        body_size = sizes[0]
        heading_size = sizes[-1]

        fonts_by_style = {
            'Heading1': {'name': primary_font, 'size': int(heading_size), 'bold': True},
            'BodyText': {'name': primary_font, 'size': int(body_size), 'bold': False},
        }

    # 2) 문자군 기반(라틴/한글) 추정: 텍스트 샘플에서 문자군 비중을 기반으로 기본 폰트만 우선 지정
    sample_text = ''
    for section in json_data.get('sections', []):
        sample_text += ' ' + extract_text_from_content(section.get('content', {}))
    if sample_text:
        # 기본값만 생성(상세 매핑은 적용 단계에서 run 분리로 처리)
        fonts_by_script = {
            'KR': {'name': (primary_font if seen_fonts else 'Malgun Gothic')},
            'LATIN': {'name': 'Times New Roman'}
        }

    # 3) 영역 기반: header/footer에서 작은 폰트 크기가 주로 쓰임 → 기본값 제안
    if merged:
        if any('Contents/header.xml' in k for k in merged.keys()):
            fonts_by_region['Header'] = {'name': (primary_font if seen_fonts else 'Malgun Gothic'), 'size': 9}
        if any('Contents/footer.xml' in k for k in merged.keys()):
            fonts_by_region['Footer'] = {'name': (primary_font if seen_fonts else 'Malgun Gothic'), 'size': 9}

    return fonts_by_style, fonts_by_script, fonts_by_region


def extract_image_rules(json_data: Dict[str, Any]):
    """HWPX JSON에서 이미지/로고 규칙 추출
    Returns: dict 예시
    {
      'header': { 'logo': {'ref': 'BinData/xxxx', 'align': 'LEFT', 'width': 100000, 'height': 30000} },
      'body': [ {'ref': 'BinData/..', 'placement': 'inline', 'align': 'CENTER'} ]
    }
    """
    images = {'header': {}, 'footer': {}, 'body': []}

    def find_pictures(obj, collector, depth=0):
        if depth > 12:
            return
        if isinstance(obj, dict):
            # inline picture
            if 'hp:picture' in obj or 'picture' in obj:
                pic = obj.get('hp:picture') or obj.get('picture')
                if isinstance(pic, dict):
                    img = _normalize_picture_node(pic)
                    if img:
                        collector.append(img)
            # anchored control 형태
            if 'hp:ctrl' in obj:
                ctrl = obj['hp:ctrl']
                if isinstance(ctrl, dict):
                    pic = ctrl.get('hp:picture') or ctrl.get('picture')
                    if isinstance(pic, dict):
                        img = _normalize_picture_node(pic)
                        if img:
                            collector.append(img)
            for v in obj.values():
                find_pictures(v, collector, depth + 1)
        elif isinstance(obj, list):
            for it in obj:
                find_pictures(it, collector, depth + 1)

    # header/footer/body 별 수집 (merged JSON 우선)
    merged = json_data.get('_merged', {})
    if merged:
        header = merged.get('Contents/header.xml') or merged.get('Contents/section-header.xml')
        if header:
            header_list = []
            find_pictures(header, header_list)
            if header_list:
                # 첫 이미지를 로고로 가정
                images['header']['logo'] = header_list[0]

        footer = merged.get('Contents/footer.xml') or merged.get('Contents/section-footer.xml')
        if footer:
            footer_list = []
            find_pictures(footer, footer_list)
            if footer_list:
                images['footer']['first'] = footer_list[0]

    # 본문 섹션 이미지
    body_list = []
    for section in json_data.get('sections', []):
        find_pictures(section.get('content', {}), body_list)
    images['body'] = body_list

    # 비었으면 None 반환
    if not images['header'] and not images['footer'] and not images['body']:
        return None
    return images


def _normalize_picture_node(pic: Dict[str, Any]):
    """picture 노드에서 ref/size/align 같은 핵심 속성만 뽑아내어 표준화"""
    ref = None
    width = None
    height = None
    align = None
    placement = 'inline'

    # BinData 참조 (@binItemRef 또는 @ref)
    for key in ['@binItemRef', '@ref', '@r:embed']:
        if key in pic:
            ref = pic.get(key)
            break

    # 크기 (@width/@height 또는 nested)
    for key in ['@width', '@height']:
        if key in pic:
            if key == '@width':
                try: width = int(pic[key])
                except: pass
            if key == '@height':
                try: height = int(pic[key])
                except: pass

    # 정렬/배치 힌트 (available 시)
    if 'hp:shape' in pic and isinstance(pic['hp:shape'], dict):
        align = pic['hp:shape'].get('@textWrap', None)
    if 'hp:run' in pic:
        placement = 'inline'

    result = {}
    if ref:
        result['ref'] = ref
    if width: result['width'] = width
    if height: result['height'] = height
    if align: result['align'] = align
    result['placement'] = placement
    return result if result else None
