"""
템플릿 집계: 지문 집계 및 안정성 계산
- 지문별 support 계산 (가중 지원도 포함)
- confidence 계산 (위치/폰트/색상/선 안정성)
- 승격 기준 판단
"""
import math
import statistics
from typing import Dict, List, Any, Optional, Tuple
from collections import defaultdict
from datetime import datetime, timedelta


class ElementStats:
    """요소 통계"""
    def __init__(self, fingerprint: str, count: int, support: float, support_weighted: float,
                 confidence: float, confidence_breakdown: Dict[str, float],
                 positions: List[Dict[str, float]], fonts: List[Dict[str, Any]],
                 colors: List[str], styles: List[Dict[str, Any]],
                 document_ids: List[str], document_dates: List[datetime]):
        self.fingerprint = fingerprint
        self.count = count
        self.support = support
        self.support_weighted = support_weighted
        self.confidence = confidence
        self.confidence_breakdown = confidence_breakdown
        self.positions = positions
        self.fonts = fonts
        self.colors = colors
        self.styles = styles
        self.document_ids = document_ids
        self.document_dates = document_dates


class TemplateAggregator:
    """템플릿 집계기"""
    
    # 가중치 설정 (시간 가중)
    TIME_WEIGHTS = {
        'recent': 1.0,      # 최근 6개월
        'medium': 0.7,       # 6-12개월
        'old': 0.4,          # 12개월 이상
    }
    
    # 신뢰도 계산 가중치 (요소 타입별)
    CONFIDENCE_WEIGHTS = {
        'text': {'pos': 0.3, 'font': 0.4, 'color': 0.2, 'style': 0.1},
        'line': {'pos': 0.2, 'font': 0.0, 'color': 0.2, 'style': 0.6},
        'box': {'pos': 0.3, 'font': 0.0, 'color': 0.3, 'style': 0.4},
        'logo': {'pos': 0.4, 'font': 0.0, 'color': 0.0, 'style': 0.6},
    }
    
    # 임계치 설정
    THRESHOLDS = {
        'position_var_pct': 1.5,  # 위치 변동 허용 (%)
        'font_size_var_pt': 0.5,  # 폰트 크기 변동 허용 (pt)
        'line_width_var_pt': 0.2,  # 선 굵기 변동 허용 (pt)
        'line_length_var_pct': 3.0,  # 선 길이 변동 허용 (%)
        'color_delta_e': 3.0,  # 색상 차이 허용 (ΔE2000)
    }
    
    def __init__(self, base_date: Optional[datetime] = None, deduplicate_by_date: bool = True):
        """
        Args:
            base_date: 기준 날짜 (가중치 계산용, None이면 현재 날짜)
            deduplicate_by_date: 동일 날짜 문서 중복 다운웨이트 (표본 추정 편향 방지)
        """
        self.base_date = base_date or datetime.now()
        self.deduplicate_by_date = deduplicate_by_date
        self.elements_by_fingerprint: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.document_weights: Dict[str, float] = {}
        self.document_dates: Dict[str, datetime] = {}  # 문서별 날짜
        self.document_publishers: Dict[str, str] = {}  # 문서별 발행자
    
    def calculate_time_weight(self, doc_date: datetime) -> float:
        """시간 가중치 계산"""
        if not doc_date:
            return 1.0
        
        delta = self.base_date - doc_date
        
        if delta.days <= 180:  # 6개월 이내
            return self.TIME_WEIGHTS['recent']
        elif delta.days <= 365:  # 6-12개월
            return self.TIME_WEIGHTS['medium']
        else:  # 12개월 이상
            return self.TIME_WEIGHTS['old']
    
    def add_document(self, elements: List[Dict[str, Any]], doc_id: str, 
                     doc_date: Optional[datetime] = None, publisher: Optional[str] = None):
        """문서의 요소들을 집계에 추가"""
        weight = self.calculate_time_weight(doc_date) if doc_date else 1.0
        
        # 표본 추정 편향 방지: 동일 날짜 문서 그룹 가중치
        if self.deduplicate_by_date and doc_date:
            date_key = doc_date.date()
            same_date_docs = [d for d, dt in self.document_dates.items() 
                             if dt and dt.date() == date_key]
            if same_date_docs:
                # 동일 날짜 문서가 있으면 가중치 감소
                weight = weight / (len(same_date_docs) + 1)
        
        self.document_weights[doc_id] = weight
        if doc_date:
            self.document_dates[doc_id] = doc_date
        if publisher:
            self.document_publishers[doc_id] = publisher
        
        for elem in elements:
            fingerprint = elem.get('fingerprint')
            if not fingerprint:
                continue
            
            elem_with_meta = elem.copy()
            elem_with_meta['doc_id'] = doc_id
            elem_with_meta['doc_date'] = doc_date
            elem_with_meta['weight'] = weight
            elem_with_meta['publisher'] = publisher
            
            self.elements_by_fingerprint[fingerprint].append(elem_with_meta)
    
    def calculate_position_stability(self, positions: List[Dict[str, float]]) -> float:
        """위치 안정성 점수 계산"""
        if len(positions) < 2:
            return 1.0
        
        x_values = [p.get('x_pct', 0) for p in positions]
        y_values = [p.get('y_pct', 0) for p in positions]
        
        var_x = statistics.variance(x_values) if len(x_values) > 1 else 0
        var_y = statistics.variance(y_values) if len(y_values) > 1 else 0
        
        # pos_score = exp(-sqrt(var_x% + var_y%))
        variance_sum = math.sqrt(var_x + var_y)
        pos_score = math.exp(-variance_sum / self.THRESHOLDS['position_var_pct'])
        
        return max(0.0, min(1.0, pos_score))
    
    def calculate_font_stability(self, fonts: List[Dict[str, Any]]) -> float:
        """폰트 안정성 점수 계산"""
        if not fonts:
            return 1.0
        
        # 폰트 이름 일치 여부
        font_names = [f.get('name', '') for f in fonts]
        name_consistent = len(set(font_names)) == 1
        name_score = 1.0 if name_consistent else 0.5
        
        # 폰트 크기 변동
        sizes = [f.get('size_pt', 0) for f in fonts if f.get('size_pt')]
        if sizes:
            size_mean = statistics.mean(sizes)
            size_var = statistics.variance(sizes) if len(sizes) > 1 else 0
            size_delta = math.sqrt(size_var)
            # font_score = exp(-abs(Δsize_pt)/0.5) * 1(font_name 동일)
            size_score = math.exp(-size_delta / self.THRESHOLDS['font_size_var_pt'])
        else:
            size_score = 1.0
        
        return name_score * size_score
    
    def calculate_color_stability(self, colors: List[str]) -> float:
        """색상 안정성 점수 계산"""
        if not colors:
            return 1.0
        
        # 정확 일치 여부
        unique_colors = set(colors)
        if len(unique_colors) == 1:
            return 1.0
        
        # TODO: ΔE2000 계산 (현재는 간단히 처리)
        # color_score = 1(정확일치) or exp(-ΔE/3)
        # 일단 정확 일치가 아니면 0.5로 처리
        return 0.5
    
    def calculate_line_stability(self, styles: List[Dict[str, Any]]) -> float:
        """선 안정성 점수 계산"""
        if not styles:
            return 1.0
        
        # 선 굵기 변동
        widths = [s.get('line_width_pt', 0) for s in styles if s.get('line_width_pt')]
        if widths:
            width_mean = statistics.mean(widths)
            width_var = statistics.variance(widths) if len(widths) > 1 else 0
            width_delta = math.sqrt(width_var)
            width_score = math.exp(-width_delta / self.THRESHOLDS['line_width_var_pt'])
        else:
            width_score = 1.0
        
        # 선 길이 변동
        lengths = [s.get('length_pct', 0) for s in styles if s.get('length_pct')]
        if lengths:
            length_mean = statistics.mean(lengths)
            length_var = statistics.variance(lengths) if len(lengths) > 1 else 0
            length_delta = math.sqrt(length_var)
            length_score = math.exp(-length_delta / self.THRESHOLDS['line_length_var_pct'])
        else:
            length_score = 1.0
        
        # line_score = exp(-abs(Δwidth_pt)/0.2) * exp(-abs(Δlength%)/3)
        return width_score * length_score
    
    def calculate_confidence(self, element_type: str, stats: ElementStats) -> Tuple[float, Dict[str, float]]:
        """신뢰도 계산"""
        weights = self.CONFIDENCE_WEIGHTS.get(element_type, self.CONFIDENCE_WEIGHTS['text'])
        
        # 위치 안정성
        pos_score = self.calculate_position_stability(stats.positions)
        
        # 폰트 안정성
        font_score = self.calculate_font_stability(stats.fonts)
        
        # 색상 안정성
        color_score = self.calculate_color_stability(stats.colors)
        
        # 스타일 안정성 (선/박스)
        style_score = self.calculate_line_stability(stats.styles) if element_type in ['line', 'box'] else 1.0
        
        # 가중 평균
        confidence = (
            weights['pos'] * pos_score +
            weights['font'] * font_score +
            weights['color'] * color_score +
            weights['style'] * style_score
        )
        
        breakdown = {
            'position': pos_score,
            'font': font_score,
            'color': color_score,
            'style': style_score,
        }
        
        return confidence, breakdown
    
    def aggregate(self) -> Dict[str, ElementStats]:
        """집계 수행"""
        total_docs = len(self.document_weights)
        total_weight = sum(self.document_weights.values())
        
        stats_by_fingerprint = {}
        
        for fingerprint, elements in self.elements_by_fingerprint.items():
            if not elements:
                continue
            
            # 기본 통계
            count = len(elements)
            support = count / total_docs if total_docs > 0 else 0.0
            
            # 가중 지원도
            weighted_count = sum(elem.get('weight', 1.0) for elem in elements)
            support_weighted = weighted_count / total_weight if total_weight > 0 else 0.0
            
            # 요소 정보 수집
            positions = [elem.get('bbox_pct', {}) for elem in elements]
            fonts = [elem.get('font', {}) for elem in elements if elem.get('font')]
            colors = [elem.get('font', {}).get('color_hex', '') for elem in elements if elem.get('font')]
            styles = [elem.get('style', {}) for elem in elements if elem.get('style')]
            document_ids = list(set(elem.get('doc_id', '') for elem in elements))
            document_dates = [elem.get('doc_date') for elem in elements if elem.get('doc_date')]
            
            # 요소 타입 (첫 번째 요소 기준)
            element_type = elements[0].get('type', 'text')
            
            stats = ElementStats(
                fingerprint=fingerprint,
                count=count,
                support=support,
                support_weighted=support_weighted,
                confidence=0.0,  # 나중에 계산
                confidence_breakdown={},
                positions=positions,
                fonts=fonts,
                colors=colors,
                styles=styles,
                document_ids=document_ids,
                document_dates=document_dates,
            )
            
            # 신뢰도 계산
            confidence, breakdown = self.calculate_confidence(element_type, stats)
            stats.confidence = confidence
            stats.confidence_breakdown = breakdown
            
            stats_by_fingerprint[fingerprint] = stats
        
        return stats_by_fingerprint
    
    def get_promotion_candidates(self, stats_by_fingerprint: Dict[str, ElementStats], 
                                 min_documents: int = 3,
                                 min_support_ratio: float = 0.5) -> Dict[str, ElementStats]:
        """
        승격 후보 요소 추출
        
        Args:
            stats_by_fingerprint: 집계된 통계
            min_documents: 최소 문서 수 (절대값)
            min_support_ratio: 최소 지원도 비율 (0.0 ~ 1.0)
            
        Returns:
            승격 후보 요소들 (필수/선택/제외 분류)
        """
        total_docs = len(self.document_weights)
        
        # 문서 수에 따른 동적 임계치 조정
        if total_docs == 2:
            # 2개 문서: 매우 엄격 (100% support 필요)
            threshold_support = 1.0
            threshold_confidence = 0.90
        elif total_docs == 3:
            # 3개 문서: 엄격 (66% 이상)
            threshold_support = 0.66
            threshold_confidence = 0.85
        elif total_docs == 4:
            # 4개 문서: 보통 (50% 이상)
            threshold_support = 0.50
            threshold_confidence = 0.80
        elif total_docs < 7:
            # 5-6개 문서: 보통 (50% 이상)
            threshold_support = 0.50
            threshold_confidence = 0.75
        else:
            # 7개 이상: 표준 (70% 이상)
            threshold_support = 0.70
            threshold_confidence = 0.75
        
        candidates = {
            'required': {},  # 필수 요소 (support ≥ 85%, confidence ≥ threshold)
            'optional': {},  # 선택 요소 (70% ≤ support < 85%, confidence ≥ threshold)
            'excluded': {},  # 제외 요소 (support < 70% 또는 confidence < threshold)
        }
        
        excluded_reasons = {'insufficient_docs': 0, 'low_confidence': 0, 'low_support': 0}
        
        for fingerprint, stats in stats_by_fingerprint.items():
            # 실제 문서 수 계산 (같은 문서에 여러 번 나타날 수 있으므로 document_ids 사용)
            actual_doc_count = len(stats.document_ids) if stats.document_ids else stats.count
            
            # 비율 계산: 실제 문서 수 / 전체 문서 수
            actual_support_ratio = actual_doc_count / total_docs if total_docs > 0 else 0
            
            # 절대값과 비율 중 하나라도 만족하지 못하면 제외
            if actual_doc_count < min_documents or actual_support_ratio < min_support_ratio:
                candidates['excluded'][fingerprint] = stats
                excluded_reasons['insufficient_docs'] += 1
                continue
            
            # 신뢰도 게이트
            if stats.confidence < threshold_confidence:
                candidates['excluded'][fingerprint] = stats
                excluded_reasons['low_confidence'] += 1
                continue
            
            # 지원도 기반 분류 (문서 수에 따라 동적 조정)
            # actual_support_ratio는 위에서 이미 계산됨 (실제 문서 수 / 전체 문서 수)
            
            # 필수 요소: 높은 support (문서 수에 따라 조정)
            if total_docs <= 3:
                required_support = 1.0  # 2-3개 문서: 100%
            elif total_docs <= 5:
                required_support = 0.80  # 4-5개 문서: 80%
            else:
                required_support = 0.85  # 6개 이상: 85%
            
            # 선택 요소: 중간 support
            if total_docs <= 3:
                optional_support = 0.66  # 2-3개 문서: 66%
            elif total_docs <= 5:
                optional_support = 0.60  # 4-5개 문서: 60%
            else:
                optional_support = 0.70  # 6개 이상: 70%
            
            # 실제 문서 비율(actual_support_ratio)을 사용하여 분류
            # support_weighted는 가중치를 고려한 값이므로, 실제 문서 비율이 더 정확함
            if actual_support_ratio >= required_support:
                candidates['required'][fingerprint] = stats
            elif actual_support_ratio >= optional_support:
                candidates['optional'][fingerprint] = stats
            else:
                candidates['excluded'][fingerprint] = stats
                excluded_reasons['low_support'] += 1
        
        # 제외 이유 통계를 반환값에 포함
        candidates['_excluded_reasons'] = excluded_reasons
        
        return candidates

