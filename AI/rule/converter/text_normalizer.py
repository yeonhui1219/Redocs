"""
공통 텍스트 정규화 모듈
- 제목 줄 인식 + 강제 개행
- 문장 내부 띄어쓰기 규칙
- ML 보정 (PyKoSpacing)
"""
import re


class TextNormalizer:
    """텍스트 정규화 클래스"""
    
    def __init__(self):
        # 섹션 제목 패턴 정의
        self.SECTION_TITLES = r"(개요|진행\s*현황|주요\s*성과|향후\s*계획|결론)"
    
    def normalize(self, raw: str) -> str:
        """normalize_text_for_rules의 alias (표준 인터페이스)"""
        return self.normalize_text_for_rules(raw)
    
    def normalize_text_for_rules(self, raw_text: str) -> str:
        """전체 텍스트 정규화 파이프라인"""
        text = raw_text
        
        # 1단계: 제목 줄 인식 + 강제 개행
        text = self.split_heading_and_body(text)
        
        # 2단계: 문장 내부 띄어쓰기 규칙
        text = self.light_spacing_rules(text)
        
        # 3단계: ML 보정 (옵션)
        text = self.ml_spacing(text)
        
        return text
    
    def split_heading_and_body(self, text: str) -> str:
        """제목 줄 인식 + 강제 개행"""
        # ❶ 숫자. 제목 바로 뒤에 본문이 붙은 경우 → 개행
        #    예: "5. 결론Redocs 는…" → "5. 결론\nRedocs 는…"
        pattern1 = re.compile(rf"(^\s*\d+\.\s*{self.SECTION_TITLES})(?=[^\n])", re.MULTILINE)
        text = pattern1.sub(r"\1\n", text)
        
        # ❷ 괄호형 제목도 제목으로 승격 (예: "성과(주요)" → 제목으로 인식)
        #    제목 줄 끝인데 마침표/콜론 없이 글자가 붙으면 개행
        pattern2 = re.compile(rf"(^\s*{self.SECTION_TITLES}\s*\([^)]+\))(?=[^\n])", re.MULTILINE)
        text = pattern2.sub(r"\1\n", text)
        
        # ❸ "2 진행현황" 처럼 점이 빠진 경우 보정
        pattern3 = re.compile(rf"(^\s*)(\d+)\s+({self.SECTION_TITLES})\s*$", re.MULTILINE)
        text = pattern3.sub(r"\1\2. \3", text)
        
        return text
    
    def light_spacing_rules(self, text: str) -> str:
        """문장 내부 띄어쓰기 규칙 (가볍고 안전한 1차 교정)"""
        
        # 유니코드/전각 기호 정규화
        text = text.replace("：", ":").replace("／", "/").replace("．", ".").replace("－", "-")
        
        # 1) 한영 경계 공백 추가
        text = re.sub(r"([A-Za-z])([가-힣])", r"\1 \2", text)
        text = re.sub(r"([가-힣])([A-Za-z])", r"\1 \2", text)
        
        # 2) 영문+조사 붙이기 (자주 쓰는 조사만)
        PARTICLES = r"(은|는|이|가|을|를|과|와|의|도|으로|로|만|에서|까지|부터)"
        text = re.sub(rf"([A-Za-z0-9\)\]])\s+{PARTICLES}\b", r"\1\2", text)
        
        # 3) 숫자+단위 붙이기 (년/월/일/분기 등)
        UNITS = r"(년|월|일|분기|시|분|초|단계|페이지|쪽)"
        text = re.sub(rf"(\d+)\s+{UNITS}", r"\1\2", text)
        
        # 4) 콜론 규칙 (라벨: 값) — 라벨 후보 앞뒤 공백 정리
        LABELS = r"(보고서명|부서|작성자|작성일자|작성일)"
        text = re.sub(rf"({LABELS})\s*:\s*", r"\1: ", text)
        # '작성일' → '작성일자' 통일
        text = re.sub(r"작성일(?=[^자]|$)", "작성일자", text)
        
        # 5) 날짜 규칙: 25/10/28, 2025. 10. 28 → 2025.10.28
        def _norm_date(m):
            y, mth, d = m.group(1), m.group(2), m.group(3)
            if len(y) == 2:
                y = "20" + y
            return f"{y}.{int(mth):02d}.{int(d):02d}"
        text = re.sub(r"(\d{2,4})[./-]\s*(\d{1,2})[./-]\s*(\d{1,2})", _norm_date, text)
        
        # 6) 마침표/콤마 앞 공백 제거, 연속 공백 1칸
        text = re.sub(r"\s+([,.])", r"\1", text)
        text = re.sub(r"[ \t]{2,}", " ", text)
        
        return text
    
    def ml_spacing(self, text: str) -> str:
        """ML 보정 — PyKoSpacing (선택사항)"""
        try:
            from pykospacing import Spacing
            sp = Spacing()
        except Exception:
            return text  # 라이브러리 없으면 생략
        
        # 문장 기준으로 보정 (문장 분리는 선택)
        try:
            import kss
            sents = kss.split_sentences(text)
        except Exception:
            sents = text.splitlines()
        
        fixed = []
        for line in sents:
            if not line.strip():
                fixed.append(line)
                continue
            fixed.append(sp(line))
        return "\n".join(fixed)
    
    def determine_style(self, line: str, line_num: int = 0) -> str:
        """스타일 판단 (공통 로직)"""
        line = line.strip()
        
        # 1. 메타 정보 (보고서명, 부서, 작성자, 작성일자)
        if any(key in line for key in ['보고서명', '부서', '작성자', '작성일자']):
            return 'meta'
        
        # 2. 제목 (숫자로 시작하거나 특정 패턴)
        if (re.match(r'^\d+\.', line) or 
            re.match(r'^\s*[가-힣]+\s*\([^)]+\)', line) or
            any(kw in line for kw in ['개요', '진행현황', '성과', '향후 계획', '결론'])):
            return 'Heading1'
        
        # 3. 목록 항목 (하이픈으로 시작)
        if line.strip().startswith('-') or line.strip().startswith('•'):
            return 'List'
        
        # 4. 기본 본문
        return 'BodyText'

