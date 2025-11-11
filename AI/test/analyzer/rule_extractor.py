"""JSON에서 서식 규칙 추출"""
import re
from typing import Dict, Any, Optional, List
from analyzer.rules import (
    DocumentRules, FontRule, SpacingRule, IndentationRule, DateFormatRule, PunctuationRule,
    LayoutRule, StyleRule, HeadingStyle, NumberFormatRule, ReplacementRule
)
from config import DATE_PATTERNS, AI_RULE_EXTRACTION
from utils.template_extractor import TemplateExtractor


def extract_rules(json_data: Dict[str, Any], base_rules: Optional[Dict[str, Any]] = None) -> DocumentRules:
    """
    JSON 데이터에서 서식 규칙 추출
    
    Args:
        json_data: HWPX에서 변환된 JSON 데이터
        base_rules: 기본 규칙 딕셔너리 (폰트 추출 실패 시 fallback으로 사용)
        
    Returns:
        추출된 규칙 객체
    """
    # 폰트 규칙 추출
    font_rule = extract_font_rule(json_data, base_rules)
    
    # 띄어쓰기 규칙 추출
    spacing_rule = extract_spacing_rule(json_data)
    
    # 들여쓰기 규칙 추출
    indentation_rule = extract_indentation_rule(json_data)
    
    # 날짜 형식 추출
    date_format_rule = extract_date_format_rule(json_data, base_rules)
    
    # 문장부호 규칙 추출
    punctuation_rule = extract_punctuation_rule(json_data)
    
    # 레이아웃 규칙 추출
    layout_rule = extract_layout_rule(json_data)
    
    # 스타일 규칙 추출 (AI 사용 가능)
    if (AI_RULE_EXTRACTION.get("enabled", False) and 
        AI_RULE_EXTRACTION.get("api_key") and 
        AI_RULE_EXTRACTION.get("extract_rules", {}).get("styles", False)):
        try:
            from analyzer.ai_rule_extractor import AIRuleExtractor
            ai_extractor = AIRuleExtractor(
                api_key=AI_RULE_EXTRACTION["api_key"],
                base_url=AI_RULE_EXTRACTION["base_url"],
                model=AI_RULE_EXTRACTION["model"]
            )
            print("   [AI로 스타일 규칙 추출 중...]")
            style_rule = ai_extractor.extract_style_rule(json_data, base_rules)
            print("   [완료] AI로 스타일 규칙 추출 완료")
        except Exception as e:
            print(f"   [AI 추출 실패, 코드 방식 사용] {e}")
            style_rule = extract_style_rule(json_data)
    else:
        style_rule = extract_style_rule(json_data)
    
    # 숫자 포맷 규칙 추출
    number_format_rule = extract_number_format_rule(json_data)
    
    # 치환 규칙 추출 (AI 사용 가능)
    if (AI_RULE_EXTRACTION.get("enabled", False) and 
        AI_RULE_EXTRACTION.get("api_key") and 
        AI_RULE_EXTRACTION.get("extract_rules", {}).get("replacements", False)):
        try:
            from analyzer.ai_rule_extractor import AIRuleExtractor
            ai_extractor = AIRuleExtractor(
                api_key=AI_RULE_EXTRACTION["api_key"],
                base_url=AI_RULE_EXTRACTION["base_url"],
                model=AI_RULE_EXTRACTION["model"]
            )
            print("   [AI로 치환 규칙 추출 중...]")
            replacement_rule = ai_extractor.extract_replacement_rule(json_data, base_rules)
            print("   [완료] AI로 치환 규칙 추출 완료")
        except Exception as e:
            print(f"   [AI 추출 실패, 코드 방식 사용] {e}")
            replacement_rule = extract_replacement_rule(json_data)
    else:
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
    fonts_by_style, fonts_by_script, fonts_by_region = extract_multi_font_rules(json_data, base_rules)
    images_rules = extract_image_rules(json_data)

    if fonts_by_style:
        doc_rules.fonts_by_style = fonts_by_style
    if fonts_by_script:
        doc_rules.fonts_by_script = fonts_by_script
    if fonts_by_region:
        doc_rules.fonts_by_region = fonts_by_region
    if images_rules:
        doc_rules.images = images_rules
    
    # 템플릿 요소 추출 (고정 레이아웃 요소)
    try:
        template_extractor = TemplateExtractor()
        layout_elements = template_extractor.extract_from_json(json_data)
        # dict로 변환하여 저장
        from dataclasses import asdict
        doc_rules.template_elements = [asdict(elem) for elem in layout_elements]
    except Exception as e:
        # 템플릿 추출 실패해도 규칙 추출은 계속 진행
        doc_rules.template_elements = []
        import warnings
        warnings.warn(f"템플릿 요소 추출 실패: {e}")

    return doc_rules


