"""JSON에서 서식 규칙 추출"""
import re
from typing import Dict, Any, Optional, List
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

    merged = json_data.get('merged', {})
    if merged:
        # DOCX 경로 우선: merged['styles'], merged['document']
        if 'styles' in merged:
            collect_font_table(merged['styles'])
        if 'document' in merged:
            collect_font_table(merged['document'])
        
        # HWPX 경로: DocInfo.xml, Styles.xml 등
        for k, v in merged.items():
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
            # DOCX 구조 1: runs[].style.font (런별 폰트)
            if 'runs' in obj:
                runs = obj['runs']
                if isinstance(runs, list):
                    for run in runs:
                        if not isinstance(run, dict):
                            continue
                        style = run.get('style', {})
                        if not isinstance(style, dict):
                            continue
                        font_info = style.get('font', {})
                        if isinstance(font_info, dict):
                            # 폰트 이름 수집 (eastAsia 우선, 없으면 ascii)
                            name = font_info.get('eastAsia') or font_info.get('ascii') or font_info.get('name')
                            if name:
                                font_freq[name] = font_freq.get(name, 0) + 1
                            # 폰트 크기 수집 (size_pt 사용)
                            size_pt = style.get('size_pt')
                            if size_pt:
                                try:
                                    size_val = float(size_pt)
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
    """띄어쓰기 정보 추출 (실측치 집계)"""
    line_spacings = []
    
    # sections에서 문단들을 순회하며 행간 수집
    sections = json_data.get('sections', [])
    for section in sections:
        content = section.get('content', {})
        paragraphs = content.get('paragraphs', [])
        
        for para in paragraphs:
            para_info = para.get('para', {})
            spacing = para_info.get('spacing', {})
            
            if spacing:
                line = spacing.get('line')
                line_rule = spacing.get('lineRule')
                
                # lineRule이 'auto' 또는 없을 때만 퍼센트 계산
                if line is not None and (line_rule == 'auto' or line_rule is None):
                    try:
                        line_val = int(line)
                        # Word: 240 = 1.0줄, 퍼센트 = line / 240 * 100
                        percent = round((line_val / 240.0) * 100, 1)
                        line_spacings.append(percent)
                    except (ValueError, TypeError):
                        pass
                
                # derived 필드에 미리 계산된 값이 있으면 사용
                derived = para.get('derived', {})
                if 'line_spacing_percent' in derived:
                    try:
                        percent = float(derived['line_spacing_percent'])
                        line_spacings.append(percent)
                    except (ValueError, TypeError):
                        pass
    
    # 중앙값 계산 (기본값 160.0은 fallback)
    line_spacing = 160.0
    if line_spacings:
        sorted_spacings = sorted(line_spacings)
        line_spacing = sorted_spacings[len(sorted_spacings) // 2]
        print(f"   [행간 추출] {len(line_spacings)}개 샘플, 중앙값: {line_spacing}%")
    
    return SpacingRule(
        word_spacing=1.0,
        character_spacing=0.0,
        line_spacing=line_spacing
    )


def extract_indentation_rule(json_data: Dict[str, Any]) -> IndentationRule:
    """들여쓰기 정보 추출 (실측치 집계)"""
    first_line_indents = []
    left_indents = []
    right_indents = []
    
    # sections에서 문단들을 순회하며 들여쓰기 수집
    sections = json_data.get('sections', [])
    for section in sections:
        content = section.get('content', {})
        paragraphs = content.get('paragraphs', [])
        
        for para in paragraphs:
            para_info = para.get('para', {})
            indent = para_info.get('indent', {})
            
            if indent:
                # firstLine 들여쓰기 (twips 단위)
                first_line = indent.get('firstLine')
                if first_line is not None:
                    try:
                        first_line_indents.append(int(first_line))
                    except (ValueError, TypeError):
                        pass
                
                # left 들여쓰기 (twips 단위)
                left = indent.get('left')
                if left is not None:
                    try:
                        left_indents.append(int(left))
                    except (ValueError, TypeError):
                        pass
                
                # right 들여쓰기 (twips 단위)
                right = indent.get('right')
                if right is not None:
                    try:
                        right_indents.append(int(right))
                    except (ValueError, TypeError):
                        pass
    
    # 중앙값 계산 (기본값 0은 fallback)
    def median(values):
        if not values:
            return 0
        sorted_values = sorted(values)
        return sorted_values[len(sorted_values) // 2]
    
    first_line_indent = median(first_line_indents)
    left_indent = median(left_indents)
    right_indent = median(right_indents)
    
    if first_line_indents or left_indents or right_indents:
        print(f"   [들여쓰기 추출] firstLine: {first_line_indent}, left: {left_indent}, right: {right_indent} (twips)")
    
    return IndentationRule(
        first_line_indent=first_line_indent,
        left_indent=left_indent,
        right_indent=right_indent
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
    
    # 패턴 그룹별 카운트 (점표기/년월일/슬래시/대시)
    if patterns:
        group_counts = {
            'dot': 0,      # 점표기 (YYYY.MM.DD)
            'hangul': 0,   # 년월일 (YYYY년 M월 D일)
            'slash': 0,    # 슬래시 (YYYY/MM/DD)
            'dash': 0,     # 대시 (YYYY-MM-DD)
        }
        
        # 각 패턴을 그룹으로 분류
        for pattern_str in patterns:
            if re.match(r'\d{4}\.', pattern_str) or re.match(r'\d{4}\s*\.', pattern_str):
                group_counts['dot'] += 1
            elif '년' in pattern_str and '월' in pattern_str:
                group_counts['hangul'] += 1
            elif '/' in pattern_str:
                group_counts['slash'] += 1
            elif '-' in pattern_str:
                group_counts['dash'] += 1
        
        # 최다 그룹 찾기
        max_group = max(group_counts.items(), key=lambda x: x[1])
        if max_group[1] > 0:
            # 최다 그룹에서 대표 패턴 선택
            group_name = max_group[0]
            if group_name == 'dot':
                # 점표기 그룹에서 대표 패턴 선택
                dot_patterns = [p for p in patterns if re.match(r'\d{4}\.', p) or re.match(r'\d{4}\s*\.', p)]
                if dot_patterns:
                    most_common = max(set(dot_patterns), key=dot_patterns.count)
                    date_format = classify_date_format(most_common)
            elif group_name == 'hangul':
                # 년월일 그룹에서 대표 패턴 선택
                hangul_patterns = [p for p in patterns if '년' in p and '월' in p]
                if hangul_patterns:
                    most_common = max(set(hangul_patterns), key=hangul_patterns.count)
                    date_format = classify_date_format(most_common)
            elif group_name == 'slash':
                # 슬래시 그룹에서 대표 패턴 선택
                slash_patterns = [p for p in patterns if '/' in p]
                if slash_patterns:
                    most_common = max(set(slash_patterns), key=slash_patterns.count)
                    date_format = classify_date_format(most_common)
            elif group_name == 'dash':
                # 대시 그룹에서 대표 패턴 선택
                dash_patterns = [p for p in patterns if '-' in p]
                if dash_patterns:
                    most_common = max(set(dash_patterns), key=dash_patterns.count)
                    date_format = classify_date_format(most_common)
            else:
                date_format = ""
            
            print(f"   [날짜 패턴 그룹] 점표기:{group_counts['dot']}, 년월일:{group_counts['hangul']}, 슬래시:{group_counts['slash']}, 대시:{group_counts['dash']}")
            print(f"   [선택된 그룹] {group_name} ({max_group[1]}개), 포맷: {date_format}")
        else:
            date_format = ""
            print(f"   [참고] 날짜 패턴을 찾지 못했습니다. base 규칙을 사용합니다.")
    else:
        # 패턴을 못 찾으면 빈 값으로 설정 (base 규칙 사용)
        date_format = ""
        print(f"   [참고] 날짜 패턴을 찾지 못했습니다. base 규칙을 사용합니다.")
    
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
    """JSON content에서 텍스트 추출 (HWPX + DOCX 모두 지원)"""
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

    # DOCX 구조: paragraphs[].text 또는 paragraphs[].runs[].text
    if 'paragraphs' in content:
        paragraphs = content.get('paragraphs', [])
        for para in paragraphs:
            if isinstance(para, dict):
                # DOCX: paragraph.text (직접 텍스트)
                if 'text' in para:
                    text = para['text']
                    if isinstance(text, str) and text.strip():
                        text_parts.append(text)
                # DOCX: runs[].text (런별 텍스트)
                if 'runs' in para:
                    runs = para['runs']
                    if isinstance(runs, list):
                        for run in runs:
                            if isinstance(run, dict):
                                run_text = run.get('text', '')
                                if isinstance(run_text, str) and run_text.strip():
                                    text_parts.append(run_text)
    
    # HWPX 구조: 재귀 탐색 (#text, hp:t)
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

    # HWPX 구조가 있으면 재귀 탐색
    if 'paragraphs' not in content:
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

# twips → mm 변환 상수
TWIPS_TO_MM = 25.4 / (72 * 20)  # ≈ 0.0176388889

def _twips_to_mm(v):
    """twips를 mm로 변환"""
    try:
        return round(int(v) * TWIPS_TO_MM, 2)
    except Exception:
        return None

def _extract_hwpx_layout(json_data: Dict[str, Any], rule: LayoutRule) -> LayoutRule:
    """HWPX 레이아웃 추출 (재귀 파싱)"""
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
                            rule.margin_left = round(left / 283.46) 
                            rule.margin_right = round(right / 283.46)
                            rule.margin_top = round(top / 283.46)
                            rule.margin_bottom = round(bottom / 283.46)
                            
                            # 원본 값도 표시
                            print(f"   [발견된 여백] 원본값: L={left}, R={right}, T={top}, B={bottom}")
                            print(f"   [변환된 여백] 왼쪽:{rule.margin_left}mm, 오른쪽:{rule.margin_right}mm, 상:{rule.margin_top}mm, 하:{rule.margin_bottom}mm")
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
    
    return rule

def extract_layout_rule(json_data: Dict[str, Any]) -> LayoutRule:
    """
    문서 레이아웃 규칙 추출
    DOCX이면 flattened.page를 우선 사용하고,
    없을 때만(HWPX 등) 기존 XML 파서로 폴백.
    """
    rule = LayoutRule()
    
    # 1) DOCX 우선 경로
    # json_data가 번들( {"flattened": ..., "merged": ...} )일 수도 있으니 안전하게 처리
    flattened = json_data.get("flattened", json_data)
    page = flattened.get("page") or {}
    margins = page.get("margins")
    size = page.get("page_size")
    
    if margins and size:
        # DOCX는 twips → mm 변환
        margin_top = _twips_to_mm(margins.get("top"))
        margin_bottom = _twips_to_mm(margins.get("bottom"))
        margin_left = _twips_to_mm(margins.get("left"))
        margin_right = _twips_to_mm(margins.get("right"))
        
        if margin_top is not None:
            rule.margin_top = margin_top
        if margin_bottom is not None:
            rule.margin_bottom = margin_bottom
        if margin_left is not None:
            rule.margin_left = margin_left
        if margin_right is not None:
            rule.margin_right = margin_right
        
        # 용지 크기는 기본값 A4 유지 (필요시 판정 로직 추가 가능)
        # rule.page_size = "A4"  # 크기를 보고 판정하거나, 그대로 두어도 됨
        
        print(f"   [DOCX 여백 추출] 상:{rule.margin_top}mm, 하:{rule.margin_bottom}mm, 좌:{rule.margin_left}mm, 우:{rule.margin_right}mm")
        return rule
    
    # 2) HWPX 폴백 (기존 재귀 파서 로직 사용)
    try:
        return _extract_hwpx_layout(json_data, rule)
    except Exception:
        # 최종 폴백(기본값)
        return rule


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
    
    # merged 데이터도 확인 (merged_json.json 내용)
    merged = json_data.get('merged', {})
    if merged:
        # Contents/header.xml에서 찾기
        header = merged.get('Contents/header.xml', {})
        find_char_properties(header)
    
    # DOCX 구조에서도 폰트 크기 수집 (runs[].style.size_pt)
    sections = json_data.get('sections', [])
    for section in sections:
        content = section.get('content', {})
        paragraphs = content.get('paragraphs', [])
        
        for para in paragraphs:
            if not isinstance(para, dict):
                continue
            runs = para.get('runs', [])
            if isinstance(runs, list):
                for run in runs:
                    if not isinstance(run, dict):
                        continue
                    style = run.get('style', {})
                    if isinstance(style, dict):
                        size_pt = style.get('size_pt')
                        if size_pt:
                            try:
                                size_val = float(size_pt)
                                font_sizes.append(size_val)
                            except (ValueError, TypeError):
                                pass
    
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
    
    # 제목 번호 스타일 추출 (단계별)
    heading_number_styles = _extract_heading_number_style_by_level(json_data)
    if heading_number_styles:
        # 딕셔너리를 JSON 문자열로 변환하여 저장 (또는 구조 변경 필요)
        # 일단 첫 번째 레벨의 스타일을 기본값으로 사용 (하위 호환성)
        first_level_style = heading_number_styles.get('level_0')
        if not first_level_style and heading_number_styles:
            first_level_style = heading_number_styles.get(list(heading_number_styles.keys())[0], "")
        style_rule.heading_number_style = first_level_style or ""
        print(f"   [제목 번호 스타일 (단계별)] {heading_number_styles}")
    else:
        # 패턴을 찾지 못하면 빈 값으로 설정 (base 규칙 사용)
        style_rule.heading_number_style = ""
        print(f"   [참고] 제목 번호 스타일을 찾지 못했습니다. base 규칙을 사용합니다.")
    
    return style_rule


def _extract_heading_number_style_by_level(json_data: Dict[str, Any]) -> Optional[Dict[str, str]]:
    """제목 번호 스타일을 단계별로 추출"""
    # 레벨별 스타일 카운트: {level: {style: count}}
    level_styles = {}
    
    # 번호 스타일 패턴 정의
    patterns = {
        'roman_upper': r'^[ⅠⅡⅢⅣⅤⅥⅦⅧⅨ]+[.)]\s*',  # 로마 숫자 + 점/괄호
        'roman_lower': r'^[ⅰⅱⅲⅳⅴⅵⅶⅷⅸ]+[.)]\s*',  # 소문자 로마 숫자
        'dot': r'^\d+[.)]\s*',  # 아라비아 숫자 + 점/괄호
        'hangul': r'^[가-하]\.\s*',  # 한글 자모 + 점
        'paren': r'^\([가-하\d]+\)\s*',  # 괄호형 (가), (1)
        'bullet': r'^[□■▪▫◦●○∙\-]\s*',  # 불릿
    }
    
    # DOCX 구조: paragraphs[].list.ilvl 사용
    sections = json_data.get('sections', [])
    for section in sections:
        content = section.get('content', {})
        paragraphs = content.get('paragraphs', [])
        
        for para in paragraphs:
            text = para.get('text', '').strip()
            if not text:
                continue
            
            # 레벨 정보 추출
            level = None
            list_info = para.get('list', {})
            if list_info:
                # DOCX: list.ilvl 사용
                ilvl = list_info.get('ilvl', '0')
                try:
                    level = int(ilvl)
                except (ValueError, TypeError):
                    level = 0
            else:
                # 레벨 정보가 없으면 들여쓰기로 추정
                para_info = para.get('para', {})
                indent = para_info.get('indent', {})
                left_indent = indent.get('left', 0)
                # 들여쓰기를 레벨로 변환 (예: 720 = 1레벨, 1440 = 2레벨 등)
                if left_indent > 0:
                    # Word 기본: 720 twips = 0.5인치 = 1레벨
                    level = int(left_indent / 720)
                else:
                    level = 0
            
            # 레벨별 스타일 카운트 초기화
            if level not in level_styles:
                level_styles[level] = {style: 0 for style in patterns.keys()}
            
            # 텍스트 시작 부분에서 번호 패턴 매칭
            for style, pattern in patterns.items():
                if re.match(pattern, text):
                    level_styles[level][style] += 1
                    break
    
    # HWPX 구조: 텍스트만 있는 경우 들여쓰기로 레벨 추정
    if not level_styles:
        # 전체 텍스트를 줄 단위로 분석
        all_text_lines = []
        for section in sections:
            content = section.get('content', {})
            text = extract_text_from_content(content)
            lines = text.split('\n')
            all_text_lines.extend([(i, line.strip()) for i, line in enumerate(lines) if line.strip()])
        
        # 들여쓰기 공백으로 레벨 추정
        for idx, line in all_text_lines:
            # 들여쓰기 공백 수로 레벨 추정 (탭 또는 공백 2개 = 1레벨)
            indent_count = len(line) - len(line.lstrip())
            level = indent_count // 2  # 공백 2개당 1레벨
            
            if level not in level_styles:
                level_styles[level] = {style: 0 for style in patterns.keys()}
            
            # 텍스트 시작 부분에서 번호 패턴 매칭
            for style, pattern in patterns.items():
                if re.match(pattern, line.lstrip()):
                    level_styles[level][style] += 1
                    break
    
    # 각 레벨별로 가장 많이 사용된 스타일 선택
    result = {}
    for level in sorted(level_styles.keys()):
        styles = level_styles[level]
        max_count = max(styles.values())
        if max_count > 0:
            most_common_style = max(styles.items(), key=lambda x: x[1])[0]
            result[f"level_{level}"] = most_common_style
    
    return result if result else None


def extract_number_format_rule(json_data: Dict[str, Any]) -> NumberFormatRule:
    """숫자·단위·날짜·시간 포맷 규칙 추출 (형식 규칙만 추출, 데이터는 저장하지 않음)"""
    rule = NumberFormatRule()
    all_text = ""
    
    # 전체 텍스트 수집
    sections = json_data.get('sections', [])
    for section in sections:
        content = section.get('content', {})
        text = extract_text_from_content(content)
        all_text += " " + text
    
    # 1. 천 단위 구분자 규칙 추출 (쉼표 사용 여부만 확인)
    has_thousand_separator = bool(re.search(r'\d{1,3},\d{3}', all_text))
    if has_thousand_separator:
        rule.thousand_separator = ","  # 규칙: 쉼표 사용
    else:
        rule.thousand_separator = ""   # 규칙: 쉼표 미사용
    rule.number_patterns = []  # 데이터는 저장하지 않음
    
    # 2. 시간 형식 규칙 추출 (24시간제 vs 12시간제만 확인)
    has_am_pm = bool(re.search(r'\d{1,2}:\d{2}\s*(AM|PM|am|pm|오전|오후)', all_text, re.IGNORECASE))
    if has_am_pm:
        rule.time_format = "12h"  # 규칙: 12시간제
    else:
        # 24시간제 시간이 있는지 확인
        has_24h_time = bool(re.search(r'\d{1,2}:\d{2}', all_text))
        if has_24h_time:
            rule.time_format = "24h"  # 규칙: 24시간제
        else:
            rule.time_format = "24h"  # 기본값
    rule.time_patterns = []  # 데이터는 저장하지 않음
    
    # 3. 통화 형식 규칙 추출 (기호 위치와 공백 여부만 확인)
    # 앞에 기호 (₩ 1000)
    if re.search(r'[₩$€]\s+\d', all_text):
        currency_symbol = re.search(r'([₩$€])', all_text)
        if currency_symbol:
            rule.currency_format = f"{currency_symbol.group(1)} "  # 규칙: 기호 + 공백
    # 뒤에 기호 (1000₩)
    elif re.search(r'\d\s*[₩$€]', all_text):
        currency_symbol = re.search(r'([₩$€])', all_text)
        if currency_symbol:
            rule.currency_format = f" {currency_symbol.group(1)}"  # 규칙: 공백 + 기호
    # 공백 없음 (₩1000)
    elif re.search(r'[₩$€]\d', all_text):
        currency_symbol = re.search(r'([₩$€])', all_text)
        if currency_symbol:
            rule.currency_format = currency_symbol.group(1)  # 규칙: 기호만 (공백 없음)
    rule.currency_patterns = []  # 데이터는 저장하지 않음
    
    # 4. 퍼센트 형식 규칙 추출 (공백 여부만 확인)
    has_percent = bool(re.search(r'\d+(?:\.\d+)?%', all_text))
    if has_percent:
        # 공백이 있는지 확인 (예: "50 %")
        has_space_before_percent = bool(re.search(r'\d+\s+%', all_text))
        if has_space_before_percent:
            rule.percent_format = " %"  # 규칙: 공백 + %
        else:
            rule.percent_format = "%"   # 규칙: %만 (공백 없음)
    
    # 5. 범위 대시 규칙 추출 (어떤 대시를 사용하는지 확인)
    if re.search(r'\d+\s*–\s*\d+', all_text):  # en dash (U+2013)
        rule.range_dash = "–"
    elif re.search(r'\d+\s*—\s*\d+', all_text):  # em dash (U+2014)
        rule.range_dash = "—"
    elif re.search(r'\d+\s*~\s*\d+', all_text):  # tilde
        rule.range_dash = "~"
    elif re.search(r'\d+\s*-\s*\d+', all_text):  # hyphen
        rule.range_dash = "-"
    # 기본값은 이미 "–"로 설정되어 있음
    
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
    merged = json_data.get('merged', {})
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

    # header/footer/body 별 수집 (DOCX 우선, HWPX 폴백)
    merged = json_data.get('merged', {})
    
    # DOCX 경로: index['images'] 또는 merged['rels']
    index = json_data.get('index', {})
    if index and 'images' in index:
        docx_images = index['images']
        if isinstance(docx_images, list) and docx_images:
            # DOCX 이미지 정보 수집
            for img_info in docx_images:
                if isinstance(img_info, dict):
                    # 본문 이미지로 추가
                    images['body'].append({
                        'ref': img_info.get('target', ''),
                        'rId': img_info.get('rId', '')
                    })
    
    # HWPX 경로: Contents/header.xml 등
    if merged:
        # HWPX 헤더/푸터 경로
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
        
        # DOCX merged['rels'] 경로도 확인
        rels = merged.get('rels', {})
        if isinstance(rels, dict) and rels:
            # 관계 정보에서 이미지 찾기
            for rId, target in rels.items():
                if target and ('image' in target.lower() or 'media' in target.lower()):
                    images['body'].append({
                        'ref': target,
                        'rId': rId
                    })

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
