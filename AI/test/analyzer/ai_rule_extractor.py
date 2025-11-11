"""AI 기반 규칙 추출 (GMS OpenAI API 활용)"""
import json
import re
import requests
from typing import Dict, Any, Optional
from analyzer.rules import StyleRule, ReplacementRule, HeadingStyle
from analyzer.rule_extractor import extract_text_from_content


class AIRuleExtractor:
    """AI를 활용한 규칙 추출 및 검증 클래스"""
    
    def __init__(self, api_key: str, base_url: str = None, model: str = "gpt-4o"):
        """
        Args:
            api_key: GMS API 키
            base_url: API 베이스 URL (기본값: GMS URL)
            model: 사용할 모델 (기본값: gpt-4o)
        """
        if not api_key:
            raise ValueError("API 키가 필요합니다. 환경변수 GMS_KEY를 설정하거나 api_key를 제공해주세요.")
        self.api_key = api_key
        self.base_url = base_url or "https://gms.ssafy.io/gmsapi/api.openai.com/v1"
        self.model = model
        self.timeout = 30
        self.max_retries = 2
    
    def _call_api(self, messages: list, temperature: float = 0.3) -> Dict:
        """GMS OpenAI API 호출"""
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "response_format": {"type": "json_object"}  # JSON 강제
        }
        
        for attempt in range(self.max_retries):
            try:
                response = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
                response.raise_for_status()
                return response.json()
            except requests.exceptions.RequestException as e:
                if attempt == self.max_retries - 1:
                    raise Exception(f"API 호출 실패: {e}")
                continue
        
        raise Exception("API 호출 실패: 최대 재시도 횟수 초과")
    
    def validate_style_rule(self, json_data: Dict[str, Any], code_result: StyleRule, 
                           base_rules: Dict[str, Any]) -> StyleRule:
        """
        AI로 스타일 규칙 검증 (차이점 기반)
        
        Args:
            json_data: 문서 JSON 데이터
            code_result: 코드로 추출한 스타일 규칙 (StyleRule 객체 또는 딕셔너리)
            base_rules: 기본 규칙 (비교용)
            
        Returns:
            검증된 스타일 규칙
        """
        # code_result가 딕셔너리인 경우 StyleRule 객체로 변환
        from analyzer.rules import StyleRule, HeadingStyle, FontRule
        
        if isinstance(code_result, dict):
            # heading1, heading2, heading3이 딕셔너리인 경우 HeadingStyle 객체로 변환
            h1_dict = code_result.get('heading1')
            h2_dict = code_result.get('heading2')
            h3_dict = code_result.get('heading3')
            body_dict = code_result.get('body_text')
            
            heading1_obj = HeadingStyle(**h1_dict) if isinstance(h1_dict, dict) else (h1_dict if isinstance(h1_dict, HeadingStyle) else None)
            heading2_obj = HeadingStyle(**h2_dict) if isinstance(h2_dict, dict) else (h2_dict if isinstance(h2_dict, HeadingStyle) else None)
            heading3_obj = HeadingStyle(**h3_dict) if isinstance(h3_dict, dict) else (h3_dict if isinstance(h3_dict, HeadingStyle) else None)
            body_text_obj = FontRule(**body_dict) if isinstance(body_dict, dict) else (body_dict if isinstance(body_dict, FontRule) else None)
            
            code_result = StyleRule(
                heading1=heading1_obj,
                heading2=heading2_obj,
                heading3=heading3_obj,
                body_text=body_text_obj,
                heading_number_style=code_result.get('heading_number_style', 'dot')
            )
        
        text_sample = self._extract_text_sample(json_data, max_length=2000)
        structure = self._extract_structure_summary(json_data)
        
        # base 스타일 정보
        base_style = base_rules.get('styles', {})
        
        # code_result에서 안전하게 값 추출 (객체 속성 접근)
        def get_heading_info(heading_obj, label):
            if heading_obj is None:
                return "N/A"
            if isinstance(heading_obj, dict):
                return f"{heading_obj.get('font_size', 'N/A')}pt, 굵기: {heading_obj.get('bold', 'N/A')}, 정렬: {heading_obj.get('align', 'N/A')}"
            else:
                return f"{heading_obj.font_size}pt, 굵기: {heading_obj.bold}, 정렬: {heading_obj.align}"
        
        h1_info = get_heading_info(code_result.heading1, "제목1")
        h2_info = get_heading_info(code_result.heading2, "제목2")
        h3_info = get_heading_info(code_result.heading3, "제목3")
        
        messages = [
            {
                "role": "system",
                "content": "당신은 공문서 서식 규칙 분석 전문가입니다. 문서의 제목과 본문 스타일 규칙을 정확히 분석하여 JSON 형식으로 반환해주세요."
            },
            {
                "role": "user",
                "content": f"""
문서 구조 요약:
{structure}

문서 텍스트 샘플:
{text_sample}

코드로 추출한 스타일 규칙 (base와 차이점):
- 제목1: {h1_info}
- 제목2: {h2_info}
- 제목3: {h3_info}

기본 규칙 (base):
- 제목1: {base_style.get('heading1', {}).get('font_size', 'N/A')}pt
- 제목2: {base_style.get('heading2', {}).get('font_size', 'N/A')}pt
- 제목3: {base_style.get('heading3', {}).get('font_size', 'N/A')}pt

위 정보를 바탕으로 문서의 실제 스타일 규칙을 분석하여 다음 JSON 형식으로 반환해주세요:
{{
    "heading1": {{"font_size": 16, "bold": true, "align": "center", "page_break": false}},
    "heading2": {{"font_size": 13, "bold": true, "align": "left", "page_break": false}},
    "heading3": {{"font_size": 11, "bold": true, "align": "left", "page_break": false}},
    "body_text": {{"font_size": 11, "bold": false}},
    "heading_number_style": "dot"
}}
"""
            }
        ]
        
        try:
            response = self._call_api(messages)
            ai_result = json.loads(response['choices'][0]['message']['content'])
            return self._parse_style_rule(ai_result)
        except Exception as e:
            print(f"   [AI 검증 실패] 코드 결과 사용: {e}")
            return code_result  # 폴백
    
    def validate_replacement_rule(self, json_data: Dict[str, Any], 
                                  code_result: ReplacementRule,
                                  base_rules: Dict[str, Any]) -> ReplacementRule:
        """
        AI로 치환 규칙 검증 및 보완
        
        Args:
            json_data: 문서 JSON 데이터
            code_result: 코드로 추출한 치환 규칙
            base_rules: 기본 규칙 (비교용)
            
        Returns:
            검증 및 보완된 치환 규칙
        """
        text = self._extract_full_text(json_data)
        
        # base 치환 규칙 정보
        base_replacements = base_rules.get('replacements', {})
        base_forbidden = base_replacements.get('forbidden_words', [])
        
        messages = [
            {
                "role": "system",
                "content": "당신은 공문서 작성 규칙 전문가입니다. 문서에서 공문서 작성법에 어긋나는 표현을 찾아 치환 규칙을 제안해주세요."
            },
            {
                "role": "user",
                "content": f"""
다음 문서를 분석하여 공문서 작성 규칙에 어긋나는 표현을 찾아주세요:

{text[:4000]}

코드로 찾은 금칙어: {code_result.forbidden_words}
기본 규칙 금칙어: {base_forbidden}

다음 JSON 형식으로 반환해주세요:
{{
    "replacements": [
        {{"pattern": "\\\\s{{2,}}", "replacement": " "}},
        {{"pattern": "\\.{{2,}}", "replacement": "."}}
    ],
    "forbidden_words": ["최대한", "기여드리다"],
    "recommended_words": ["가능한", "기여하다"]
}}
"""
            }
        ]
        
        try:
            response = self._call_api(messages)
            ai_result = json.loads(response['choices'][0]['message']['content'])
            return self._parse_replacement_rule(ai_result)
        except Exception as e:
            print(f"   [AI 검증 실패] 코드 결과 사용: {e}")
            return code_result  # 폴백
    
    def _extract_text_sample(self, json_data: Dict, max_length: int = 2000) -> str:
        """문서에서 텍스트 샘플 추출"""
        sections = json_data.get('sections', [])
        text_parts = []
        
        for section in sections[:3]:  # 처음 3개 섹션만
            content = section.get('content', {})
            text = extract_text_from_content(content)
            text_parts.append(text)
        
        combined = ' '.join(text_parts)
        return combined[:max_length]
    
    def _extract_full_text(self, json_data: Dict) -> str:
        """문서 전체 텍스트 추출"""
        sections = json_data.get('sections', [])
        text_parts = []
        
        for section in sections:
            content = section.get('content', {})
            text = extract_text_from_content(content)
            text_parts.append(text)
        
        return ' '.join(text_parts)
    
    def _extract_structure_summary(self, json_data: Dict) -> str:
        """문서 구조 요약 추출"""
        sections = json_data.get('sections', [])
        structure_info = []
        
        for i, section in enumerate(sections[:5], 1):
            content = section.get('content', {})
            # 간단한 구조 정보 추출
            if 'paragraphs' in content:
                para_count = len(content.get('paragraphs', []))
                structure_info.append(f"섹션 {i}: {para_count}개 문단")
            else:
                structure_info.append(f"섹션 {i}: HWPX 구조")
        
        return '\n'.join(structure_info) if structure_info else "구조 정보 없음"
    
    def _parse_style_rule(self, ai_result: Dict) -> StyleRule:
        """AI 결과를 StyleRule 객체로 변환"""
        heading1_data = ai_result.get('heading1', {})
        heading2_data = ai_result.get('heading2', {})
        heading3_data = ai_result.get('heading3', {})
        body_text_data = ai_result.get('body_text', {})
        
        heading1 = HeadingStyle(
            font_size=heading1_data.get('font_size', 16),
            bold=heading1_data.get('bold', True),
            align=heading1_data.get('align', 'center'),
            page_break=heading1_data.get('page_break', False)
        )
        
        heading2 = HeadingStyle(
            font_size=heading2_data.get('font_size', 13),
            bold=heading2_data.get('bold', True),
            align=heading2_data.get('align', 'left'),
            page_break=heading2_data.get('page_break', False)
        )
        
        heading3 = HeadingStyle(
            font_size=heading3_data.get('font_size', 11),
            bold=heading3_data.get('bold', True),
            align=heading3_data.get('align', 'left'),
            page_break=heading3_data.get('page_break', False)
        )
        
        style_rule = StyleRule()
        style_rule.heading1 = heading1
        style_rule.heading2 = heading2
        style_rule.heading3 = heading3
        style_rule.heading_number_style = ai_result.get('heading_number_style', 'dot')
        
        if body_text_data:
            from analyzer.rules import FontRule
            style_rule.body_text = FontRule(
                name=body_text_data.get('font_name', 'Malgun Gothic'),
                size=body_text_data.get('font_size', 11),
                bold=body_text_data.get('bold', False)
            )
        
        # 추가 정보 저장 (spacing_before/after는 향후 확장 가능)
        # 현재 StyleRule 구조에는 없지만, 필요시 확장 가능
        
        return style_rule
    
    def _parse_replacement_rule(self, ai_result: Dict) -> ReplacementRule:
        """AI 결과를 ReplacementRule 객체로 변환"""
        from analyzer.rules import ReplacementRule
        
        rule = ReplacementRule()
        
        # replacements 패턴
        if 'replacements' in ai_result:
            rule.replacements = ai_result['replacements']
        
        # 금칙어 및 권장어
        if 'forbidden_words' in ai_result:
            rule.forbidden_words = ai_result['forbidden_words']
        if 'recommended_words' in ai_result:
            rule.recommended_words = ai_result['recommended_words']
        
        return rule
    
    def _twips_to_pt(self, twips_value: Any) -> Optional[float]:
        """Twips를 포인트로 변환 (1 twips = 1/20 pt)"""
        if twips_value is None:
            return None
        try:
            return float(twips_value) / 20.0
        except (ValueError, TypeError):
            return None
    
    def _extract_detailed_style_info(self, json_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        코드로 문단별 상세 스타일 정보 추출 (하이브리드 접근용)
        
        Returns:
            {
                "heading_candidates": [...],
                "body_paragraphs": [...],
                "style_distribution": {...},
                "font_sizes": [...]
            }
        """
        from analyzer.rule_extractor import paragraph_text, iter_paragraph_like_nodes
        
        heading_candidates = []
        body_paragraphs = []
        font_sizes = []
        alignment_dist = {"left": 0, "center": 0, "right": 0, "justify": 0}
        bold_count = 0
        total_paragraphs = 0
        
        sections = json_data.get('sections', [])
        for section in sections:
            content = section.get('content', {})
            
            for para, para_type in iter_paragraph_like_nodes(content):
                if not isinstance(para, dict):
                    continue
                
                text = paragraph_text(para)
                if not text or len(text.strip()) < 2:
                    continue
                
                total_paragraphs += 1
                
                # 문단 스타일 정보 추출
                para_info = para.get('para', {})
                runs = para.get('runs', [])
                
                # 폰트 정보 (첫 번째 run 사용)
                font_size = None
                bold = False
                font_name = None
                
                if runs and isinstance(runs, list) and len(runs) > 0:
                    first_run = runs[0]
                    if isinstance(first_run, dict):
                        run_style = first_run.get('style', {})
                        if isinstance(run_style, dict):
                            font_size = run_style.get('size_pt')
                            bold = run_style.get('bold', False)
                            font_name = run_style.get('font_name') or run_style.get('name')
                
                if font_size:
                    try:
                        font_sizes.append(float(font_size))
                    except (ValueError, TypeError):
                        pass
                
                # 정렬 정보
                align = para_info.get('align', 'left')
                if align:
                    align_lower = align.lower()
                    if align_lower in alignment_dist:
                        alignment_dist[align_lower] += 1
                    elif align_lower in ['both', 'distribute']:
                        alignment_dist['justify'] += 1
                
                # 간격 정보 (twips → pt 변환)
                spacing = para_info.get('spacing', {})
                spacing_before_twips = spacing.get('before', 0) if isinstance(spacing, dict) else 0
                spacing_after_twips = spacing.get('after', 0) if isinstance(spacing, dict) else 0
                spacing_before = self._twips_to_pt(spacing_before_twips) or 0
                spacing_after = self._twips_to_pt(spacing_after_twips) or 0
                
                # 들여쓰기 정보 (twips → pt 변환)
                indent = para_info.get('indent', {})
                left_indent_twips = indent.get('left', 0) if isinstance(indent, dict) else 0
                left_indent = self._twips_to_pt(left_indent_twips) or 0
                
                # 줄 간격
                line_spacing = para.get('derived', {}).get('line_spacing_percent')
                
                # 번호 매기기 정보
                list_info = para.get('list', {})
                numbering_level = None
                numbering_format = None
                if list_info:
                    numbering_level = list_info.get('ilvl', '0')
                    numbering_format = list_info.get('format')
                
                # 제목 후보 판단 (번호 매기기가 있거나, 굵고 큰 폰트)
                is_heading_candidate = (
                    numbering_level is not None or
                    (bold and font_size and font_size > 12) or
                    re.match(r'^[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ\d가-힣]+[.)]?\s+', text.strip())
                )
                
                para_detail = {
                    "text": text[:100],  # 처음 100자만
                    "font_size": font_size,
                    "bold": bold,
                    "align": align or "left",
                    "spacing_before": spacing_before,
                    "spacing_after": spacing_after,
                    "left_indent": left_indent,
                    "line_spacing": line_spacing,
                    "numbering_level": numbering_level,
                    "numbering_format": numbering_format,
                }
                
                if is_heading_candidate:
                    heading_candidates.append(para_detail)
                else:
                    body_paragraphs.append(para_detail)
                
                if bold:
                    bold_count += 1
        
        # 스타일 분포 요약
        unique_sizes = sorted(set(font_sizes), reverse=True) if font_sizes else []
        
        style_distribution = {
            "total_paragraphs": total_paragraphs,
            "heading_candidates_count": len(heading_candidates),
            "body_paragraphs_count": len(body_paragraphs),
            "font_size_distribution": unique_sizes[:10],  # 상위 10개
            "alignment_distribution": alignment_dist,
            "bold_usage": {
                "count": bold_count,
                "percentage": round(bold_count / total_paragraphs * 100, 1) if total_paragraphs > 0 else 0
            }
        }
        
        return {
            "heading_candidates": heading_candidates[:20],  # 상위 20개만
            "body_paragraphs": body_paragraphs[:10],  # 상위 10개만
            "style_distribution": style_distribution,
            "font_sizes": unique_sizes
        }
    
    def extract_style_rule(self, json_data: Dict[str, Any], base_rules: Optional[Dict[str, Any]] = None) -> StyleRule:
        """
        AI로 스타일 규칙 추출 (초기 추출 단계) - 하이브리드 접근
        
        Args:
            json_data: 문서 JSON 데이터
            base_rules: 기본 규칙 (참고용, 선택사항)
            
        Returns:
            추출된 스타일 규칙
        """
        # 1단계: 코드로 상세 정보 추출 (하이브리드 접근)
        detailed_info = self._extract_detailed_style_info(json_data)
        
        # 2단계: 텍스트 샘플과 구조 정보
        text_sample = self._extract_text_sample(json_data, max_length=5000)  # 더 긴 샘플
        structure = self._extract_structure_summary(json_data)
        
        # base 스타일 정보 (참고용)
        base_style = {}
        if base_rules:
            base_style = base_rules.get('styles', {})
        
        # 3단계: 상세 정보를 AI에 제공
        heading_candidates_str = "\n".join([
            f"  - \"{c['text']}\" ({c['font_size']}pt, 굵기:{c['bold']}, 정렬:{c['align']}, "
            f"앞간격:{c['spacing_before']}, 뒤간격:{c['spacing_after']}, 레벨:{c['numbering_level']})"
            for c in detailed_info['heading_candidates'][:15]
        ])
        
        body_samples_str = "\n".join([
            f"  - \"{b['text']}\" ({b['font_size']}pt, 굵기:{b['bold']}, 정렬:{b['align']}, "
            f"줄간격:{b['line_spacing']}%)"
            for b in detailed_info['body_paragraphs'][:10]
        ])
        
        messages = [
            {
                "role": "system",
                "content": "당신은 공문서 서식 규칙 분석 전문가입니다. 코드로 추출한 상세 정보와 문서 내용을 종합하여 정확한 스타일 규칙을 JSON 형식으로 반환해주세요."
            },
            {
                "role": "user",
                "content": f"""
다음 문서를 분석하여 스타일 규칙을 추출해주세요.

=== 문서 구조 요약 ===
{structure}

=== 코드로 추출한 스타일 분포 ===
- 총 문단 수: {detailed_info['style_distribution']['total_paragraphs']}개
- 제목 후보: {detailed_info['style_distribution']['heading_candidates_count']}개
- 본문 문단: {detailed_info['style_distribution']['body_paragraphs_count']}개
- 발견된 폰트 크기: {', '.join(map(str, detailed_info['style_distribution']['font_size_distribution'][:5]))}pt
- 정렬 분포: 좌정렬 {detailed_info['style_distribution']['alignment_distribution']['left']}개, 
            중앙정렬 {detailed_info['style_distribution']['alignment_distribution']['center']}개,
            우정렬 {detailed_info['style_distribution']['alignment_distribution']['right']}개,
            양쪽정렬 {detailed_info['style_distribution']['alignment_distribution']['justify']}개
- 굵기 사용: {detailed_info['style_distribution']['bold_usage']['count']}개 문단 ({detailed_info['style_distribution']['bold_usage']['percentage']}%)

=== 제목 후보 문단들 (코드로 추출) ===
{heading_candidates_str if heading_candidates_str else "제목 후보 없음"}

=== 본문 샘플 문단들 (코드로 추출) ===
{body_samples_str if body_samples_str else "본문 샘플 없음"}

=== 문서 텍스트 샘플 ===
{text_sample}

=== 기본 규칙 (참고용) ===
- 제목1: {base_style.get('heading1', {}).get('font_size', 'N/A')}pt
- 제목2: {base_style.get('heading2', {}).get('font_size', 'N/A')}pt
- 제목3: {base_style.get('heading3', {}).get('font_size', 'N/A')}pt

=== 분석 요청 ===
위 정보를 종합하여 다음 JSON 형식으로 정확한 스타일 규칙을 반환해주세요:
{{
    "heading1": {{
        "font_size": 16,
        "bold": true,
        "align": "center",
        "page_break": false,
        "spacing_before": 12,
        "spacing_after": 6
    }},
    "heading2": {{
        "font_size": 13,
        "bold": true,
        "align": "left",
        "page_break": false,
        "spacing_before": 8,
        "spacing_after": 4
    }},
    "heading3": {{
        "font_size": 11,
        "bold": true,
        "align": "left",
        "page_break": false,
        "spacing_before": 4,
        "spacing_after": 2
    }},
    "body_text": {{
        "font_size": 11,
        "bold": false,
        "align": "justify",
        "line_spacing": 160
    }},
    "heading_number_style": "dot"
}}

주의사항:
1. 코드로 추출한 제목 후보들의 실제 스타일을 분석하여 제목1/2/3을 정확히 구분하세요
2. 본문 샘플들의 실제 스타일(정렬, 줄간격 등)을 반영하세요
3. spacing_before/after는 코드로 추출한 실제 값의 중앙값이나 대표값을 사용하세요
4. 번호 스타일은 제목 후보의 numbering_format을 분석하여 판단하세요
"""
            }
        ]
        
        try:
            response = self._call_api(messages, temperature=0.2)  # 추출은 더 낮은 temperature 사용
            ai_result = json.loads(response['choices'][0]['message']['content'])
            return self._parse_style_rule(ai_result)
        except Exception as e:
            print(f"   [AI 추출 실패] {e}")
            raise  # 추출 실패 시 예외 발생 (호출자가 폴백 처리)
    
    def _extract_paragraph_context(self, json_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        문단별 문맥 정보 추출 (치환 규칙 추출용)
        - 문단 위치, 유형, 구조 정보 제공
        """
        from analyzer.rule_extractor import paragraph_text, iter_paragraph_like_nodes
        
        paragraph_contexts = []
        sections = json_data.get('sections', [])
        
        for section_idx, section in enumerate(sections[:5], 1):  # 처음 5개 섹션만
            content = section.get('content', {})
            
            for para_idx, (para, para_type) in enumerate(iter_paragraph_like_nodes(content), 1):
                if not isinstance(para, dict):
                    continue
                
                text = paragraph_text(para)
                if not text or len(text.strip()) < 5:
                    continue
                
                # 문단 유형 판단
                para_info = para.get('para', {})
                list_info = para.get('list', {})
                
                is_heading = list_info is not None or (
                    para_info.get('align') == 'center' and 
                    len(text.strip()) < 50
                )
                is_list = list_info is not None
                is_table = para_type == 'table_cell'
                
                paragraph_contexts.append({
                    "section": section_idx,
                    "position": para_idx,
                    "text": text[:200],  # 처음 200자
                    "type": "heading" if is_heading else ("list" if is_list else ("table" if is_table else "body")),
                    "length": len(text)
                })
        
        return {
            "paragraphs": paragraph_contexts[:30],  # 상위 30개만
            "total_analyzed": len(paragraph_contexts)
        }
    
    def extract_replacement_rule(self, json_data: Dict[str, Any], 
                                 base_rules: Optional[Dict[str, Any]] = None) -> ReplacementRule:
        """
        AI로 치환 규칙 추출 (초기 추출 단계) - 하이브리드 접근
        
        Args:
            json_data: 문서 JSON 데이터
            base_rules: 기본 규칙 (참고용, 선택사항)
            
        Returns:
            추출된 치환 규칙
        """
        # 1단계: 코드로 문맥 정보 추출
        paragraph_context = self._extract_paragraph_context(json_data)
        
        # 2단계: 전체 텍스트 추출
        text = self._extract_full_text(json_data)
        
        # base 치환 규칙 정보 (참고용)
        base_replacements = {}
        base_forbidden = []
        if base_rules:
            base_replacements = base_rules.get('replacements', {})
            base_forbidden = base_replacements.get('forbidden_words', [])
        
        # 3단계: 문맥 정보를 문자열로 변환
        context_str = "\n".join([
            f"  [{c['type']}] \"{c['text']}\""
            for c in paragraph_context['paragraphs'][:20]
        ])
        
        messages = [
            {
                "role": "system",
                "content": "당신은 공문서 작성 규칙 전문가입니다. 문서의 문맥과 구조를 고려하여 공문서 작성법에 어긋나는 표현을 찾아 치환 규칙을 제안해주세요."
            },
            {
                "role": "user",
                "content": f"""
다음 문서를 분석하여 공문서 작성 규칙에 어긋나는 표현을 찾아주세요.

=== 문서 구조 및 문맥 정보 ===
총 {paragraph_context['total_analyzed']}개 문단 분석
{context_str}

=== 문서 전체 텍스트 ===
{text[:6000]}

=== 기본 규칙 금칙어 (참고용) ===
{base_forbidden if base_forbidden else "없음"}

=== 분석 요청 ===
위 정보를 종합하여 다음 JSON 형식으로 치환 규칙을 반환해주세요:
{{
    "replacements": [
        {{"pattern": "\\\\s{{2,}}", "replacement": " "}},
        {{"pattern": "\\.{{2,}}", "replacement": "."}}
    ],
    "forbidden_words": ["최대한", "기여드리다"],
    "recommended_words": ["가능한", "기여하다"]
}}

주의사항:
1. 문맥 정보를 고려하여 실제로 문제가 되는 표현만 찾으세요
2. 제목/본문/목록 등 문단 유형에 따라 다른 규칙이 적용될 수 있습니다
3. 반복되는 공백, 마침표, 특수문자 등을 패턴으로 제안하세요
4. 금칙어와 권장 대체어를 함께 제시하세요
5. 공문서에서 사용하면 안 되는 비격식 표현을 찾으세요
"""
            }
        ]
        
        try:
            response = self._call_api(messages, temperature=0.2)  # 추출은 더 낮은 temperature 사용
            ai_result = json.loads(response['choices'][0]['message']['content'])
            return self._parse_replacement_rule(ai_result)
        except Exception as e:
            print(f"   [AI 추출 실패] {e}")
            raise  # 추출 실패 시 예외 발생 (호출자가 폴백 처리)

