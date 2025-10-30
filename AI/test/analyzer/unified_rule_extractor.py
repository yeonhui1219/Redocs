"""
통합 규칙 추출 시스템
- 다중 파일 분석 및 통합
- 새 카테고리 구조로 출력
"""
import re
from typing import Dict, List, Any, Tuple
from collections import Counter, defaultdict
from analyzer.rules import DocumentRules


class UnifiedRuleExtractor:
    """3개 파일에서 통합 규칙 추출"""
    
    def __init__(self):
        # 문장 끝 어미 집계
        self.ending_distribution = Counter()
        
        # 날짜 패턴 카운트
        self.date_pattern_count = defaultdict(int)
        
        # 숫자 포맷 카운트
        self.number_formats = Counter()
        
        # 불릿/번호 패턴
        self.bullet_patterns = []
        
        # 폰트/크기/굵기 집계
        self.font_stats = defaultdict(list)
        
        # 여백/줄간격
        self.margin_stats = []
        self.line_spacing_stats = []
        
        # 통계 데이터
        self.document_stats = {
            "ending": {},      # 문장 끝 분포
            "date": {},        # 날짜 패턴
            "number": {},      # 숫자 포맷
            "font": {},        # 폰트 통계
            "layout": {}       # 레이아웃 통계
        }
    
    def extract_from_multiple_files(self, json_data_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        여러 파일의 JSON 데이터에서 통합 규칙 추출
        
        Args:
            json_data_list: 여러 파일의 JSON 데이터 리스트
            
        Returns:
            통합된 규칙 딕셔너리 (새 구조)
        """
        # 모든 파일의 데이터 수집
        all_texts = []
        
        for idx, json_data in enumerate(json_data_list):
            print(f"\n[파일 {idx+1} 분석 중...]")
            
            # 텍스트 추출
            text = self._extract_text(json_data)
            all_texts.append(text)
            
            # 각 종류별 통계 추출
            self._analyze_endings(text, idx)
            self._analyze_dates(text, idx)
            self._analyze_numbers(text, idx)
            self._analyze_fonts(json_data, idx)
            self._analyze_layout(json_data, idx)
            self._analyze_bullets(json_data, idx)
        
        # 통계 기반으로 규칙 생성
        unified_rules = self._generate_unified_rules(all_texts)
        
        return unified_rules
    
    def _extract_text(self, json_data: Dict[str, Any]) -> str:
        """JSON에서 텍스트 전체 추출"""
        all_text = []
        
        sections = json_data.get('sections', [])
        for section in sections:
            content = section.get('content', {})
            text = self._extract_text_from_content(content)
            all_text.append(text)
        
        return ' '.join(all_text)
    
    def _extract_text_from_content(self, content: Dict[str, Any]) -> str:
        """재귀적으로 텍스트 추출"""
        text_parts = []
        
        def traverse(obj):
            if isinstance(obj, dict):
                if 'hp:t' in obj and obj['hp:t'] is not None:
                    text_parts.append(str(obj['hp:t']))
                if '#text' in obj:
                    text_parts.append(str(obj['#text']))
                for value in obj.values():
                    traverse(value)
            elif isinstance(obj, list):
                for item in obj:
                    traverse(item)
        
        traverse(content)
        return ' '.join(text_parts)
    
    def _analyze_endings(self, text: str, file_idx: int):
        """문장 끝 어미 분석"""
        # 문장을 마침표/물음표/느낌표로 구분
        sentences = re.split(r'[.?!]\s+', text)
        
        for sentence in sentences:
            if len(sentence.strip()) < 5:  # 너무 짧은 문장 제외
                continue
            
            # 문장 끝에서 어미 추출 (마지막 5-10글자)
            if len(sentence) >= 5:
                ending = sentence[-10:].strip()
                # 한글 어미 패턴 (합니다, 합니다., 입니다, 입니다. 등)
                if re.match(r'[가-힣]+\.?$', ending):
                    clean_ending = ending.strip('.,!?')
                    if len(clean_ending) >= 2:
                        self.ending_distribution[clean_ending] += 1
    
    def _analyze_dates(self, text: str, file_idx: int):
        """날짜 패턴 분석"""
        date_patterns = [
            r'\d{4}\.\s*\d{1,2}\.\s*\d{1,2}',        # YYYY.MM.DD
            r'\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.',       # YYYY.MM.DD.
            r'\d{4}년\s*\d{1,2}월\s*\d{1,2}일',       # YYYY년 MM월 DD일
            r'\d{1,2}월\s*\d{1,2}일',                  # MM월 DD일
            r'\d{4}[-/]\d{1,2}[-/]\d{1,2}',            # YYYY-MM-DD
            r'\d{1,2}[-/]\d{1,2}[-/]\d{4}',            # MM-DD-YYYY
        ]
        
        for pattern in date_patterns:
            matches = re.findall(pattern, text)
            if matches:
                normalized = self._normalize_date_pattern(pattern)
                self.date_pattern_count[normalized] += len(matches)
                if normalized not in self.document_stats["date"]:
                    self.document_stats["date"][normalized] = []
                self.document_stats["date"][normalized].extend(matches[:5])
    
    def _normalize_date_pattern(self, pattern: str) -> str:
        """날짜 패턴을 표준 형식으로 변환"""
        if '년' in pattern and '월' in pattern and '일' in pattern:
            return "YYYY년 M월 D일"
        elif '년' in pattern and '월' in pattern:
            return "YYYY년 M월"
        elif r'\.' in pattern:
            return "YYYY.MM.DD"
        elif '-' in pattern:
            return "YYYY-MM-DD"
        elif '/' in pattern:
            return "YYYY/MM/DD"
        return "YYYY-MM-DD"
    
    def _analyze_numbers(self, text: str, file_idx: int):
        """숫자 포맷 분석"""
        # 천단위 콤마 포함 숫자
        comma_numbers = re.findall(r'\d{1,3}(?:,\d{3})+', text)
        if comma_numbers:
            self.number_formats["thousand_comma"] += len(comma_numbers)
        
        # 소수점 포함 숫자
        decimal_numbers = re.findall(r'\d+\.\d+', text)
        if decimal_numbers:
            self.number_formats["decimal"] += len(decimal_numbers)
        
        # 퍼센트
        percent_numbers = re.findall(r'\d+(?:\.\d+)?%', text)
        if percent_numbers:
            self.number_formats["percent"] += len(percent_numbers)
    
    def _analyze_fonts(self, json_data: Dict[str, Any], file_idx: int):
        """폰트 정보 분석"""
        sections = json_data.get('sections', [])
        
        for section in sections:
            content = section.get('content', {})
            self._extract_font_properties(content)
    
    def _extract_font_properties(self, obj: Any, depth: int = 0):
        """재귀적으로 폰트 속성 추출"""
        if depth > 15:
            return
        
        if isinstance(obj, dict):
            # charPr 찾기
            char_pr = obj.get('charPr') or obj.get('hh:charPr')
            if char_pr:
                if isinstance(char_pr, list):
                    char_pr = char_pr[0] if char_pr else None
                
                if isinstance(char_pr, dict):
                    height = char_pr.get('@height')
                    face = char_pr.get('@faceIDRef')
                    bold = char_pr.get('@bold', '0') == '1'
                    
                    if height:
                        try:
                            size = int(height) / 100  # HWPUnit → pt
                            self.font_stats[(face, size, bold)].append(1)
                        except:
                            pass
            
            for value in obj.values():
                self._extract_font_properties(value, depth + 1)
        elif isinstance(obj, list):
            for item in obj:
                self._extract_font_properties(item, depth + 1)
    
    def _analyze_layout(self, json_data: Dict[str, Any], file_idx: int):
        """레이아웃 정보 분석"""
        sections = json_data.get('sections', [])
        
        for section in sections:
            content = section.get('content', {})
            self._extract_layout_properties(content)
    
    def _extract_layout_properties(self, obj: Any, depth: int = 0):
        """레이아웃 속성 추출"""
        if depth > 15:
            return
        
        if isinstance(obj, dict):
            # 여백 정보
            if 'hp:margin' in obj:
                margin = obj['hp:margin']
                if isinstance(margin, dict):
                    left = int(margin.get('@left', 0))
                    right = int(margin.get('@right', 0))
                    top = int(margin.get('@top', 0))
                    bottom = int(margin.get('@bottom', 0))
                    
                    if left > 0:
                        # HWPUnit → mm 변환 (5669 ≈ 20mm)
                        mm_margin = {
                            'left': round(left / 283.46),
                            'right': round(right / 283.46),
                            'top': round(top / 283.46),
                            'bottom': round(bottom / 283.46)
                        }
                        self.margin_stats.append(mm_margin)
            
            for value in obj.values():
                self._extract_layout_properties(value, depth + 1)
        elif isinstance(obj, list):
            for item in obj:
                self._extract_layout_properties(item, depth + 1)
    
    def _analyze_bullets(self, json_data: Dict[str, Any], file_idx: int):
        """불릿/번호 패턴 분석"""
        text = self._extract_text(json_data)
        
        # 불릿 패턴
        bullets = re.findall(r'^[\s]*[•·▪▫]\s+', text, re.MULTILINE)
        if bullets:
            self.bullet_patterns.extend(bullets[:10])
        
        # 번호 목록 패턴
        numbered = re.findall(r'^[\s]*\d+[.)]\s+', text, re.MULTILINE)
        if numbered:
            self.bullet_patterns.extend(numbered[:10])
    
    def _generate_unified_rules(self, all_texts: List[str]) -> Dict[str, Any]:
        """통계 기반으로 통합 규칙 생성 (새 구조)"""
        rules = {}
        
        # A. 문장/언어 규칙
        rules["sentence"] = self._generate_sentence_rules()
        
        # B. 레이아웃/서식 규칙
        rules["fonts"] = self._generate_font_rules()
        rules["spacing"] = self._generate_spacing_rules()
        rules["margin"] = self._generate_margin_rules()
        rules["indent"] = self._generate_indent_rules()
        rules["bullets"] = self._generate_bullet_rules()
        rules["tables"] = self._generate_table_rules()
        
        # C. 문서 메타 & 정책
        rules["policy"] = self._generate_policy_rules()
        
        # 통계 정보 추가
        rules["_stats"] = self.document_stats
        
        return rules
    
    def _generate_sentence_rules(self) -> Dict[str, Any]:
        """문장 관련 규칙 생성"""
        # 어미 분포에서 상위 3개 선택
        top_endings = self.ending_distribution.most_common(5)
        
        return {
            "ending": {
                "allow": [ending for ending, count in top_endings],
                "force_apply": True
            },
            "tone": "formal",  # 기본값
            "honorific": True
        }
    
    def _generate_font_rules(self) -> Dict[str, Any]:
        """폰트 규칙 생성"""
        # 가장 많이 사용된 폰트 조합 찾기
        if not self.font_stats:
            return {
                "heading1": {"name": "맑은 고딕", "size": 14, "bold": True},
                "body": {"name": "나눔명조", "size": 10, "bold": False}
            }
        
        # 통계 분석
        font_counts = Counter()
        size_counts = Counter()
        bold_count = 0
        
        for (face, size, bold), count_list in self.font_stats.items():
            font_counts[face] += len(count_list)
            size_counts[size] += len(count_list)
            if bold:
                bold_count += len(count_list)
        
        # 가장 많이 사용된 크기
        most_common_sizes = size_counts.most_common(3)
        
        return {
            "heading1": {
                "name": "맑은 고딕",
                "size": int(most_common_sizes[0][0]) if most_common_sizes else 14,
                "bold": True
            },
            "body": {
                "name": "나눔명조",
                "size": int(most_common_sizes[-1][0]) if most_common_sizes else 10,
                "line_spacing": 160
            }
        }
    
    def _generate_spacing_rules(self) -> Dict[str, Any]:
        """띄어쓰기 규칙 생성"""
        return {
            "line": 160,
            "paragraph_before": 0,
            "paragraph_after": 10
        }
    
    def _generate_margin_rules(self) -> Dict[str, Any]:
        """여백 규칙 생성"""
        if not self.margin_stats:
            return {"top": 20, "bottom": 20, "left": 20, "right": 20}
        
        # 평균값 계산
        avg_margin = {
            'left': int(sum(m['left'] for m in self.margin_stats) / len(self.margin_stats)),
            'right': int(sum(m['right'] for m in self.margin_stats) / len(self.margin_stats)),
            'top': int(sum(m['top'] for m in self.margin_stats) / len(self.margin_stats)),
            'bottom': int(sum(m['bottom'] for m in self.margin_stats) / len(self.margin_stats))
        }
        
        return avg_margin
    
    def _generate_indent_rules(self) -> Dict[str, Any]:
        """들여쓰기 규칙 생성"""
        return {"first_line": 2}
    
    def _generate_bullet_rules(self) -> Dict[str, Any]:
        """불릿 규칙 생성"""
        return {
            "unordered": ["•"],
            "ordered": ["1.", "(1)", "①"],
            "level_indent": [0, 2, 4]
        }
    
    def _generate_table_rules(self) -> Dict[str, Any]:
        """표 규칙 생성"""
        return {
            "header_bold": True,
            "border": "thin",
            "cell_padding": 2
        }
    
    def _generate_policy_rules(self) -> Dict[str, Any]:
        """정책 규칙 생성"""
        return {
            "conflict_priority": ["company", "team", "user"],
            "strictness": {
                "ending": "force",
                "date": "force",
                "comma": "warn"
            }
        }
