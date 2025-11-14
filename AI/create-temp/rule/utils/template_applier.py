"""
템플릿 적용: 새 문서에 공통 양식 적용
- 매칭 알고리즘
- 텍스트 교체
- 경고/수동 승인 처리
"""
import math
from typing import Dict, List, Any, Optional, Tuple
from pathlib import Path
from utils.template_extractor import TemplateExtractor, LayoutElement
from utils.template_freezer import FrozenElement
from dataclasses import asdict


class TemplateApplier:
    """템플릿 적용기"""
    
    def __init__(self, tolerance_multiplier: float = 1.0):
        """
        Args:
            tolerance_multiplier: 허용 오차 배율 (1.0 = 기본값, 1.5 = 더 관대)
        """
        self.tolerance_multiplier = tolerance_multiplier
        self.extractor = TemplateExtractor()
    
    def calculate_distance(self, pos1: Dict[str, float], pos2: Dict[str, float]) -> float:
        """두 위치 간 거리 계산 (유클리드 거리)"""
        dx = pos1.get('x_pct', 0) - pos2.get('x_pct', 0)
        dy = pos1.get('y_pct', 0) - pos2.get('y_pct', 0)
        return math.sqrt(dx * dx + dy * dy)
    
    def match_element(self, element: LayoutElement, template_elem: FrozenElement) -> Tuple[bool, float, List[str]]:
        """
        요소와 템플릿 요소 매칭
        
        Returns:
            (매칭 성공 여부, 신뢰도 점수, 불일치 필드 리스트)
        """
        mismatches = []
        confidence = 1.0
        
        # 타입 일치
        if element.type != template_elem.type:
            return False, 0.0, ['type']
        
        # 위치 매칭
        tolerance = template_elem.tolerance or {}
        pos_tolerance = tolerance.get('pos_pct', 1.5) * self.tolerance_multiplier
        
        distance = self.calculate_distance(
            element.bbox_pct,
            {'x_pct': template_elem.x_pct, 'y_pct': template_elem.y_pct}
        )
        
        if distance > pos_tolerance:
            mismatches.append('position')
            confidence *= 0.5
        
        # 텍스트 매칭 (라벨 기반)
        if element.type == 'text':
            # text_norm 일치 확인
            if template_elem.text_norm:
                if element.text_norm != template_elem.text_norm:
                    # 부분 매칭 (라벨만 일치)
                    if self._is_label_match(element.text_norm, template_elem.text_norm):
                        confidence *= 0.8  # 라벨만 일치하면 신뢰도 감소
                    else:
                        mismatches.append('text')
                        confidence *= 0.3
            
            # 폰트 매칭
            if template_elem.font and element.font:
                font_tolerance = tolerance.get('size_pt', 0.5) * self.tolerance_multiplier
                
                size_diff = abs(element.font.get('size_pt', 0) - template_elem.font.get('size_pt', 0))
                if size_diff > font_tolerance:
                    mismatches.append('font_size')
                    confidence *= 0.7
                
                if element.font.get('name', '') != template_elem.font.get('name', ''):
                    mismatches.append('font_name')
                    confidence *= 0.6
                
                if element.font.get('color_hex', '') != template_elem.font.get('color_hex', ''):
                    mismatches.append('font_color')
                    confidence *= 0.8
        
        # 스타일 매칭 (선/박스)
        if element.type in ['line', 'box'] and template_elem.style and element.style:
            if element.type == 'line':
                width_tolerance = tolerance.get('line_width_pt', 0.2) * self.tolerance_multiplier
                width_diff = abs(
                    element.style.get('line_width_pt', 0) - 
                    template_elem.style.get('line_width_pt', 0)
                )
                if width_diff > width_tolerance:
                    mismatches.append('line_width')
                    confidence *= 0.7
        
        return confidence >= 0.5, confidence, mismatches
    
    def _is_label_match(self, text1: str, text2: str) -> bool:
        """라벨만 일치하는지 확인"""
        # 라벨 패턴 추출 (예: "문의처 :" 부분만)
        label_patterns = [
            r'^([^:：]+[:：])',  # 콜론 이전 부분
        ]
        
        import re
        for pattern in label_patterns:
            match1 = re.match(pattern, text1)
            match2 = re.match(pattern, text2)
            if match1 and match2:
                return match1.group(1).strip() == match2.group(1).strip()
        
        return False
    
    def apply_template(self, 
                      elements: List[LayoutElement], 
                      template: Dict[str, Any],
                      doc_id: str = None) -> Dict[str, Any]:
        """
        템플릿 적용
        
        Args:
            elements: 문서의 원시 요소들
            template: frozen_template.json 데이터
            doc_id: 문서 ID
            
        Returns:
            적용 결과 (매칭된 요소, 경고, 수동 승인 필요 항목)
        """
        template_elements = template.get('elements', [])
        
        matched = []
        warnings = []
        manual_approval = []
        
        for template_elem_dict in template_elements:
            # dict를 FrozenElement로 변환
            template_elem = FrozenElement(
                id=template_elem_dict.get('id', ''),
                type=template_elem_dict.get('type', 'text'),
                page=template_elem_dict.get('page', 1),
                y_pct=template_elem_dict.get('y_pct', 0),
                x_pct=template_elem_dict.get('x_pct', 0),
                width_pct=template_elem_dict.get('width_pct'),
                height_pct=template_elem_dict.get('height_pct'),
                text=template_elem_dict.get('text'),
                text_norm=template_elem_dict.get('text_norm'),
                font=template_elem_dict.get('font'),
                style=template_elem_dict.get('style'),
                tolerance=template_elem_dict.get('tolerance', {}),
                support=template_elem_dict.get('support', 0.0),
                confidence=template_elem_dict.get('confidence', 0.0),
                confidence_breakdown=template_elem_dict.get('confidence_breakdown', {}),
                fingerprint=template_elem_dict.get('fingerprint', ''),
            )
            
            # 매칭 시도
            best_match = None
            best_confidence = 0.0
            best_mismatches = []
            
            for elem in elements:
                if elem.type != template_elem.type:
                    continue
                
                is_match, confidence, mismatches = self.match_element(elem, template_elem)
                
                if is_match and confidence > best_confidence:
                    best_match = elem
                    best_confidence = confidence
                    best_mismatches = mismatches
            
            if best_match:
                if best_confidence >= 0.8:
                    # 자동 적용
                    matched.append({
                        'template_id': template_elem.id,
                        'element_id': best_match.id,
                        'confidence': best_confidence,
                        'action': 'auto_apply',
                    })
                else:
                    # 경고 (신뢰도 0.5-0.8)
                    warnings.append({
                        'template_id': template_elem.id,
                        'element_id': best_match.id,
                        'confidence': best_confidence,
                        'mismatches': best_mismatches,
                        'action': 'warning',
                    })
            else:
                # 매칭 실패 → 수동 승인 필요
                manual_approval.append({
                    'template_id': template_elem.id,
                    'template_element': template_elem_dict,
                    'reason': 'No matching element found',
                    'action': 'manual_approval',
                })
        
        return {
            'doc_id': doc_id,
            'matched': matched,
            'warnings': warnings,
            'manual_approval': manual_approval,
            'match_rate': len(matched) / len(template_elements) if template_elements else 0.0,
        }
    
    def replace_text_only(self, element: LayoutElement, template_elem: FrozenElement) -> LayoutElement:
        """텍스트만 교체 (양식은 그대로)"""
        # 텍스트가 변수인 경우만 교체
        if template_elem.text_norm and '{' in template_elem.text_norm:
            # 마스킹된 부분만 교체
            # TODO: 실제 값 추출 및 교체 로직
            pass
        
        # 폰트/스타일/좌표는 템플릿 값으로 고정
        if template_elem.font:
            element.font = template_elem.font.copy()
        
        if template_elem.style:
            element.style = template_elem.style.copy()
        
        # 좌표는 템플릿 값으로 고정
        element.bbox_pct = {
            'x_pct': template_elem.x_pct,
            'y_pct': template_elem.y_pct,
        }
        if template_elem.width_pct:
            element.bbox_pct['width_pct'] = template_elem.width_pct
        if template_elem.height_pct:
            element.bbox_pct['height_pct'] = template_elem.height_pct
        
        return element

