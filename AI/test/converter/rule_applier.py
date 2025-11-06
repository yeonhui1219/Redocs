"""
base_public_v5.json 규칙 적용 모듈
- 날짜 형식: YYYY. M. D.
- 종결어미: 바랍니다 허용, 드림 금지
- 제목 접미: '... 건' 보정
- 항목 번호: 가./나./다. 정규화
- 붙임 형식: 다수 1, 2, 3... (마침표 생략)
- 기호: 세미콜론 자제, 공동기관 '·'
"""
import json
import re
from typing import Dict, Any, List
from pathlib import Path


class RuleApplier:
    """base_public_v5.json 규칙 적용 클래스"""
    
    def __init__(self, base_rules_path: str):
        """규칙 파일 로드"""
        with open(base_rules_path, 'r', encoding='utf-8') as f:
            self.rules = json.load(f)
        
        # 규칙 캐싱
        self.patterns = self.rules.get('patterns', {})
        self.writing = self.rules.get('writing', {})
        self.title = self.rules.get('title', {})
        self.attachments = self.rules.get('attachments', {})
        self.ending_marker = self.rules.get('ending_marker', {})
        self.punctuation = self.rules.get('punctuation', {})
    
    def apply_all(self, text: str) -> str:
        """모든 규칙 적용 후 텍스트 반환"""
        text = self.apply_date_format(text)
        text = self.apply_endings(text)
        text = self.apply_title_suffix(text)
        text = self.apply_item_numbering(text)
        text = self.apply_attachments(text)
        text = self.apply_punctuation(text)
        return text
    
    def apply_date_format(self, text: str) -> str:
        """날짜 형식: YYYY. M. D. (요일 제거, 끝 마침표 필수)"""
        date_rules = self.patterns.get('date', {})
        canonical = date_rules.get('canonical', 'YYYY. M. D.')
        weekday_not_allowed = date_rules.get('weekday_not_allowed', True)
        final_period_required = date_rules.get('final_period_required', True)
        
        def format_date(match):
            """날짜를 YYYY. M. D. 형식으로 변환"""
            # 그룹 확인 (패턴에 따라 다름)
            groups = match.groups()
            if len(groups) >= 3:
                y = groups[0] if groups[0] else (groups[3] if len(groups) > 3 and groups[3] else None)
                m = groups[1] if groups[1] else (groups[4] if len(groups) > 4 and groups[4] else None)
                d = groups[2] if groups[2] else (groups[5] if len(groups) > 5 and groups[5] else None)
            else:
                return match.group(0)  # 매칭 실패 시 원본 반환
            
            if not (y and m and d):
                return match.group(0)
            
            # 2자리 연도 보정
            if len(y) == 2:
                y = "20" + y
            
            # YYYY. M. D. 형식
            formatted = f"{y}. {int(m)}. {int(d)}."
            if final_period_required and not formatted.endswith('.'):
                formatted += '.'
            return formatted
        
        # 날짜 패턴 매칭 (다양한 형식 지원)
        # YYYY-MM-DD, YYYY/MM/DD, YYYY.M.D, YY.M.D 등
        patterns = [
            r'(\d{4})[./-]\s*(\d{1,2})[./-]\s*(\d{1,2})(?:\s*\([월화수목금토일]\))?',
            r'(\d{2})[./-]\s*(\d{1,2})[./-]\s*(\d{1,2})(?:\s*\([월화수목금토일]\))?',
        ]
        
        for pattern in patterns:
            text = re.sub(pattern, format_date, text)
        
        return text
    
    def apply_endings(self, text: str) -> str:
        """종결어미 규칙 적용"""
        endings = self.writing.get('endings', {})
        formal = endings.get('formal', {})
        forbidden = endings.get('forbidden', {})
        forbidden_phrases = endings.get('forbidden_phrases', [])
        
        # 금지 구문 치환
        for phrase in forbidden_phrases:
            if phrase in text:
                # '드림' → '드립니다' (예시)
                if phrase == "드림":
                    text = text.replace(phrase, "드립니다")
        
        # 금지 명령형 체크 (경고만, 치환은 하지 않음)
        # 실제 치환이 필요하면 여기서 추가
        
        return text
    
    def apply_title_suffix(self, text: str) -> str:
        """제목 접미 '... 건' 규칙 적용"""
        title_rules = self.title.get('suffix_rule', {})
        require_geon = title_rules.get('require_geon', False)
        
        if not require_geon:
            return text
        
        # 제목 패턴 찾기 (숫자. 로 시작하는 줄)
        lines = text.split('\n')
        result = []
        
        for line in lines:
            # 제목 패턴: "1. 제목" 또는 "가. 제목"
            if re.match(r'^\s*[\d가-힣]+\.\s+', line):
                # '건'이 없으면 추가 (다만 기존 제목이 너무 길면 제외)
                if '건' not in line and len(line) < 100:
                    # 마지막 문장 끝에 '건' 추가
                    if not line.endswith('.'):
                        line = line + ' 건'
                result.append(line)
            else:
                result.append(line)
        
        return '\n'.join(result)
    
    def apply_item_numbering(self, text: str) -> str:
        """항목 번호 정규화 (가./나./다. ↔ 1)/2) 계층 정규화)"""
        # 현재는 기본 패턴만 유지 (향후 확장 가능)
        # 가./나./다. 형식은 유지
        return text
    
    def apply_attachments(self, text: str) -> str:
        """붙임 형식 정규화"""
        attachments = self.attachments
        label = attachments.get('label', '붙임')
        numbering_format = attachments.get('numbering_format', {})
        multi_format = numbering_format.get('multi', '1, 2, 3 … (마침표 생략)')
        
        # 붙임 라벨 찾기
        lines = text.split('\n')
        result = []
        
        for line in lines:
            # "붙임 1, 2, 3" 형식 정규화
            if label in line or any(alias in line for alias in attachments.get('alias_labels', [])):
                # 마침표 제거 (예: "붙임 1. 2. 3." → "붙임 1, 2, 3")
                line = re.sub(rf'({label}[^\d]*)(\d+)\.', r'\1\2,', line)
                # 마지막 쉼표 제거
                line = re.sub(r',\s*$', '', line)
            result.append(line)
        
        return '\n'.join(result)
    
    def apply_punctuation(self, text: str) -> str:
        """기호 규칙 적용"""
        punctuation = self.punctuation
        
        # 세미콜론 자제 (경고만, 실제 제거는 하지 않음)
        # 필요시 여기서 치환 로직 추가 가능
        
        # 공동기관 '·' 사용 (예: "행정안전부·서울특별시")
        middle_dot = punctuation.get('middle_dot', {})
        joint_institutions = middle_dot.get('joint_institutions', '')
        
        # 공동기관 패턴 찾아서 '·' 적용 (예: "행정안전부, 서울특별시" → "행정안전부·서울특별시")
        # 구체적인 패턴은 필요에 따라 추가
        
        return text
    
    def annotate(self, text: str) -> List[Dict[str, Any]]:
        """규칙 적용 + 구조화 힌트 반환 (날짜/제목/붙임 위치 등)"""
        annotations = []
        
        # 날짜 위치 찾기
        date_pattern = r'(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})\.'
        for match in re.finditer(date_pattern, text):
            annotations.append({
                'type': 'date',
                'value': match.group(0),
                'start': match.start(),
                'end': match.end()
            })
        
        # 제목 위치 찾기
        title_pattern = r'^\s*[\d가-힣]+\.\s+'
        for i, line in enumerate(text.split('\n')):
            if re.match(title_pattern, line):
                line_start = sum(len(l) + 1 for l in text.split('\n')[:i])
                annotations.append({
                    'type': 'title',
                    'value': line.strip(),
                    'line': i,
                    'start': line_start,
                    'end': line_start + len(line)
                })
        
        # 붙임 위치 찾기
        attachments = self.attachments
        label = attachments.get('label', '붙임')
        for i, line in enumerate(text.split('\n')):
            if label in line or any(alias in line for alias in attachments.get('alias_labels', [])):
                line_start = sum(len(l) + 1 for l in text.split('\n')[:i])
                annotations.append({
                    'type': 'attachment',
                    'value': line.strip(),
                    'line': i,
                    'start': line_start,
                    'end': line_start + len(line)
                })
        
        # 끝 마커 위치 찾기
        ending_token = self.ending_marker.get('token', '끝.')
        if ending_token in text:
            idx = text.rfind(ending_token)
            if idx != -1:
                annotations.append({
                    'type': 'ending',
                    'value': ending_token,
                    'start': idx,
                    'end': idx + len(ending_token)
                })
        
        return annotations

