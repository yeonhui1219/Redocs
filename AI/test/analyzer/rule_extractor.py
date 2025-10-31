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

    # 2) charPr에서 폰트 참조(face/fontRef)와 크기(height) 수집
    font_freq = {}
    size_samples = []

    def pt_from_height(h):
        try:
            return int(h) / 100
        except Exception:
            return None

    def collect_char_pr(obj, depth=0):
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

    for section in json_data.get('sections', []):
        collect_char_pr(section.get('content', {}))
    if merged:
        for v in merged.values():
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
    """제목·본문 스타일 규칙 추출 (위치, 빈도, 패턴 고려)"""
    style_rule = StyleRule()
    
    # 개선: 위치, 빈도, 패턴 정보를 담는 구조
    font_info_list = []  # (size, position, bold, text, is_heading_pattern)
    char_pr_map = {}
    
    def get_text_from_run(run_obj: Dict[str, Any]) -> str:
        """run 객체에서 텍스트 추출"""
        if isinstance(run_obj, dict):
            text = run_obj.get('hp:t', '') or run_obj.get('#text', '')
            if isinstance(text, str):
                return text.strip()
            elif isinstance(text, list):
                return ' '.join(str(t) for t in text if t).strip()
        return ''
    
    def is_heading_pattern(text: str) -> bool:
        """패턴 기반 제목 판단"""
        if not text:
            return False
        text = text.strip()
        # 숫자로 시작하는 패턴 (예: "1. 개요", "2) 진행현황")
        if re.match(r'^\d+[\.\)]\s*', text):
            return True
        # 짧은 문장 (50자 이하)
        if len(text) < 50:
            # 제목 키워드 포함
            heading_keywords = ['개요', '진행현황', '성과', '향후', '결론', '보고서', '프로젝트']
            if any(kw in text for kw in heading_keywords):
                return True
        return False
    
    MAX_EARLY_PARAGRAPHS = 5  # 처음 N개 문단을 우선 고려
    paragraph_counter = {'count': 0}  # 딕셔너리로 감싸서 참조 전달
    
    def find_char_properties_with_context(obj, depth=0, paragraph_index=None):
        """위치 정보와 함께 charPr 찾기"""
        if depth > 10:
            return
            
        if isinstance(obj, dict):
            # hp:p (paragraph) 발견 시 위치 기록
            if 'hp:p' in obj:
                para_list = obj['hp:p'] if isinstance(obj['hp:p'], list) else [obj['hp:p']]
                for para_idx, para in enumerate(para_list):
                    if not isinstance(para, dict):
                        continue
                    
                    paragraph_count_inner = paragraph_counter['count'] + para_idx
                    is_early = paragraph_count_inner < MAX_EARLY_PARAGRAPHS
                    
                    # 문단 카운터 업데이트 (다음 문단을 위해)
                    if para_idx == len(para_list) - 1:
                        paragraph_counter['count'] += len(para_list)
                    
                    # hp:run에서 텍스트와 폰트 정보 추출
                    runs = para.get('hp:run', [])
                    if not isinstance(runs, list):
                        runs = [runs] if runs else []
                    
                    for run in runs:
                        if not isinstance(run, dict):
                            continue
                        
                        text = get_text_from_run(run)
                        is_heading = is_heading_pattern(text)
                        
                        # charPr 정보 가져오기
                        char_pr_id_ref = run.get('@charPrIDRef')
                        char_prs = None
                        
                        # charPr 직접 참조 또는 인라인
                        if 'hh:charPr' in run or 'charPr' in run:
                            char_prs = run.get('hh:charPr') or run.get('charPr')
                        elif char_pr_id_ref:
                            # ID로 참조된 경우, charPr_map에서 찾기 (추후 확장 가능)
                            pass
                        
                        if char_prs:
                            if not isinstance(char_prs, list):
                                char_prs = [char_prs] if char_prs else []
                            
                            for cp in char_prs:
                                if not isinstance(cp, dict):
                                    continue
                                
                                char_id = cp.get('@id')
                                height = cp.get('@height')
                                bold = cp.get('@bold', '0') == '1' or cp.get('@bold') is True
                                
                                if height:
                                    try:
                                        size = int(height) / 100  # 1000 -> 10pt
                                        
                                        # 위치 정보, 빈도, 패턴을 모두 포함
                                        font_info_list.append({
                                            'size': size,
                                            'position': paragraph_count_inner,
                                            'is_early': is_early,
                                            'bold': bold,
                                            'text': text,
                                            'is_heading_pattern': is_heading,
                                            'char_id': char_id
                                        })
                                        
                                        if char_id:
                                            char_pr_map[char_id] = size
                                    except:
                                        pass
            
            # 기존 방식도 유지 (호환성)
            if 'hh:charPr' in obj or 'charPr' in obj:
                char_prs = obj.get('hh:charPr') or obj.get('charPr')
                if isinstance(char_prs, list):
                    for cp in char_prs:
                        if isinstance(cp, dict):
                            char_id = cp.get('@id')
                            height = cp.get('@height')
                            if height:
                                try:
                                    size = int(height) / 100
                                    font_info_list.append({
                                        'size': size,
                                        'position': 999,  # 위치 정보 없음
                                        'is_early': False,
                                        'bold': cp.get('@bold', '0') == '1',
                                        'text': '',
                                        'is_heading_pattern': False,
                                        'char_id': char_id
                                    })
                                    if char_id:
                                        char_pr_map[char_id] = size
                                except:
                                    pass
            
            for value in obj.values():
                find_char_properties_with_context(value, depth + 1, paragraph_index)
        elif isinstance(obj, list):
            for item in obj:
                find_char_properties_with_context(item, depth + 1, paragraph_index)
    
    # 섹션들에서 charPr 찾기 (위치 정보 포함)
    sections = json_data.get('sections', [])
    for section in sections:
        content = section.get('content', {})
        paragraph_counter['count'] = 0
        find_char_properties_with_context(content)
    
    # settings에서도 찾기
    settings = json_data.get('settings', {})
    find_char_properties_with_context(settings)
    
    # _merged 데이터도 확인
    merged = json_data.get('_merged', {})
    if merged:
        header = merged.get('Contents/header.xml', {})
        find_char_properties_with_context(header)
    
    # 개선된 폰트 크기 분석
    if font_info_list:
        # 1. 폰트 크기별 빈도 계산
        size_frequency = {}
        for info in font_info_list:
            size = info['size']
            if size not in size_frequency:
                size_frequency[size] = {
                    'count': 0,
                    'early_count': 0,  # 초반 문단에서 사용된 횟수
                    'heading_pattern_count': 0,  # 제목 패턴과 일치한 횟수
                    'bold_count': 0,  # 볼드 사용 횟수
                    'max_score': 0  # 종합 점수
                }
            size_frequency[size]['count'] += 1
            if info['is_early']:
                size_frequency[size]['early_count'] += 1
            if info['is_heading_pattern']:
                size_frequency[size]['heading_pattern_count'] += 1
            if info['bold']:
                size_frequency[size]['bold_count'] += 1
        
        # 2. 각 크기에 대한 점수 계산 (제목일 가능성)
        for size, freq in size_frequency.items():
            # 점수 계산: 낮은 빈도 + 초반 위치 + 제목 패턴 + 볼드
            total_count = freq['count']
            score = 0
            
            # 빈도: 사용 빈도가 낮을수록 제목일 가능성 높음 (본문은 여러 번 반복)
            if total_count <= 5:  # 5회 이하면 높은 점수
                score += (6 - total_count) * 10
            elif total_count <= 20:
                score += 5
            # 20회 이상이면 본문일 가능성 높음
            
            # 초반 위치 가중치
            if freq['early_count'] > 0:
                score += freq['early_count'] * 5
            
            # 제목 패턴 가중치
            score += freq['heading_pattern_count'] * 15
            
            # 볼드 가중치
            score += freq['bold_count'] * 3
            
            freq['max_score'] = score
        
        # 3. 크기 순 정렬 및 제목 후보 선정
        unique_sizes = sorted(size_frequency.keys(), reverse=True)
        print(f"   [발견된 폰트 크기] {unique_sizes[:5]}pt")
        
        # 점수 기반으로 제목 후보 선정 (크기가 크고 점수가 높은 것)
        heading_candidates = []
        for size in unique_sizes:
            freq = size_frequency[size]
            # 크기가 12pt 이상이고 점수가 높으면 제목 후보
            if size >= 12 and freq['max_score'] > 0:
                heading_candidates.append((size, freq['max_score'], freq['count']))
        
        # 점수와 크기를 모두 고려하여 정렬
        heading_candidates.sort(key=lambda x: (x[1], x[0]), reverse=True)
        
        # 본문 크기: 가장 빈도가 높고 크기가 작은 것
        body_candidates = []
        for size in unique_sizes:
            freq = size_frequency[size]
            if freq['count'] >= 10:  # 본문은 여러 번 사용됨
                body_candidates.append((size, freq['count']))
        body_candidates.sort(key=lambda x: (x[1], -x[0]))  # 빈도 높고 크기 작은 것
        
        # 4. 규칙 설정
        if len(heading_candidates) >= 3:
            style_rule.heading1.font_size = int(heading_candidates[0][0])
            style_rule.heading2.font_size = int(heading_candidates[1][0])
            style_rule.heading3.font_size = int(heading_candidates[2][0])
        elif len(heading_candidates) >= 2:
            style_rule.heading1.font_size = int(heading_candidates[0][0])
            style_rule.heading2.font_size = int(heading_candidates[1][0])
            style_rule.heading3.font_size = int(heading_candidates[1][0] * 0.85) if heading_candidates[1][0] > 0 else 18
        elif len(heading_candidates) >= 1:
            h1_size = int(heading_candidates[0][0])
            style_rule.heading1.font_size = h1_size
            style_rule.heading2.font_size = int(h1_size * 0.85)
            style_rule.heading3.font_size = int(h1_size * 0.7)
        elif len(unique_sizes) >= 3:
            # 기존 방식 (점수 기반 판단 실패 시)
            style_rule.heading1.font_size = int(unique_sizes[0])
            style_rule.heading2.font_size = int(unique_sizes[1])
            style_rule.heading3.font_size = int(unique_sizes[2])
        elif len(unique_sizes) >= 1:
            default_size = int(unique_sizes[-1]) if body_candidates else int(unique_sizes[0])
            style_rule.heading1.font_size = int(default_size * 1.45)
            style_rule.heading2.font_size = int(default_size * 1.18)
            style_rule.heading3.font_size = default_size
            style_rule.body_text = FontRule("Malgun Gothic", default_size, False)
        
        # 본문 크기 설정
        if body_candidates:
            body_size = int(body_candidates[0][0])
            if not style_rule.body_text:
                style_rule.body_text = FontRule("Malgun Gothic", body_size, False)
        
        print(f"   [설정된 제목 크기] H1:{style_rule.heading1.font_size}pt, H2:{style_rule.heading2.font_size}pt, H3:{style_rule.heading3.font_size}pt")
        if heading_candidates:
            print(f"   [제목 후보] {[(int(s), int(sc), c) for s, sc, c in heading_candidates[:3]]}")
        if body_candidates:
            print(f"   [본문 후보] 크기:{int(body_candidates[0][0])}pt (빈도:{body_candidates[0][1]})")
    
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

    # 0) 폰트 테이블에서 ID → 이름 매핑 생성
    font_ref_map = {}
    
    def collect_font_table(obj, depth=0):
        if depth > 12:
            return
        if isinstance(obj, dict):
            for key in ['hh:fontfaces', 'fontfaces', 'Fonts', 'hh:fonts', 'fonts']:
                if key in obj:
                    table = obj[key]
                    items = []
                    if isinstance(table, dict):
                        for k2 in ['hh:fontface', 'fontface']:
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
                            fonts = it.get('hh:font', [])
                            if not isinstance(fonts, list):
                                fonts = [fonts] if fonts else []
                            for font in fonts:
                                if isinstance(font, dict):
                                    fid = font.get('@id')
                                    fname = font.get('@face')
                                    if fid is not None and fname:
                                        font_ref_map[str(fid)] = fname
            for v in obj.values():
                collect_font_table(v, depth + 1)
        elif isinstance(obj, list):
            for it in obj:
                collect_font_table(it, depth + 1)
    
    # merged 데이터에서 폰트 테이블 찾기
    merged = json_data.get('_merged', {})
    if merged:
        for k, v in merged.items():
            if 'header.xml' in k or 'DocInfo' in k or 'Styles' in k:
                collect_font_table(v)
    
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
    if merged:
        for k, v in merged.items():
            collect_char_pr(v)

    # charPr에서 폰트 이름/크기 확인
    def pt_from_height(h):
        try:
            return int(h) / 100
        except:
            return None
    
    def get_font_name_from_char_pr(cp):
        """charPr에서 폰트 이름 추출 (ID 매핑 포함)"""
        # 1. 직접 폰트 이름이 있는 경우
        name = cp.get('@face') or cp.get('@font')
        if name:
            return name
        
        # 2. hh:fontRef를 통해 ID 참조
        font_ref = cp.get('hh:fontRef')
        if isinstance(font_ref, dict):
            # 한글 폰트 우선 사용
            hangul_id = font_ref.get('@hangul')
            if hangul_id and str(hangul_id) in font_ref_map:
                return font_ref_map[str(hangul_id)]
            
            # 한글이 없으면 라틴
            latin_id = font_ref.get('@latin')
            if latin_id and str(latin_id) in font_ref_map:
                return font_ref_map[str(latin_id)]
            
            # 기타 문자군
            for key in ['@hanja', '@japanese', '@other', '@symbol', '@user']:
                char_id = font_ref.get(key)
                if char_id and str(char_id) in font_ref_map:
                    return font_ref_map[str(char_id)]
        
        # 3. @fontRef 직접 참조 (문자열 ID)
        font_ref_id = cp.get('@fontRef') or cp.get('@fontRefId')
        if font_ref_id and str(font_ref_id) in font_ref_map:
            return font_ref_map[str(font_ref_id)]
        
        return None

    seen_fonts = {}
    size_count_map = {}  # 크기별 빈도 추적
    
    for cp in char_pr_list:
        name = get_font_name_from_char_pr(cp)
        height_raw = cp.get('@height')
        if height_raw:
            height_int_raw = int(height_raw)
            # ⚠️ 필터링: 8pt 미만(800 미만)은 실제 폰트 크기가 아닐 가능성이 높음
            # 일반적으로 한글 문서의 폰트 크기는 8pt 이상
            if height_int_raw >= 800:  # 8pt 이상만 사용
                height = pt_from_height(height_raw)
                if height and height >= 8:  # 이중 체크
                    height_int = int(height)
                    if name or height:
                        key = name or 'Unknown'
                        seen_fonts.setdefault(key, set())
                        seen_fonts[key].add(height_int)
                        # 빈도 추적
                        size_count_map[height_int] = size_count_map.get(height_int, 0) + 1
        elif name:
            # 높이 정보가 없어도 폰트 이름은 기록
            key = name or 'Unknown'
            seen_fonts.setdefault(key, set())

    # 개선된 휴리스틱: 가장 큰 크기군을 Heading, 빈도가 높은 중간 크기를 Body로 매핑
    if seen_fonts:
        # 폰트 이름 우선 선택: 한글 사용자 문서에서는 대부분 동일 폰트 이름
        primary_font = max(seen_fonts.keys(), key=lambda n: (len(seen_fonts[n]), n))
        sizes = sorted(seen_fonts[primary_font]) if seen_fonts[primary_font] else [11]
        
        heading_size = sizes[-1]  # 가장 큰 크기 = 제목
        
        # 본문 크기 선택: 가장 작은 값이 아니라 빈도가 높고 정상 범위(8pt 이상)인 값
        body_candidates = []
        for size in sizes:
            if size >= 8:  # 8pt 이상만 본문 후보
                freq = size_count_map.get(size, 0)
                body_candidates.append((size, freq))
        
        if body_candidates:
            # 빈도가 높고 크기가 작은 것 우선 (본문 특성)
            body_candidates.sort(key=lambda x: (x[1], -x[0]), reverse=True)  # 빈도 높은 순, 같은 빈도면 작은 크기
            body_size = body_candidates[0][0]
        else:
            # 정상 범위가 없으면 중간값 선택 (단, 8pt 이상)
            mid_index = len(sizes) // 2
            body_size = max(sizes[mid_index] if mid_index < len(sizes) else sizes[0], 8)
        
        # 최종 안전장치: body_size가 8pt 미만이면 10pt로 설정
        if body_size < 8:
            body_size = 10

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