def extract_font_rule(json_data: Dict[str, Any], base_rules: Optional[Dict[str, Any]] = None) -> FontRule:
    """폰트 정보 추출(보강): DocInfo/Styles/charPr에서 실제 폰트명 추정"""
    # base 규칙에서 기본 폰트 가져오기
    default_name = "Malgun Gothic"
    default_size = 11
    
    if base_rules:
        # base 규칙 구조: typography.body.font
        typography = base_rules.get('typography', {})
        if isinstance(typography, dict):
            body = typography.get('body', {})
            if isinstance(body, dict):
                base_font = body.get('font')
                if base_font:
                    default_name = base_font
    bold = False
    italic = False
    underline = False

    # 1) DocInfo/Fonts 테이블에서 fontRef(id)->name 매핑 수집
    font_ref_map = {}

    def collect_font_table(obj, depth=0):
        if depth > 15:  # 깊이 증가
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
                        # 흔한 구조: {'hh:font': [ {...}, {...} ]} 또는 {'hh:fontface': [ {...}, {...} ]}
                        for k2 in ['hh:font', 'font', 'hh:face', 'face', 'hh:fontface', 'fontface']:
                            if k2 in table:
                                val = table[k2]
                                if isinstance(val, list):
                                    items.extend(val)
                                elif isinstance(val, dict):
                                    items.append(val)
                    elif isinstance(table, list):
                        items.extend(table)
                    
                    # fontface 내부의 font도 처리
                    for it in items:
                        if isinstance(it, dict):
                            # 직접 font 정보가 있는 경우
                            fid = it.get('@id') or it.get('@faceid') or it.get('@faceID')
                            fname = it.get('@name') or it.get('@face')
                            if fid and fname:
                                # 언어별 중복 키 처리: HANGUL 우선
                                lang = it.get('@lang', '')
                                if str(fid) not in font_ref_map or lang == 'HANGUL':
                                    font_ref_map[str(fid)] = fname
                            
                            # fontface 내부의 hh:font 배열 처리
                            if 'hh:font' in it or 'font' in it:
                                font_list = it.get('hh:font') or it.get('font', [])
                                if isinstance(font_list, dict):
                                    font_list = [font_list]
                                if isinstance(font_list, list):
                                    # fontface의 lang 정보 확인
                                    parent_lang = it.get('@lang', '')
                                    for font in font_list:
                                        if isinstance(font, dict):
                                            fid = font.get('@id') or font.get('@faceid') or font.get('@faceID')
                                            fname = font.get('@name') or font.get('@face')
                                            if fid and fname:
                                                # 언어별 중복 키 처리: HANGUL 우선
                                                if str(fid) not in font_ref_map or parent_lang == 'HANGUL':
                                                    font_ref_map[str(fid)] = fname
            for v in obj.values():
                collect_font_table(v, depth + 1)
        elif isinstance(obj, list):
            for it in obj:
                collect_font_table(it, depth + 1)

    merged = json_data.get('merged', {})
    flattened = json_data.get('flattened', {})
    
    if merged:
        # DOCX 경로 우선: merged['styles'], merged['document']
        if 'styles' in merged:
            collect_font_table(merged['styles'])
        if 'document' in merged:
            collect_font_table(merged['document'])
        
        # HWPX 경로: DocInfo.xml, Styles.xml, Contents/header.xml 등
        for k, v in merged.items():
            if 'DocInfo' in k or 'Styles' in k or 'header.xml' in k or 'Fonts' in k:
                collect_font_table(v)
    
    # flattened 구조에서도 폰트 테이블 찾기
    if flattened:
        # flattened['fonts'] (HWPX Fonts.xml)
        if 'fonts' in flattened:
            collect_font_table(flattened['fonts'])
        # flattened['docInfo'] (HWPX DocInfo.xml)
        if 'docInfo' in flattened:
            collect_font_table(flattened['docInfo'])

    # 2) charPr ID 매핑 수집 (HWPX에서 charPrIDRef 참조 해석용)
    char_pr_map = {}  # {char_pr_id: {font_name, size_pt}}
    
    def collect_char_pr_definitions(obj, depth=0):
        """HWPX에서 charPr 정의 수집 (ID 매핑) - 더 광범위한 탐색"""
        if depth > 20:  # 깊이 증가
            return
        if isinstance(obj, dict):
            # charPr 정의 찾기 (hh:charPrs, charPrs, hp:charPr, hh:charProperties 등 다양한 형태)
            for key in ['hh:charPrs', 'charPrs', 'hp:charPrs', 'hh:charPr', 'hp:charPr', 'charPr', 'hh:charProperties', 'charProperties']:
                if key in obj:
                    char_prs = obj[key]
                    if isinstance(char_prs, dict):
                        # 단일 charPr 객체
                        cp_id = char_prs.get('@id') or char_prs.get('@charPrID') or char_prs.get('@charPrId')
                        if cp_id:
                            cp_id = str(cp_id)
                            # 폰트 이름 (더 많은 경로 시도)
                            face = (char_prs.get('@face') or char_prs.get('@font') or 
                                   char_prs.get('face') or char_prs.get('font'))
                            font_ref = (char_prs.get('@fontRef') or char_prs.get('@fontRefId') or 
                                       char_prs.get('@faceIDRef') or char_prs.get('@faceRef'))
                            
                            # hh:fontRef 구조 처리 (hh:fontRef/@hangul 등)
                            hh_font_ref = char_prs.get('hh:fontRef') or char_prs.get('fontRef', {})
                            if isinstance(hh_font_ref, dict):
                                # HANGUL 우선, 없으면 latin
                                font_ref_id = hh_font_ref.get('@hangul') or hh_font_ref.get('hangul') or hh_font_ref.get('@latin') or hh_font_ref.get('latin')
                                if font_ref_id:
                                    font_ref = str(font_ref_id)
                            
                            font_name = None
                            if face:
                                font_name = face
                            elif font_ref:
                                font_ref_str = str(font_ref)
                                font_name = font_ref_map.get(font_ref_str)
                            
                            # 크기 (더 많은 경로 시도)
                            height = (char_prs.get('@height') or char_prs.get('@sz') or 
                                      char_prs.get('height') or char_prs.get('sz'))
                            size_pt = None
                            if height:
                                try:
                                    size_pt = int(height) / 100
                                except:
                                    pass
                            
                            # font_name이 없어도 크기 정보만 있어도 저장
                            if font_name or size_pt:
                                if cp_id not in char_pr_map:  # 중복 방지
                                    char_pr_map[cp_id] = {
                                        'font': font_name,
                                        'size': size_pt
                                    }
                        char_prs = [char_prs]
                    if isinstance(char_prs, list):
                        for cp in char_prs:
                            if isinstance(cp, dict):
                                cp_id = (cp.get('@id') or cp.get('@charPrID') or 
                                        cp.get('@charPrId') or cp.get('id') or cp.get('charPrID'))
                                if cp_id:
                                    cp_id = str(cp_id)
                                    # 폰트 이름
                                    face = (cp.get('@face') or cp.get('@font') or 
                                           cp.get('face') or cp.get('font'))
                                    font_ref = (cp.get('@fontRef') or cp.get('@fontRefId') or 
                                               cp.get('@faceIDRef') or cp.get('@faceRef'))
                                    
                                    # hh:fontRef 구조 처리 (hh:fontRef/@hangul 등)
                                    hh_font_ref = cp.get('hh:fontRef') or cp.get('fontRef', {})
                                    if isinstance(hh_font_ref, dict):
                                        # HANGUL 우선, 없으면 latin
                                        font_ref_id = hh_font_ref.get('@hangul') or hh_font_ref.get('hangul') or hh_font_ref.get('@latin') or hh_font_ref.get('latin')
                                        if font_ref_id:
                                            font_ref = str(font_ref_id)
                                    
                                    font_name = None
                                    if face:
                                        font_name = face
                                    elif font_ref:
                                        font_ref_str = str(font_ref)
                                        font_name = font_ref_map.get(font_ref_str)
                                    
                                    # 크기
                                    height = (cp.get('@height') or cp.get('@sz') or 
                                             cp.get('height') or cp.get('sz'))
                                    size_pt = None
                                    if height:
                                        try:
                                            size_pt = int(height) / 100
                                        except:
                                            pass
                                    
                                    # font_name이 없어도 크기 정보만 있어도 저장 (font_ref도 저장)
                                    if font_name or size_pt or font_ref:
                                        if cp_id not in char_pr_map:  # 중복 방지
                                            char_pr_map[cp_id] = {
                                                'font': font_name,
                                                'size': size_pt,
                                                'font_ref': str(font_ref) if font_ref else None
                                            }
            
            # 재귀 탐색
            for v in obj.values():
                collect_char_pr_definitions(v, depth + 1)
        elif isinstance(obj, list):
            for it in obj:
                collect_char_pr_definitions(it, depth + 1)
    
    # charPr 정의 수집 (merged에서 + section 내부 + flattened + header의 refList)
    if merged:
        collect_char_pr_definitions(merged)
        # Contents/header.xml의 hh:head/hh:refList/hh:charPrs 경로
        header = merged.get('Contents/header.xml', {})
        if header:
            hh_head = header.get('hh:head', {})
            if hh_head:
                ref_list = hh_head.get('hh:refList', {})
                if ref_list:
                    collect_char_pr_definitions(ref_list)
        # section0.xml 등 섹션 내부에서도 찾기
        for key in merged.keys():
            if 'section' in key.lower() or 'Contents' in key:
                collect_char_pr_definitions(merged[key])
                # 섹션 내부의 refList도 확인
                section_data = merged[key]
                if isinstance(section_data, dict):
                    sec = section_data.get('hs:sec', {})
                    if sec:
                        ref_list = sec.get('hh:refList', {})
                        if ref_list:
                            collect_char_pr_definitions(ref_list)
    
    # flattened 구조에서도 charPr 정의 찾기
    if flattened:
        # flattened['sections'] 내부
        sections = flattened.get('sections', [])
        for section in sections:
            content = section.get('content', {})
            if content:
                collect_char_pr_definitions(content)
                # hs:sec 내부의 refList도 확인
                hs_sec = content.get('hs:sec', {})
                if hs_sec:
                    ref_list = hs_sec.get('hh:refList', {})
                    if ref_list:
                        collect_char_pr_definitions(ref_list)
    
    # paragraphStyle과 docDefault 수집 (HWPX 상속 체인용)
    para_style_map = {}  # {style_id: charPr}
    doc_default_charpr = None
    
    def collect_paragraph_styles(obj, depth=0):
        """HWPX paragraphStyle 수집"""
        nonlocal para_style_map, doc_default_charpr
        if depth > 15:
            return
        if isinstance(obj, dict):
            # hh:styles/hh:style 또는 styles/style
            if ('hh:styles' in obj or 'styles' in obj):
                styles = obj.get('hh:styles') or obj.get('styles', {})
                if isinstance(styles, dict):
                    style_list = styles.get('hh:style') or styles.get('style', [])
                    if isinstance(style_list, dict):
                        style_list = [style_list]
                    if isinstance(style_list, list):
                        for style in style_list:
                            if isinstance(style, dict):
                                style_id = style.get('@id') or style.get('@styleId')
                                if style_id:
                                    # charPr 추출
                                    char_pr = None
                                    for key in ['hh:charPr', 'charPr', 'hp:charPr']:
                                        if key in style:
                                            char_pr = style[key]
                                            if isinstance(char_pr, list) and char_pr:
                                                char_pr = char_pr[0]
                                            break
                                    if isinstance(char_pr, dict):
                                        para_style_map[style_id] = char_pr
            
            # docDefault 찾기
            if 'hh:docDefault' in obj or 'docDefault' in obj:
                doc_default = obj.get('hh:docDefault') or obj.get('docDefault', {})
                if isinstance(doc_default, dict):
                    for key in ['hh:charPr', 'charPr', 'hp:charPr']:
                        if key in doc_default:
                            doc_default_charpr = doc_default[key]
                            if isinstance(doc_default_charpr, list) and doc_default_charpr:
                                doc_default_charpr = doc_default_charpr[0]
                            break
            
            # 재귀 탐색
            for v in obj.values():
                collect_paragraph_styles(v, depth + 1)
        elif isinstance(obj, list):
            for it in obj:
                collect_paragraph_styles(it, depth + 1)
    
    if merged:
        collect_paragraph_styles(merged)
    
    # flattened 구조에서도 paragraphStyle 찾기
    if flattened:
        # flattened['styles'] (HWPX Styles.xml)
        if 'styles' in flattened:
            collect_paragraph_styles(flattened['styles'])
        # flattened['docInfo']에서도 찾기
        if 'docInfo' in flattened:
            collect_paragraph_styles(flattened['docInfo'])
    
    def build_charpr_index(json_data: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
        """charPr 정의를 ID→속성 매핑으로 수집 (이미 수집된 char_pr_map 활용)"""
        return char_pr_map
    
    def compute_charpr_for_run(run: Dict[str, Any], para_style_id: Optional[str] = None) -> Dict[str, Any]:
        """상속 체인 해석: inline > charPrIDRef > paragraphStyle > docDefault"""
        result = {}
        charpr_idx = build_charpr_index(json_data)
        
        # 4) docDefault (최저 우선순위)
        if doc_default_charpr and isinstance(doc_default_charpr, dict):
            face = doc_default_charpr.get('@face') or doc_default_charpr.get('@font')
            font_ref = doc_default_charpr.get('@fontRef') or doc_default_charpr.get('@fontRefId') or doc_default_charpr.get('@faceIDRef')
            height = doc_default_charpr.get('@height')
            
            if face:
                result['font'] = face
            elif font_ref and font_ref in font_ref_map:
                result['font'] = font_ref_map.get(font_ref)
            if height:
                try:
                    result['size'] = int(height) / 100
                except:
                    pass
        
        # 3) paragraphStyle
        if para_style_id and para_style_id in para_style_map:
            para_charpr = para_style_map[para_style_id]
            face = para_charpr.get('@face') or para_charpr.get('@font')
            font_ref = para_charpr.get('@fontRef') or para_charpr.get('@fontRefId') or para_charpr.get('@faceIDRef')
            height = para_charpr.get('@height')
            
            if face:
                result['font'] = face
            elif font_ref and font_ref in font_ref_map:
                result['font'] = font_ref_map.get(font_ref)
            if height:
                try:
                    result['size'] = int(height) / 100
                except:
                    pass
        
        # 2) charPrIDRef 참조
        char_pr_id_ref = run.get('@charPrIDRef') or run.get('@charPrRef')
        if char_pr_id_ref:
            char_pr_id_ref = str(char_pr_id_ref)
            if char_pr_id_ref in charpr_idx:
                cp_info = charpr_idx[char_pr_id_ref]
                # 폰트 이름이 없으면 font_ref_map에서 다시 시도
                if not cp_info.get('font') and cp_info.get('font_ref'):
                    font_ref_str = str(cp_info.get('font_ref'))
                    if font_ref_str in font_ref_map:
                        result['font'] = font_ref_map[font_ref_str]
                elif cp_info.get('font'):
                    result['font'] = cp_info['font']
                if cp_info.get('size'):
                    result['size'] = cp_info['size']
        
        # 1) inline charPr (최고 우선순위)
        for key in ['hh:charPr', 'charPr', 'hp:charPr']:
            if key in run:
                inline_cp = run[key]
                if isinstance(inline_cp, list) and inline_cp:
                    inline_cp = inline_cp[0]
                if isinstance(inline_cp, dict):
                    face = inline_cp.get('@face') or inline_cp.get('@font')
                    font_ref = inline_cp.get('@fontRef') or inline_cp.get('@fontRefId') or inline_cp.get('@faceIDRef')
                    height = inline_cp.get('@height')
                    
                    if face:
                        result['font'] = face
                    elif font_ref and font_ref in font_ref_map:
                        result['font'] = font_ref_map.get(font_ref)
                    if height:
                        try:
                            result['size'] = int(height) / 100
                        except:
                            pass
                break
        
        return result
    
    # 3) 폰트 참조와 크기 수집 (HWPX + DOCX 구조 모두 처리)
    font_freq = {}
    size_samples = []

    def pt_from_height(h):
        try:
            return int(h) / 100
        except Exception:
            return None

    def collect_char_pr_with_computed(obj, para_style_id=None, depth=0):
        """HWPX 구조에서 폰트 수집 (computed.charPr 사용)"""
        if depth > 15:
            return
        if isinstance(obj, dict):
            # hp:run 찾기
            if 'hp:run' in obj:
                runs = obj['hp:run']
                if isinstance(runs, dict):
                    runs = [runs]
                if isinstance(runs, list):
                    for run in runs:
                        if isinstance(run, dict):
                            # computed.charPr 생성
                            computed = compute_charpr_for_run(run, para_style_id)
                            if computed.get('font'):
                                font_freq[computed['font']] = font_freq.get(computed['font'], 0) + 1
                            if computed.get('size'):
                                size_samples.append(computed['size'])
            
            # paragraph style ID 추출 (paraPrIDRef)
            current_para_style_id = obj.get('@paraPrIDRef') or obj.get('@styleIDRef') or para_style_id
            
            # 직접 charPr 찾기 (fallback)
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
                            font_ref = it.get('@fontRef') or it.get('@fontRefId') or it.get('@faceIDRef')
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
            
            # 재귀 탐색 (para_style_id 전달)
            for v in obj.values():
                collect_char_pr_with_computed(v, current_para_style_id, depth + 1)
        elif isinstance(obj, list):
            for it in obj:
                collect_char_pr_with_computed(it, para_style_id, depth + 1)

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

    # HWPX Normal 스타일 폰트 정보 저장 (fallback용)
    normal_style_font_name = None
    normal_style_font_size = None

    def find_hwpx_normal_style(obj, depth=0):
        """HWPX Styles.xml에서 Normal 스타일(@id='a') 찾기"""
        nonlocal normal_style_font_name, normal_style_font_size
        if depth > 15:
            return
        
        if isinstance(obj, dict):
            # HWPX 스타일 구조: hh:styles/hh:style[@id='a'] 또는 styles/style[@id='a']
            style_id = obj.get('@id') or obj.get('@styleId')
            if style_id == 'a':  # Normal 스타일
                # charPr에서 폰트 정보 찾기
                char_pr = None
                for key in ['hh:charPr', 'charPr', 'hp:charPr']:
                    if key in obj:
                        char_pr = obj[key]
                        if isinstance(char_pr, list) and char_pr:
                            char_pr = char_pr[0]
                        break
                
                if isinstance(char_pr, dict):
                    # 폰트 이름 추출
                    face = char_pr.get('@face') or char_pr.get('@font')
                    font_ref = char_pr.get('@fontRef') or char_pr.get('@fontRefId')
                    
                    if face:
                        normal_style_font_name = face
                        # Normal 스타일 폰트는 매우 높은 가중치로 수집
                        font_freq[face] = font_freq.get(face, 0) + 30
                    elif font_ref and font_ref in font_ref_map:
                        font_name = font_ref_map.get(font_ref)
                        normal_style_font_name = font_name
                        # Normal 스타일 폰트는 매우 높은 가중치로 수집
                        font_freq[font_name] = font_freq.get(font_name, 0) + 30
                    
                    # 폰트 크기 추출
                    height = char_pr.get('@height')
                    if height:
                        size_pt = pt_from_height(height)
                        if size_pt:
                            normal_style_font_size = size_pt
                            # Normal 스타일 크기도 수집
                            size_samples.append(size_pt)
                
                return  # 찾았으면 더 이상 탐색하지 않음
            
            # 재귀 탐색
            for key in ['hh:styles', 'styles', 'hh:style', 'style']:
                if key in obj:
                    val = obj[key]
                    if isinstance(val, list):
                        for item in val:
                            find_hwpx_normal_style(item, depth + 1)
                    elif isinstance(val, dict):
                        find_hwpx_normal_style(val, depth + 1)
            
            # 모든 값에 대해 재귀 탐색
            for v in obj.values():
                find_hwpx_normal_style(v, depth + 1)
        elif isinstance(obj, list):
            for item in obj:
                find_hwpx_normal_style(item, depth + 1)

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
        else:
            # HWPX 스타일 구조일 수 있음 - 재귀 탐색
            find_hwpx_normal_style(styles)
        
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

    # merged['Styles.xml']에서도 HWPX Normal 스타일 찾기
    if merged:
        styles_xml = merged.get('Styles.xml', {})
        if styles_xml:
            find_hwpx_normal_style(styles_xml)
    
    # 섹션에서 폰트 수집 (HWPX + DOCX 모두 처리)
    for section in json_data.get('sections', []):
        content = section.get('content', {})
        
        # DOCX 구조 감지: paragraphs가 있으면 DOCX
        if 'paragraphs' in content:
            collect_docx_fonts(content)
        else:
            # HWPX 구조 (computed.charPr 사용)
            collect_char_pr_with_computed(content)
    
    # merged 데이터도 처리
    if merged:
        for v in merged.values():
            # DOCX인지 HWPX인지 확인 후 처리
            if isinstance(v, dict) and 'paragraphs' in v:
                collect_docx_fonts(v)
            else:
                collect_char_pr_with_computed(v)

    # 3) 최빈 폰트와 최빈/최소 크기로 기본 폰트 추정
    name = default_name
    used_base_font = False
    
    # 폰트 사용 통계 출력 (다폰트 사용 확인)
    if font_freq and len(font_freq) > 1:
        total_count = sum(font_freq.values())
        sorted_fonts = sorted(font_freq.items(), key=lambda x: x[1], reverse=True)
        print(f"[폰트 사용 통계] 총 {len(font_freq)}개 폰트 발견:")
        for font_name, count in sorted_fonts[:5]:  # 상위 5개만 출력
            percentage = (count / total_count) * 100
            print(f"  - {font_name}: {count}회 ({percentage:.1f}%)")
    
    # 디버깅: charPr 정의 수집 상태 출력
    if not font_freq and char_pr_map:
        print(f"[디버깅] charPr 정의 {len(char_pr_map)}개 발견, 폰트 매핑: {len(font_ref_map)}개")
        # charPrIDRef를 사용하는데 폰트를 찾지 못한 경우
        if len(char_pr_map) > 0:
            print(f"  [charPr 샘플] {list(char_pr_map.items())[:3]}")
    
    if font_freq:
        name = max(font_freq.keys(), key=lambda k: font_freq[k])
    elif normal_style_font_name:
        # charPr에서 폰트를 찾지 못했지만 Normal 스타일에서 폰트를 찾은 경우 (fallback)
        name = normal_style_font_name
    else:
        # 폰트를 전혀 찾지 못한 경우 - base 규칙 폰트 사용
        if base_rules and name != "Malgun Gothic":
            used_base_font = True
            print(f"[참고] 폰트 추출 실패 → base 규칙 폰트 사용: {name}")
            # 디버깅 정보
            if len(char_pr_map) == 0:
                print(f"  [원인] charPr 정의를 찾지 못했습니다 (charPrIDRef 참조 불가)")
            elif len(font_ref_map) == 0:
                print(f"  [원인] Fonts.xml이 없어 fontRef 매핑 불가 (charPr 정의 {len(char_pr_map)}개 발견)")
            else:
                print(f"  [원인] charPr 정의 {len(char_pr_map)}개, fontRef 매핑 {len(font_ref_map)}개 발견했으나 폰트 이름 추출 실패")
    
    size = default_size
    if size_samples:
        try:
            # 본문 기본 크기: 중앙값에 가깝게 선택(없으면 최소)
            sorted_sizes = sorted(int(s) for s in size_samples)
            size = sorted_sizes[len(sorted_sizes)//2]
        except Exception:
            size = int(size_samples[0])
    elif normal_style_font_size:
        # charPr에서 크기를 찾지 못했지만 Normal 스타일에서 크기를 찾은 경우 (fallback)
        size = normal_style_font_size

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


def clean_for_date(text: str) -> str:
    """날짜 추출을 위한 텍스트 정리: URL/이메일/네임스페이스/태그 제거"""
    # URL 패턴 제거
    text = re.sub(r'https?://\S+|www\.\S+', ' ', text)
    # 이메일 패턴 제거
    text = re.sub(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b', ' ', text)
    # 네임스페이스 패턴 제거 (prefix:name 형태)
    text = re.sub(r'\b[a-zA-Z_][\w\-]*:[\w\-]+\b', ' ', text)
    # HTML/XML 태그 제거
    text = re.sub(r'<[^>]+>', ' ', text)
    # 연속 공백 정리
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def normalize_date_token(date_str: str) -> str:
    """날짜 문자열 동치화: 후행 점, 0패딩, 공백 정규화"""
    s = date_str.strip()
    # 후행 점 제거
    s = re.sub(r'\s*\.$', '', s)
    # 점 뒤 공백 정규화 (2025.10.3 -> 2025. 10. 3)
    s = re.sub(r'\.(?=\d)', '. ', s)
    # 연속 공백 정리
    s = re.sub(r'\s+', ' ', s)
    # 0패딩 제거 (03 -> 3, 단 0은 유지)
    s = re.sub(r'\b0+(\d)\b', r'\1', s)
    # 하이픈/슬래시 주변 공백 제거
    s = re.sub(r'\s*[-/]\s*', lambda m: m.group(0).strip(), s)
    return s


def extract_date_format_rule(json_data: Dict[str, Any], base_rules: Optional[Dict[str, Any]] = None) -> DateFormatRule:
    """날짜 형식 추출 (정규화 전처리 적용)"""
    from collections import Counter
    
    all_text = ""
    
    # 텍스트에서 날짜 패턴 찾기
    sections = json_data.get('sections', [])
    for section in sections:
        content = section.get('content', {})
        text = extract_text_from_content(content)
        all_text += " " + text
        
    # 텍스트 정리 (URL/네임스페이스 제거)
    cleaned_text = clean_for_date(all_text)
    
    # 날짜 패턴 정의 (더 유연한 패턴)
    date_patterns = [
        r'\b\d{4}\.\s?\d{1,2}\.\s?\d{1,2}\.?\b',     # YYYY.M.D. 또는 YYYY. M. D.
        r'\b\d{4}\.\s?\d{1,2}\.?\b',                  # YYYY.M (연도+월만)
        r'\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b',          # YYYY-MM-DD 또는 YYYY/MM/DD
        r'\b\d{4}[-/]\d{1,2}\b',                      # YYYY-MM (연도+월만)
        r'\b\d{4}년\s?\d{1,2}월\s?\d{1,2}일\b',      # YYYY년 M월 D일
        r'\b\d{4}년\s?\d{1,2}월\b',                  # YYYY년 M월 (연도+월만)
        r'\b\d{1,2}월\s?\d{1,2}일\b',                # M월 D일
        r'\b\d{4}\.\s?\d{1,2}\.\s?\d{1,2}\b',        # YYYY.M.D (점 없이)
    ]
    
    # 패턴 매칭 및 정규화
    tokens = []
    seen = set()  # 중복 제거
    for pattern in date_patterns:
        for match in re.finditer(pattern, cleaned_text):
            raw_token = match.group(0)
            token = normalize_date_token(raw_token)
            # 유효성 체크: 연도만 있는 경우는 제외 (너무 일반적)
            if token and len(token) < 50:
                # 연도만 있는 경우는 제외 (4자리 숫자만)
                if re.match(r'^\d{4}$', token.strip()):
                    continue
                # 토큰을 정규화한 후 중복 체크
                token_key = token.strip()
                if token_key and token_key not in seen:
                    tokens.append(token)
                    seen.add(token_key)
    
    if not tokens:
        # base 규칙에서 날짜 형식 가져오기
        date_format = ""
        patterns = []
        
        if base_rules:
            # 1) format.date.primary (집계된 규칙 형식)
            format_section = base_rules.get('format', {})
            if isinstance(format_section, dict):
                date_section = format_section.get('date', {})
                if isinstance(date_section, dict):
                    # primary 포맷 가져오기
                    date_format = date_section.get('primary', '')
                    if not date_format:
                        # 하위 호환성: format 키 확인
                        date_format = date_section.get('format', '')
                    
                    # alternates도 가져오기
                    alternates = date_section.get('alternates', [])
                    if alternates:
                        patterns = alternates[:10]  # 최대 10개만
                    
                    # patterns도 확인 (하위 호환성)
                    if not patterns and 'patterns' in date_section:
                        patterns_list = date_section.get('patterns', [])
                        if isinstance(patterns_list, list):
                            patterns = patterns_list[:10]
            
            # 2) patterns.date.canonical (base_public_v4.json 형식)
            if not date_format:
                patterns_section = base_rules.get('patterns', {})
                if isinstance(patterns_section, dict):
                    date_section = patterns_section.get('date', {})
                    if isinstance(date_section, dict):
                        # canonical 포맷 가져오기
                        date_format = date_section.get('canonical', '')
                        
                        # range도 patterns에 추가
                        if 'range' in date_section:
                            range_list = date_section.get('range', [])
                            if isinstance(range_list, list):
                                patterns.extend(range_list[:5])  # 최대 5개만
        
        if date_format:
            print(f"   [참고] 날짜 패턴을 찾지 못했습니다. base 규칙을 사용합니다: {date_format}")
        else:
            print(f"   [참고] 날짜 패턴을 찾지 못했습니다. base 규칙도 없습니다.")
        
        return DateFormatRule(format=date_format, patterns=patterns)
    
    # 동치화된 토큰 카운트
    token_counter = Counter(tokens)
    primary_token = token_counter.most_common(1)[0][0]
    
    # 대체 형식 추출 (2개 이상 등장한 것만)
    alternates = [token for token, count in token_counter.items() 
                  if token != primary_token and count >= 2]
    
    # 그룹별 카운트
    group_counts = {'dot': 0, 'hangul': 0, 'slash': 0, 'dash': 0}
    for token in tokens:
        if re.match(r'\d{4}\.', token):
            group_counts['dot'] += 1
        elif '년' in token and '월' in token:
            group_counts['hangul'] += 1
        elif '/' in token:
            group_counts['slash'] += 1
        elif '-' in token:
            group_counts['dash'] += 1
    
    # 대표 포맷 결정
    date_format = classify_date_format(primary_token)
    
    print(f"   [날짜 패턴 그룹] 점표기:{group_counts['dot']}, 년월일:{group_counts['hangul']}, 슬래시:{group_counts['slash']}, 대시:{group_counts['dash']}")
    print(f"   [선택된 포맷] {primary_token} ({token_counter[primary_token]}회), 포맷: {date_format}")
    if alternates:
        print(f"   [대체 포맷] {alternates[:3]}")
    
    return DateFormatRule(
        format=date_format,
        patterns=list(set(tokens[:20]))  # 최대 20개 샘플만 저장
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


def iter_paragraph_like_nodes(section_content: Dict[str, Any]):
    """문단처럼 보이는 노드 탐색: hp:p → hp:tbl//hp:tc → hp:shape//hp:tx"""
    # DOCX 구조: paragraphs 배열
    if 'paragraphs' in section_content:
        for para in section_content.get('paragraphs', []):
            if isinstance(para, dict):
                yield para, 'paragraph'
    
    # HWPX 구조: hp:p 직접
    def find_hp_p(obj, depth=0):
        if depth > 15:
            return
        if isinstance(obj, dict):
            if 'hp:p' in obj:
                p_list = obj['hp:p']
                if isinstance(p_list, list):
                    for p in p_list:
                        if isinstance(p, dict):
                            yield p, 'paragraph'
                elif isinstance(p_list, dict):
                    yield p_list, 'paragraph'
            # 표 내부: hp:tbl -> hp:tr -> hp:tc -> hp:p
            if 'hp:tbl' in obj:
                tbl = obj['hp:tbl']
                if isinstance(tbl, list):
                    for t in tbl:
                        if isinstance(t, dict):
                            for row in t.get('hp:tr', []):
                                if isinstance(row, dict):
                                    for cell in row.get('hp:tc', []):
                                        if isinstance(cell, dict):
                                            for p in find_hp_p(cell, depth+1):
                                                yield p[0], 'table_cell'
            # 도형 텍스트: hp:shape -> hp:tx -> hp:p
            if 'hp:shape' in obj:
                shape = obj['hp:shape']
                if isinstance(shape, list):
                    for s in shape:
                        if isinstance(s, dict):
                            tx = s.get('hp:tx')
                            if isinstance(tx, dict):
                                for p in find_hp_p(tx, depth+1):
                                    yield p[0], 'shape_text'
            
            # 재귀 탐색
            for v in obj.values():
                yield from find_hp_p(v, depth+1)
        elif isinstance(obj, list):
            for item in obj:
                yield from find_hp_p(item, depth+1)
    
    # HWPX 섹션에서 탐색
    if 'hs:sec' in section_content:
        yield from find_hp_p(section_content['hs:sec'])
    elif 'paragraphs' not in section_content:
        yield from find_hp_p(section_content)


def paragraph_text(para: Dict[str, Any]) -> str:
    """문단 텍스트 추출 (hp:run//hp:t 또는 직접 텍스트)"""
    # DOCX 구조
    if 'text' in para:
        return para['text'].strip()
    
    # DOCX runs
    if 'runs' in para:
        runs = para['runs']
        if isinstance(runs, list):
            texts = []
            for run in runs:
                if isinstance(run, dict):
                    text = run.get('text', '')
                    if text:
                        texts.append(text)
            return ' '.join(texts).strip()
    
    # HWPX 구조: hp:run -> hp:t
    def extract_from_hp_p(p_obj, depth=0):
        if depth > 10:
            return ""
        texts = []
        if isinstance(p_obj, dict):
            # hp:run에서 텍스트 추출
            runs = p_obj.get('hp:run', [])
            if isinstance(runs, list):
                for run in runs:
                    if isinstance(run, dict):
                        # hp:t 직접
                        t = run.get('hp:t')
                        if isinstance(t, str):
                            texts.append(t)
                        elif isinstance(t, dict):
                            # #text 키
                            t_text = t.get('#text', '')
                            if t_text:
                                texts.append(t_text)
            # 재귀 탐색
            for v in p_obj.values():
                if isinstance(v, (dict, list)):
                    texts.append(extract_from_hp_p(v, depth+1))
        elif isinstance(p_obj, list):
            for item in p_obj:
                texts.append(extract_from_hp_p(item, depth+1))
        return ' '.join(texts).strip()
    
    return extract_from_hp_p(para).strip()


def detect_heading_level(line: str, patterns: Dict[str, str]) -> Optional[str]:
    """라인 시작 토큰에서 번호 스타일 감지"""
    line_stripped = line.lstrip()
    for style, pattern in patterns.items():
        if re.match(pattern, line_stripped):
            return style
    return None


def _extract_heading_number_style_by_level(json_data: Dict[str, Any]) -> Optional[Dict[str, str]]:
    """제목 번호 스타일을 단계별로 추출 (표/도형/텍스트박스 지원)"""
    # 레벨별 스타일 카운트: {level: {style: count}}
    level_styles = {}
    
    # 번호 스타일 패턴 정의 (확장)
    patterns = {
        'roman_upper': r'^[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+[.)]?\s*',  # 로마 숫자 + 점/괄호
        'roman_lower': r'^[ⅰⅱⅲⅳⅴⅵⅶⅷⅸⅹ]+[.)]?\s*',  # 소문자 로마 숫자
        'dot': r'^\d+[.)]?\s*',  # 아라비아 숫자 + 점/괄호
        'hangul': r'^[가-힣][.)]?\s*',  # 한글 자모 + 점 (가-힣 확장)
        'paren_digit': r'^\(\d+\)\s*',  # 괄호형 (1)
        'paren_hangul': r'^\([가-힣]+\)\s*',  # 괄호형 (가)
        'circled': r'^[①-⑳]\s*',  # 원숫자
        'bullet': r'^[•∙·\-–—○●■□▪▫◦]\s*',  # 불릿
    }
    
    # 모든 섹션에서 문단 유사 노드 탐색
    sections = json_data.get('sections', [])
    for section in sections:
        content = section.get('content', {})
        
        # 문단 유사 노드 순회 (paragraphs > table cells > shape text)
        for para, para_type in iter_paragraph_like_nodes(content):
            text = paragraph_text(para)
            if not text or len(text) < 2:
                continue
            
            # 레벨 정보 추출
            level = None
            
            # DOCX: list.ilvl 우선
            if 'list' in para:
                list_info = para.get('list', {})
                if list_info:
                    ilvl = list_info.get('ilvl', '0')
                    try:
                        level = int(ilvl)
                    except (ValueError, TypeError):
                        level = 0
            
            # DOCX: 들여쓰기로 추정
            if level is None and 'para' in para:
                para_info = para.get('para', {})
                indent = para_info.get('indent', {})
                left_indent = indent.get('left', 0)
                if left_indent > 0:
                    level = int(left_indent / 720)  # 720 twips = 1레벨
                else:
                    level = 0
            
            # HWPX: 들여쓰기 공백으로 추정 (fallback)
            if level is None:
                indent_count = len(text) - len(text.lstrip())
                level = indent_count // 2  # 공백 2개당 1레벨
            
            # 레벨별 스타일 카운트 초기화
            if level not in level_styles:
                level_styles[level] = {style: 0 for style in patterns.keys()}
            
            # 텍스트 시작 부분에서 번호 패턴 매칭
            detected_style = detect_heading_level(text, patterns)
            if detected_style:
                level_styles[level][detected_style] += 1
    
    # HWPX fallback: 텍스트 줄 단위 분석 (문단 구조가 없는 경우)
    if not level_styles:
        all_text_lines = []
        for section in sections:
            content = section.get('content', {})
            text = extract_text_from_content(content)
            # 정리
            text = clean_for_date(text)
            lines = text.split('\n')
            all_text_lines.extend([(i, line.strip()) for i, line in enumerate(lines) 
                                 if line.strip() and len(line.strip()) > 1 and len(line.strip()) < 200])
        
        # 들여쓰기 공백으로 레벨 추정
        for idx, line in all_text_lines:
            # 들여쓰기 공백 수로 레벨 추정
            indent_count = len(line) - len(line.lstrip())
            level = indent_count // 2
            
            if level not in level_styles:
                level_styles[level] = {style: 0 for style in patterns.keys()}
            
            # 번호 패턴 매칭
            detected_style = detect_heading_level(line, patterns)
            if detected_style:
                level_styles[level][detected_style] += 1
    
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

def _extract_fonts_by_role(json_data: Dict[str, Any], font_ref_map: Dict[str, str]) -> Dict[str, Dict[str, Any]]:
    """
    역할별(제목/본문/표 헤더/캡션) 폰트 추출
    Returns: {role: {font_name: count, ...}}
    """
    role_fonts = {
        'heading': {},      # 제목
        'body': {},         # 본문
        'table_header': {}, # 표 헤더
        'table_body': {},   # 표 본문
        'caption': {}       # 캡션
    }
    
    def pt_from_height(h):
        try:
            return int(h) / 100
        except:
            return None
    
    def get_font_name(char_pr: Dict[str, Any]) -> Optional[str]:
        """charPr에서 폰트 이름 추출"""
        face = char_pr.get('@face') or char_pr.get('@font')
        if face:
            return face
        font_ref = char_pr.get('@fontRef') or char_pr.get('@fontRefId')
        if font_ref and font_ref in font_ref_map:
            return font_ref_map.get(font_ref)
        return None
    
    def is_heading_paragraph(para: Dict[str, Any], text: str) -> bool:
        """제목 문단인지 판단"""
        if not text or not text.strip():
            return False
        
        # DOCX: pStyleDef 확인
        if 'pStyleDef' in para:
            style = para.get('pStyleDef', {})
            style_name = style.get('name', '').lower()
            if any(x in style_name for x in ['heading', 'title', '제목']):
                return True
        
        # 패턴 기반 제목 판단
        text_stripped = text.strip()
        # 숫자로 시작하는 제목 (1., 2. 등)
        if re.match(r'^\d+[\.)]\s+', text_stripped):
            return True
        # 로마 숫자로 시작
        if re.match(r'^[ⅠⅡⅢⅣⅤⅥⅦⅧⅨ]+[\.)]\s+', text_stripped):
            return True
        
        # 폰트 크기가 큰 경우 (본문보다 20% 이상 큰 경우)
        runs = para.get('runs', [])
        if runs:
            sizes = []
            for run in runs:
                if isinstance(run, dict):
                    style = run.get('style', {})
                    if isinstance(style, dict):
                        size_pt = style.get('size_pt')
                        if size_pt:
                            try:
                                sizes.append(float(size_pt))
                            except:
                                pass
            
            if sizes:
                avg_size = sum(sizes) / len(sizes)
                # 본문 폰트 크기 추정 (가장 작은 크기)
                all_sizes = []
                for section in json_data.get('sections', []):
                    content = section.get('content', {})
                    paras = content.get('paragraphs', [])
                    for p in paras:
                        if isinstance(p, dict):
                            rs = p.get('runs', [])
                            for r in rs:
                                if isinstance(r, dict):
                                    s = r.get('style', {})
                                    if isinstance(s, dict):
                                        sz = s.get('size_pt')
                                        if sz:
                                            try:
                                                all_sizes.append(float(sz))
                                            except:
                                                pass
                
                if all_sizes:
                    body_size = min(all_sizes)
                    if avg_size >= body_size * 1.2:  # 20% 이상 크면 제목
                        return True
        
        return False
    
    def is_table_header_cell(cell: Dict[str, Any]) -> bool:
        """표 헤더 셀인지 판단 (첫 번째 행 또는 bold 속성)"""
        # HWPX: hp:tr의 첫 번째 hp:tc 또는 bold 속성
        if cell.get('@bold') == '1' or cell.get('bold'):
            return True
        return False
    
    # DOCX 구조 처리
    sections = json_data.get('sections', [])
    for section in sections:
        content = section.get('content', {})
        
        # DOCX: paragraphs가 있으면 DOCX 구조
        if 'paragraphs' in content:
            paragraphs = content.get('paragraphs', [])
            
            for para in paragraphs:
                if not isinstance(para, dict):
                    continue
                
                text = para.get('text', '').strip()
                runs = para.get('runs', [])
                
                # 표 내부인지 확인 (para에 직접 표시되지 않을 수 있으므로 텍스트 위치로 추정)
                is_in_table = False  # 실제로는 표 구조 분석 필요
                
                # 역할 판단
                role = 'body'
                if is_heading_paragraph(para, text):
                    role = 'heading'
                elif is_in_table:
                    role = 'table_body'  # 표 헤더 판단은 별도 로직 필요
                
                # 각 run에서 폰트 추출
                for run in runs:
                    if not isinstance(run, dict):
                        continue
                    
                    style = run.get('style', {})
                    if not isinstance(style, dict):
                        continue
                    
                    font_info = style.get('font', {})
                    if isinstance(font_info, dict):
                        font_name = font_info.get('eastAsia') or font_info.get('ascii') or font_info.get('name')
                        if font_name:
                            role_fonts[role][font_name] = role_fonts[role].get(font_name, 0) + 1
        else:
            # HWPX 구조: 섹션 content에서 직접 처리
            pass  # 아래 HWPX 처리에서 처리됨
    
    # HWPX 구조 처리: 섹션과 merged 모두에서 처리
    merged = json_data.get('merged', {})
    
    def collect_hwpx_char_pr(obj, role_context='body', depth=0):
        """HWPX 구조에서 charPr를 수집하고 역할별로 분류"""
        if depth > 15:
            return
        
        if isinstance(obj, dict):
            # 표 구조 감지
            if 'hp:tbl' in obj or 'tbl' in obj:
                # 표 내부
                rows = obj.get('hp:tr') or obj.get('tr', [])
                if isinstance(rows, dict):
                    rows = [rows]
                if not isinstance(rows, list):
                    rows = []
                
                for idx, row in enumerate(rows):
                    if idx == 0:
                        current_role = 'table_header'
                    else:
                        current_role = 'table_body'
                    
                    cells = row.get('hp:tc') or row.get('tc', [])
                    if isinstance(cells, dict):
                        cells = [cells]
                    if not isinstance(cells, list):
                        cells = []
                    
                    for cell in cells:
                        collect_hwpx_char_pr(cell, current_role, depth + 1)
            
            # charPr 추출
            for key in ['hh:charPr', 'charPr', 'hp:charPr']:
                if key in obj:
                    items = obj[key]
                    if isinstance(items, dict):
                        items = [items]
                    if not isinstance(items, list):
                        items = []
                    
                    for cp in items:
                        if isinstance(cp, dict):
                            font_name = get_font_name(cp)
                            if font_name:
                                # 제목 판단 (크기 기반 간단한 휴리스틱)
                                height = pt_from_height(cp.get('@height'))
                                current_role = role_context
                                if height and height >= 14 and role_context == 'body':
                                    # 큰 폰트는 제목 가능성
                                    current_role = 'heading'
                                
                                role_fonts[current_role][font_name] = role_fonts[current_role].get(font_name, 0) + 1
            
            # 재귀 탐색
            for v in obj.values():
                collect_hwpx_char_pr(v, role_context, depth + 1)
        elif isinstance(obj, list):
            for item in obj:
                collect_hwpx_char_pr(item, role_context, depth + 1)
    
    # 섹션에서 수집
    for section in sections:
        content = section.get('content', {})
        if content:
            collect_hwpx_char_pr(content)
    
    # merged에서도 수집 (Contents/section*.xml 등)
    if merged:
        for key, value in merged.items():
            if 'section' in key.lower() or 'Contents' in key:
                collect_hwpx_char_pr(value)
    
    return role_fonts


def extract_multi_font_rules(json_data: Dict[str, Any], base_rules: Optional[Dict[str, Any]] = None):
    """
    옵션 A 방식: 단일 본문체 고정 + 예외 허용
    - 기본 본문: 휴먼명조 (base 규칙 또는 최빈값)
    - 허용 예외: 제목/표 헤더/캡션만 휴먼고딕 허용
    - 그 외 본문 중간의 휴먼고딕은 정규화 대상
    
    Returns: (fonts_by_style, fonts_by_script, fonts_by_region)
    """
    # 1) font_ref_map 수집 (extract_font_rule에서 사용하는 것과 동일)
    font_ref_map = {}
    merged = json_data.get('merged', {})
    
    def collect_font_table(obj, depth=0):
        if depth > 12:
            return
        if isinstance(obj, dict):
            for key in ['hh:fontfaces', 'fontfaces', 'Fonts', 'hh:fonts', 'fonts']:
                if key in obj:
                    table = obj[key]
                    items = []
                    if isinstance(table, dict):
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
    
    if merged:
        if 'styles' in merged:
            collect_font_table(merged['styles'])
        if 'document' in merged:
            collect_font_table(merged['document'])
        for k, v in merged.items():
            if 'DocInfo' in k or 'Styles' in k or 'Fonts' in k:
                collect_font_table(v)
    
    # 2) 역할별 폰트 추출
    role_fonts = _extract_fonts_by_role(json_data, font_ref_map)
    
    # 3) 기본 본문 폰트 결정 (base 규칙 또는 최빈값)
    body_font = "Malgun Gothic"
    if base_rules:
        typography = base_rules.get('typography', {})
        if isinstance(typography, dict):
            body = typography.get('body', {})
            if isinstance(body, dict):
                base_font = body.get('font') or body.get('name')
                if base_font:
                    body_font = base_font
    
    # 본문에서 최빈 폰트가 있으면 사용
    if role_fonts.get('body'):
        body_font_counts = role_fonts['body']
        if body_font_counts:
            body_font = max(body_font_counts.keys(), key=lambda k: body_font_counts[k])
    
    # 4) 옵션 A 정책 적용: 역할별 폰트 지정
    fonts_by_style = {}
    fonts_by_script = {}
    fonts_by_region = {}
    
    # 본문 폰트
    body_size = 11  # 기본값
    if role_fonts.get('body'):
        # 본문 폰트 크기 추정 (extract_style_rule 결과 참고)
        pass
    
    fonts_by_style['BodyText'] = {'name': body_font, 'size': body_size, 'bold': False}
    
    # 제목 폰트: 제목에서 휴먼고딕이 사용되었으면 허용, 아니면 본문 폰트
    heading_font = body_font
    heading_size = 16
    if role_fonts.get('heading'):
        heading_fonts = role_fonts['heading']
        # 휴먼고딕이 있으면 사용
        if '휴먼고딕' in heading_fonts or '휴먼고딕체' in heading_fonts:
            heading_font = '휴먼고딕'
        elif heading_fonts:
            # 제목에서 가장 많이 사용된 폰트
            heading_font = max(heading_fonts.keys(), key=lambda k: heading_fonts[k])
    
    fonts_by_style['Heading1'] = {'name': heading_font, 'size': heading_size, 'bold': True}
    fonts_by_style['Heading2'] = {'name': heading_font, 'size': int(heading_size * 0.875), 'bold': True}
    fonts_by_style['Heading3'] = {'name': heading_font, 'size': int(heading_size * 0.75), 'bold': True}
    
    # 표 헤더 폰트: 표 헤더에서 휴먼고딕이 사용되었으면 허용
    table_header_font = body_font
    if role_fonts.get('table_header'):
        table_header_fonts = role_fonts['table_header']
        if '휴먼고딕' in table_header_fonts or '휴먼고딕체' in table_header_fonts:
            table_header_font = '휴먼고딕'
        elif table_header_fonts:
            table_header_font = max(table_header_fonts.keys(), key=lambda k: table_header_fonts[k])
    
    fonts_by_style['TableHeader'] = {'name': table_header_font, 'size': 10.5, 'bold': True}
    fonts_by_style['TableBody'] = {'name': body_font, 'size': 10.0, 'bold': False}
    
    # 캡션 폰트
    caption_font = body_font
    if role_fonts.get('caption'):
        caption_fonts = role_fonts['caption']
        if '휴먼고딕' in caption_fonts or '휴먼고딕체' in caption_fonts:
            caption_font = '휴먼고딕'
        elif caption_fonts:
            caption_font = max(caption_fonts.keys(), key=lambda k: caption_fonts[k])
    
    fonts_by_style['Caption'] = {'name': caption_font, 'size': 10, 'bold': False}
    
    # 5) 폰트 사용 통계 및 violations 리포트 생성
    total_font_usage = {}
    for role, fonts in role_fonts.items():
        for font_name, count in fonts.items():
            total_font_usage[font_name] = total_font_usage.get(font_name, 0) + count
    
    total_count = sum(total_font_usage.values())
    if total_count > 0:
        distribution = []
        violations = []
        
        for font_name, count in sorted(total_font_usage.items(), key=lambda x: x[1], reverse=True):
            ratio = count / total_count
            distribution.append({"font": font_name, "ratio": round(ratio, 2)})
            
            # 옵션 A: 본문에서 휴먼고딕 사용은 violation
            if font_name in ['휴먼고딕', '휴먼고딕체'] and font_name != body_font:
                # 본문에서 사용된 경우 violation
                if role_fonts.get('body', {}).get(font_name, 0) > 0:
                    violations.append({
                        "font": font_name,
                        "region": "paragraph.body",
                        "action": "normalize_to_body_font"
                    })
        
        # 리포트 출력
        if len(total_font_usage) > 1:
            print(f"[폰트 혼용 감지] 총 {len(total_font_usage)}개 폰트 사용:")
            for dist in distribution[:3]:
                print(f"  - {dist['font']}: {dist['ratio']*100:.1f}%")
            
            if violations:
                print(f"[폰트 정규화 필요] {len(violations)}개 violation 발견:")
                for v in violations:
                    print(f"  - {v['font']} (본문) → {body_font}로 정규화 필요")
    
    # 6) 문자군/영역 기반 폰트 (기존 로직 유지)
    sample_text = ''
    for section in json_data.get('sections', []):
        sample_text += ' ' + extract_text_from_content(section.get('content', {}))
    if sample_text:
        fonts_by_script = {
            'KR': {'name': body_font},
            'LATIN': {'name': 'Times New Roman'}
        }
    
    if merged:
        if any('Contents/header.xml' in k for k in merged.keys()):
            fonts_by_region['Header'] = {'name': body_font, 'size': 9}
        if any('Contents/footer.xml' in k for k in merged.keys()):
            fonts_by_region['Footer'] = {'name': body_font, 'size': 9}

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
