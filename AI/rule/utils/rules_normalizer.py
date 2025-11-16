"""
규칙 정규화 모듈 (C 단계)
- 날짜/통화/천단위/번호 기호/폰트 정규화
"""
import re
from typing import Dict, Any, List, Optional, Tuple
from collections import Counter


class RulesNormalizer:
    """규칙 정규화 클래스"""
    
    def __init__(self):
        # 폰트 별칭 매핑 테이블 (기관 전용체 ↔ 일반체)
        self.font_alias_map = {
            "휴먼고딕체": "휴먼고딕",
            "휴먼명조체": "휴먼명조",
            "Malgun Gothic": "맑은 고딕",
            "MalgunGothic": "맑은 고딕",
            "Nanum Gothic": "나눔고딕",
            "NanumGothic": "나눔고딕",
            "Nanum Myeongjo": "나눔명조",
            "NanumMyeongjo": "나눔명조",
        }
        
        # 번호 기호 매핑
        self.numbering_symbol_map = {
            "roman_upper": ["Ⅰ", "Ⅱ", "Ⅲ", "Ⅳ", "Ⅴ", "Ⅵ", "Ⅶ", "Ⅷ", "Ⅸ", "Ⅹ"],
            "roman_lower": ["ⅰ", "ⅱ", "ⅲ", "ⅳ", "ⅴ", "ⅵ", "ⅶ", "ⅷ", "ⅸ", "ⅹ"],
            "digit": ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10"],
            "hangul": [chr(ord("가") + i) for i in range(28)],  # 가~하
            "paren_digit": ["(1)", "(2)", "(3)", "(4)", "(5)"],
            "paren_hangul": ["(가)", "(나)", "(다)", "(라)", "(마)"],
            "circled_digit": ["①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧", "⑨", "⑩"],
            "bullet": ["•", "·", "▪", "▫", "◦", "●", "○", "∙", "-"],
        }
    
    def normalize_date_format(self, date_str: str) -> str:
        """
        날짜 형식 정규화
        YYYY.MM.DD, YYYY. M. D., YYYY. MM. DD 등 → YYYY. M. D. 형태로 통일
        실제 날짜 값과 형식 문자열 모두 지원
        """
        if not date_str:
            return date_str
        
        text = date_str.strip()
        has_trailing_dot = text.endswith('.')
        
        # 형식 문자열 처리 (YYYY. MM. DD → YYYY. M. D.)
        # MM이나 DD가 단독으로 있는 경우 (형식 문자열)
        if re.search(r'\bMM\b', text) or re.search(r'\bDD\b', text) or 'YYYY' in text:
            # YYYY. MM. DD → YYYY. M. D. (MM → M, DD → D)
            text = re.sub(r'\bMM\b', 'M', text)
            text = re.sub(r'\bDD\b', 'D', text)
            # 공백 정규화
            text = re.sub(r'\.(?=\s*[YMD])', '. ', text)
            text = re.sub(r'\s+', ' ', text)
            # 점 표기 형식은 항상 후행 마침표 추가 (일관성)
            if not text.endswith('.'):
                text = text + '.'
            return text.strip()
        
        # 실제 날짜 값 처리 (2025.10.3 → 2025. 10. 3)
        # 후행 마침표 제거
        text = text.rstrip('.')
        
        # 2025.10.3 → 2025. 10. 3 형태로 통일
        text = re.sub(r'\.(?=\d)', '. ', text)
        text = re.sub(r'\s+', ' ', text)
        
        # 2025. 10.03 → 2025. 10. 3 (0패딩 제거)
        text = re.sub(r'\b0(\d)\b', r'\1', text)
        
        return text.strip()
    
    def classify_date_group(self, date_str: str) -> str:
        """
        날짜를 그룹으로 분류 (동치 집합)
        Returns: 'dot', 'hangul', 'slash', 'dash'
        """
        normalized = self.normalize_date_format(date_str)
        
        if re.match(r'\d{4}\.\s*\d{1,2}\.\s*\d{1,2}', normalized):
            return 'dot'
        elif '년' in normalized and '월' in normalized:
            return 'hangul'
        elif '/' in normalized:
            return 'slash'
        elif '-' in normalized:
            return 'dash'
        else:
            return 'dot'  # 기본값
    
    def normalize_currency_format(self, currency_str: str) -> Dict[str, Any]:
        """
        통화 형식 정규화
        ₩/KRW/원/원정 → 통일된 형태로 변환
        """
        if not currency_str:
            return None
        
        # 통화 기호 추출
        currency_pattern = re.compile(
            r'(?P<sym>₩|KRW|원정|원)\s*(?P<amt>\d{1,3}(?:[, ]\d{3})*|\d+)'
            r'|(?P<amt2>\d{1,3}(?:[, ]\d{3})*|\d+)\s*(?P<sym2>₩|KRW|원|원정)',
            re.UNICODE
        )
        
        match = currency_pattern.search(currency_str)
        if not match:
            return None
        
        sym = match.group('sym') or match.group('sym2')
        amt = match.group('amt') or match.group('amt2')
        
        # 통화 기호 정규화
        if sym in ('원', '원정'):
            normalized_sym = '원'
        elif sym == 'KRW':
            normalized_sym = 'KRW'
        else:
            normalized_sym = '₩'
        
        # 위치 추정
        position = 'prefix' if sym in ('₩', 'KRW') else 'suffix'
        
        # 공백 여부
        has_space = bool(re.search(r'\s', currency_str.strip()))
        
        return {
            'symbol': normalized_sym,
            'position': position,
            'space': has_space,
            'example': currency_str.strip()
        }
    
    def normalize_number_format(self, number_str: str) -> Dict[str, Any]:
        """
        숫자 형식 정규화
        천단위 구분자, 퍼센트 공백 등 추출
        """
        result = {
            'thousand_separator': None,
            'percent_space': None,
        }
        
        # 천단위 구분자: 콤마 또는 공백
        if re.search(r'\b\d{1,3}(,\d{3})+\b', number_str):
            result['thousand_separator'] = ','
        elif re.search(r'\b\d{1,3}( \d{3})+\b', number_str):
            result['thousand_separator'] = ' '
        else:
            result['thousand_separator'] = 'none'
        
        # 퍼센트: 공백 유무
        if re.search(r'\d+\s+%', number_str):
            result['percent_space'] = True
        elif re.search(r'\d+%', number_str):
            result['percent_space'] = False
        
        return result
    
    def normalize_numbering_symbol(self, numbering_str: str) -> Optional[str]:
        """
        번호 기호를 공통 키로 매핑
        Returns: 'roman_upper', 'digit', 'hangul', 'paren_digit', 'circled_digit', 'bullet' 등
        """
        if not numbering_str:
            return None
        
        # 로마 숫자 (대문자)
        if re.match(r'^[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+', numbering_str):
            return 'roman_upper'
        
        # 로마 숫자 (소문자)
        if re.match(r'^[ⅰⅱⅲⅳⅴⅵⅶⅷⅸⅹ]+', numbering_str):
            return 'roman_lower'
        
        # 숫자
        if re.match(r'^\d+', numbering_str):
            return 'digit'
        
        # 한글 (가~하)
        if re.match(r'^[가-하]', numbering_str):
            return 'hangul'
        
        # 괄호 숫자
        if re.match(r'^\(\d+\)', numbering_str):
            return 'paren_digit'
        
        # 괄호 한글
        if re.match(r'^\([가-하]\)', numbering_str):
            return 'paren_hangul'
        
        # 원숫자
        if re.match(r'^[①②③④⑤⑥⑦⑧⑨⑩]', numbering_str):
            return 'circled_digit'
        
        # 불릿
        if re.match(r'^[•·▪▫◦●○∙\-]', numbering_str):
            return 'bullet'
        
        return None
    
    def normalize_font_name(self, font_name: str) -> str:
        """
        폰트 이름 정규화 (별칭 매핑)
        """
        if not font_name:
            return font_name
        
        # 별칭 매핑 확인
        normalized = self.font_alias_map.get(font_name, font_name)
        return normalized
    
    def normalize_rule(self, rule_dict: Dict[str, Any]) -> Dict[str, Any]:
        """
        전체 규칙 딕셔너리 정규화
        요구사항 스키마에 맞춰 출력 구조 변환
        """
        normalized = rule_dict.copy()
        
        # 출력 스키마 초기화
        output = {
            'format': {},
            'typography': {},
            'numbering': {},
            'writing': {},
            'report': {}
        }
        
        # 폰트 정규화 → typography.body
        if 'font' in normalized and isinstance(normalized['font'], dict):
            font_name = normalized['font'].get('name')
            if font_name:
                normalized_font = self.normalize_font_name(font_name)
                output['typography']['body'] = {
                    'name': normalized_font,
                    'size': normalized['font'].get('size', 11.0)
                }
        
        # 날짜 형식 정규화 → format.date
        date_tokens = []
        if 'date_format' in normalized and isinstance(normalized['date_format'], dict):
            date_format = normalized['date_format'].get('format', '')
            if date_format:
                normalized_date = self.normalize_date_format(date_format)
                date_group = self.classify_date_group(date_format)
                date_tokens.append(normalized_date)
                
                # patterns에서 추가 토큰 수집
                patterns = normalized['date_format'].get('patterns', [])
                for pattern in patterns[:5]:  # 최대 5개
                    normalized_pattern = self.normalize_date_format(pattern)
                    if normalized_pattern not in date_tokens:
                        date_tokens.append(normalized_pattern)
                
                output['format']['date'] = {
                    'tokens': date_tokens,
                    'primary': normalized_date,
                    'group': date_group
                }
        
        # 숫자 포맷 정규화 → format.number
        if 'number_format' in normalized and isinstance(normalized['number_format'], dict):
            num_fmt = normalized['number_format']
            output['format']['number'] = {
                'thousand_separator': num_fmt.get('thousand_separator', ','),
                'percent': {
                    'space': ' ' in (num_fmt.get('percent_format', '%'))
                }
            }
        
        # 통화 포맷 정규화 → format.currency
        currency_examples = []
        if 'number_format' in normalized:
            # currency_patterns에서 추출
            currency_patterns = normalized.get('number_format', {}).get('currency_patterns', [])
            for pattern in currency_patterns[:3]:  # 최대 3개
                currency_info = self.normalize_currency_format(pattern)
                if currency_info:
                    currency_examples.append(currency_info['example'])
                    if 'currency' not in output['format']:
                        output['format']['currency'] = {
                            'symbol': currency_info['symbol'],
                            'position': currency_info['position'],
                            'space': currency_info['space'],
                            'examples': []
                        }
                    output['format']['currency']['examples'].append(currency_info['example'])
        
        # 번호 체계 정규화 → numbering.levels
        numbering_levels = {}
        numbering_examples = []
        if 'styles' in normalized and isinstance(normalized['styles'], dict):
            heading_style = normalized['styles'].get('heading_number_style')
            if heading_style:
                normalized_style = self.normalize_numbering_symbol(heading_style)
                if normalized_style:
                    # 레벨 0에 매핑 (실제로는 더 정교한 레벨 추출 필요)
                    numbering_levels['0'] = normalized_style
                    numbering_examples.append(heading_style)
        
        if numbering_levels:
            output['numbering'] = {
                'levels': numbering_levels,
                'examples': numbering_examples
            }
        
        # 문체/어미 → writing (기본값, 실제로는 LLM 결과 필요)
        output['writing'] = {
            'ending': []  # LLM 결과로 채워짐
        }
        
        # 폰트 분포 → report.font_mix
        if 'font' in normalized:
            font_name = normalized.get('font', {}).get('name')
            if font_name:
                normalized_font = self.normalize_font_name(font_name)
                output['report'] = {
                    'font_mix': {
                        'distribution': [{
                            'font': normalized_font,
                            'ratio': 1.0
                        }]
                    }
                }
        
        # 원본 메타데이터 유지
        if 'metadata' in normalized:
            output['metadata'] = normalized['metadata']
        
        return output


def normalize_candidate_rules(candidate_rules: Dict[str, Any]) -> Dict[str, Any]:
    """
    후보 규칙 딕셔너리를 정규화
    """
    normalizer = RulesNormalizer()
    return normalizer.normalize_rule(candidate_rules)

