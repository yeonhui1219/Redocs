"""AI 기반 규칙 추출 (GMS OpenAI API 활용)"""
import json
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

