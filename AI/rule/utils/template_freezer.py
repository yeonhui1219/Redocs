"""
템플릿 고정: 승격된 요소를 frozen_template.json으로 저장
- 버전 관리
- 롤백 지원
- 예외/수동 승인 큐 관리
"""
import json
from typing import Dict, List, Any, Optional
from pathlib import Path
from dataclasses import dataclass, asdict
from datetime import datetime


@dataclass
class FrozenElement:
    """고정된 템플릿 요소"""
    id: str
    type: str
    page: int
    y_pct: float
    x_pct: float
    width_pct: Optional[float] = None
    height_pct: Optional[float] = None
    text: Optional[str] = None
    text_norm: Optional[str] = None
    font: Optional[Dict[str, Any]] = None
    style: Optional[Dict[str, Any]] = None
    tolerance: Optional[Dict[str, float]] = None  # pos_pct, size_pt, etc.
    support: float = 0.0
    confidence: float = 0.0
    confidence_breakdown: Optional[Dict[str, float]] = None
    fingerprint: str = ""
    # Locator 정보 (우선순위: bookmark > text_exact > text_regex > region > style_name)
    locator: Optional[Dict[str, Any]] = None  # {type: "bookmark"/"text_exact"/"text_regex"/"region"/"style_name", ...}
    locked: bool = True  # 템플릿 우선 적용 여부
    style_fingerprint: Optional[str] = None  # 검증용 스타일 해시


@dataclass
class FrozenTemplate:
    """고정된 템플릿"""
    version: str
    publisher: str
    created_at: str
    source_set: List[str]  # 참여 문서 리스트
    total_documents: int
    elements: List[FrozenElement]
    promotion_criteria: Dict[str, Any]  # 승격 기준 정보


class TemplateFreezer:
    """템플릿 고정기"""
    
    def __init__(self, output_dir: str = "output"):
        self.output_dir = Path(output_dir)
        self.template_dir = self.output_dir / "templates"
        self.template_dir.mkdir(parents=True, exist_ok=True)
        
        self.approval_queue_dir = self.output_dir / "approval_queue"
        self.approval_queue_dir.mkdir(parents=True, exist_ok=True)
        
        self.anomalies_dir = self.output_dir / "anomalies"
        self.anomalies_dir.mkdir(parents=True, exist_ok=True)
    
    def _generate_locator(self, element: Dict[str, Any]) -> Dict[str, Any]:
        """요소에서 locator 생성 (우선순위: bookmark > text_exact > text_regex > region > style_name)"""
        # 1. bookmark (최우선)
        bookmark = element.get('bookmark')
        if bookmark:
            return {
                'type': 'bookmark',
                'name': bookmark
            }
        
        # 2. text_exact (정확한 텍스트 일치)
        text = element.get('text') or element.get('text_norm')
        if text and len(text.strip()) > 0:
            # 짧은 텍스트는 정확 일치로
            if len(text.strip()) < 50:
                return {
                    'type': 'text_exact',
                    'text': text.strip()
                }
            # 긴 텍스트는 정규식으로
            else:
                # 특수문자 이스케이프
                import re
                escaped = re.escape(text.strip()[:30])  # 앞 30자만
                return {
                    'type': 'text_regex',
                    'pattern': f"^{escaped}"
                }
        
        # 3. region (위치 기반)
        bbox_pct = element.get('bbox_pct', {})
        x_pct = bbox_pct.get('x_pct', 0)
        y_pct = bbox_pct.get('y_pct', 0)
        width_pct = bbox_pct.get('width_pct', 0)
        height_pct = bbox_pct.get('height_pct', 0)
        
        if width_pct > 0 and height_pct > 0:
            return {
                'type': 'region',
                'x_pct': round(x_pct, 2),
                'y_pct': round(y_pct, 2),
                'w_pct': round(width_pct, 2),
                'h_pct': round(height_pct, 2)
            }
        
        # 4. style_name
        style_name = element.get('style_name')
        if style_name:
            return {
                'type': 'style_name',
                'name': style_name
            }
        
        # 기본값: region (전체 페이지)
        return {
            'type': 'region',
            'x_pct': 0,
            'y_pct': 0,
            'w_pct': 100,
            'h_pct': 100
        }
    
    def _generate_style(self, element: Dict[str, Any]) -> Dict[str, Any]:
        """요소에서 스타일 정보 생성"""
        style = {}
        
        # 폰트 정보
        font = element.get('font', {})
        if font:
            if font.get('name'):
                style['font'] = font.get('name')
            if font.get('size_pt'):
                style['size_pt'] = font.get('size_pt')
            if font.get('bold') is not None:
                style['bold'] = font.get('bold')
            if font.get('color_hex'):
                style['color'] = font.get('color_hex')
        
        # 문단 스타일
        para_style = element.get('style', {})
        if para_style:
            if para_style.get('align'):
                style['align'] = para_style.get('align')
            if para_style.get('spacing_before'):
                style['spacing_before'] = para_style.get('spacing_before')
            if para_style.get('spacing_after'):
                style['spacing_after'] = para_style.get('spacing_after')
        
        return style
    
    def _generate_style_fingerprint(self, style: Dict[str, Any]) -> str:
        """스타일 해시 생성 (검증용)"""
        import hashlib
        components = []
        
        # 정렬된 키 순서로 해시 생성
        for key in sorted(style.keys()):
            value = style.get(key)
            if value is not None:
                components.append(f"{key}:{value}")
        
        fingerprint_str = '|'.join(components)
        return hashlib.md5(fingerprint_str.encode('utf-8')).hexdigest()
    
    def create_frozen_element(self, element: Dict[str, Any], stats: Any) -> FrozenElement:
        """요소를 FrozenElement로 변환 (locator, style, locked 포함)"""
        bbox_pct = element.get('bbox_pct', {})
        
        # Locator 생성
        locator = self._generate_locator(element)
        
        # Style 생성
        style = self._generate_style(element)
        
        # Style fingerprint 생성
        style_fingerprint = self._generate_style_fingerprint(style) if style else None
        
        # 허용 오차 범위 설정
        tolerance = {
            'pos_pct': 1.5,  # 위치 허용 오차
            'size_pt': 0.5,  # 폰트 크기 허용 오차
            'line_width_pt': 0.2,  # 선 굵기 허용 오차
            'line_length_pct': 3.0,  # 선 길이 허용 오차
        }
        
        # ID 생성 (locator 기반)
        element_id = self._generate_element_id(element, locator)
        
        return FrozenElement(
            id=element_id,
            type=element.get('type', 'text'),
            page=element.get('page', 1),
            y_pct=bbox_pct.get('y_pct', 0),
            x_pct=bbox_pct.get('x_pct', 0),
            width_pct=bbox_pct.get('width_pct'),
            height_pct=bbox_pct.get('height_pct'),
            text=element.get('text'),
            text_norm=element.get('text_norm'),
            font=element.get('font'),
            style=style,  # 생성한 style 사용
            tolerance=tolerance,
            support=stats.support_weighted,
            confidence=stats.confidence,
            confidence_breakdown=stats.confidence_breakdown,
            fingerprint=stats.fingerprint,
            locator=locator,
            locked=True,  # 기본값: 템플릿 우선
            style_fingerprint=style_fingerprint,
        )
    
    def _generate_element_id(self, element: Dict[str, Any], locator: Dict[str, Any]) -> str:
        """요소 ID 생성 (locator 기반)"""
        locator_type = locator.get('type', 'unknown')
        
        if locator_type == 'bookmark':
            return f"bookmark_{locator.get('name', 'unknown')}"
        elif locator_type == 'text_exact':
            text = locator.get('text', '')[:20]  # 앞 20자만
            return f"text_{text.replace(' ', '_').replace(':', '_')}"
        elif locator_type == 'text_regex':
            pattern = locator.get('pattern', '')[:20]
            return f"regex_{pattern.replace(' ', '_')}"
        elif locator_type == 'region':
            return f"region_{locator.get('x_pct', 0)}_{locator.get('y_pct', 0)}"
        elif locator_type == 'style_name':
            return f"style_{locator.get('name', 'unknown')}"
        else:
            # 기본값: fingerprint 기반
            return element.get('id', f"elem_{element.get('fingerprint', 'unknown')[:8]}")
    
    def freeze_template(self, 
                       publisher: str,
                       required_elements: Dict[str, Any],
                       optional_elements: Dict[str, Any],
                       excluded_elements: Dict[str, Any],
                       source_documents: List[str],
                       version: Optional[str] = None) -> str:
        """
        템플릿 고정
        
        Args:
            publisher: 발행자 (예: "BOK")
            required_elements: 필수 요소 (fingerprint -> {element, stats})
            optional_elements: 선택 요소
            excluded_elements: 제외 요소
            source_documents: 참여 문서 리스트
            version: 버전 (None이면 자동 생성)
            
        Returns:
            저장된 템플릿 파일 경로
        """
        # 버전 생성
        if not version:
            existing_versions = self._get_existing_versions(publisher)
            version = f"v{len(existing_versions) + 1}"
        
        # 필수 요소만 고정 (선택 요소는 승인 큐로)
        frozen_elements = []
        for fingerprint, data in required_elements.items():
            element = data.get('element')
            stats = data.get('stats')
            if element and stats:
                frozen_elem = self.create_frozen_element(element, stats)
                frozen_elements.append(frozen_elem)
        
        # 템플릿 생성 (elements를 dict로 변환하면서 style 정보 포함)
        elements_dict = []
        for elem in frozen_elements:
            elem_dict = asdict(elem)
            # style은 이미 FrozenElement에 포함되어 있으므로 그대로 사용
            # locator와 style_fingerprint는 이미 포함됨
            elements_dict.append(elem_dict)
        
        template = FrozenTemplate(
            version=version,
            publisher=publisher,
            created_at=datetime.now().isoformat(),
            source_set=source_documents,
            total_documents=len(source_documents),
            elements=elements_dict,
            promotion_criteria={
                'support_threshold': 0.85,
                'confidence_threshold': 0.80,
                'min_documents': 3,
            }
        )
        
        # 파일 저장
        template_path = self.template_dir / f"{publisher}_{version}.json"
        with open(template_path, 'w', encoding='utf-8') as f:
            json.dump(asdict(template), f, ensure_ascii=False, indent=2)
        
        # 선택 요소는 승인 큐로
        self._save_approval_queue(publisher, version, optional_elements)
        
        # 제외 요소는 anomalies로
        self._save_anomalies(publisher, version, excluded_elements)
        
        return str(template_path)
    
    def _get_existing_versions(self, publisher: str) -> List[str]:
        """기존 버전 목록 조회"""
        pattern = f"{publisher}_v*.json"
        versions = []
        for path in self.template_dir.glob(pattern):
            # v1, v2 등 추출
            version = path.stem.split('_')[-1]
            versions.append(version)
        return sorted(versions)
    
    def _save_approval_queue(self, publisher: str, version: str, optional_elements: Dict[str, Any]):
        """선택 요소를 승인 큐로 저장"""
        queue_path = self.approval_queue_dir / f"{publisher}_{version}_queue.json"
        
        queue_items = []
        for fingerprint, data in optional_elements.items():
            element = data.get('element')
            stats = data.get('stats')
            if element and stats:
                queue_items.append({
                    'fingerprint': fingerprint,
                    'element': element,
                    'stats': {
                        'support': stats.support_weighted,
                        'confidence': stats.confidence,
                        'count': stats.count,
                    },
                    'reason': f"Support {stats.support_weighted:.2%} (70-85% range)",
                })
        
        if queue_items:
            with open(queue_path, 'w', encoding='utf-8') as f:
                json.dump({
                    'publisher': publisher,
                    'version': version,
                    'created_at': datetime.now().isoformat(),
                    'items': queue_items,
                }, f, ensure_ascii=False, indent=2)
    
    def _save_anomalies(self, publisher: str, version: str, excluded_elements: Dict[str, Any]):
        """제외 요소를 anomalies로 저장"""
        anomalies_path = self.anomalies_dir / f"{publisher}_{version}_anomalies.json"
        
        anomalies = []
        for fingerprint, data in excluded_elements.items():
            element = data.get('element')
            stats = data.get('stats')
            if element and stats:
                reasons = []
                if stats.support_weighted < 0.70:
                    reasons.append(f"Low support: {stats.support_weighted:.2%}")
                if stats.confidence < 0.80:
                    reasons.append(f"Low confidence: {stats.confidence:.2f}")
                if stats.count < 3:
                    reasons.append(f"Insufficient documents: {stats.count}")
                
                anomalies.append({
                    'fingerprint': fingerprint,
                    'element_id': element.get('id', ''),
                    'element_type': element.get('type', ''),
                    'support': stats.support_weighted,
                    'confidence': stats.confidence,
                    'count': stats.count,
                    'reasons': reasons,
                })
        
        if anomalies:
            with open(anomalies_path, 'w', encoding='utf-8') as f:
                json.dump({
                    'publisher': publisher,
                    'version': version,
                    'created_at': datetime.now().isoformat(),
                    'anomalies': anomalies,
                }, f, ensure_ascii=False, indent=2)
    
    def load_template(self, publisher: str, version: str = None) -> Optional[Dict[str, Any]]:
        """템플릿 로드"""
        if version:
            template_path = self.template_dir / f"{publisher}_{version}.json"
        else:
            # 최신 버전 로드
            versions = self._get_existing_versions(publisher)
            if not versions:
                return None
            version = versions[-1]
            template_path = self.template_dir / f"{publisher}_{version}.json"
        
        if not template_path.exists():
            return None
        
        with open(template_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def approve_element(self, publisher: str, version: str, fingerprint: str) -> bool:
        """선택 요소 승인 (온라인 러닝)"""
        queue_path = self.approval_queue_dir / f"{publisher}_{version}_queue.json"
        if not queue_path.exists():
            return False
        
        with open(queue_path, 'r', encoding='utf-8') as f:
            queue_data = json.load(f)
        
        # 해당 요소 찾기
        items = queue_data.get('items', [])
        approved_item = None
        for item in items:
            if item.get('fingerprint') == fingerprint:
                approved_item = item
                items.remove(item)
                break
        
        if not approved_item:
            return False
        
        # 템플릿에 추가
        template = self.load_template(publisher, version)
        if template:
            template['elements'].append(approved_item['element'])
            template_path = self.template_dir / f"{publisher}_{version}.json"
            with open(template_path, 'w', encoding='utf-8') as f:
                json.dump(template, f, ensure_ascii=False, indent=2)
        
        # 큐 업데이트
        queue_data['items'] = items
        with open(queue_path, 'w', encoding='utf-8') as f:
            json.dump(queue_data, f, ensure_ascii=False, indent=2)
        
        return True
    
    def check_version_compatibility(self, old_version: str, new_version: str, publisher: str) -> Dict[str, Any]:
        """버전 호환성 체크"""
        old_template = self.load_template(publisher, old_version)
        new_template = self.load_template(publisher, new_version)
        
        if not old_template or not new_template:
            return {'compatible': False, 'reason': 'Template not found'}
        
        old_elements = {e.get('fingerprint'): e for e in old_template.get('elements', [])}
        new_elements = {e.get('fingerprint'): e for e in new_template.get('elements', [])}
        
        # 교집합 계산
        common_fingerprints = set(old_elements.keys()) & set(new_elements.keys())
        overlap_ratio = len(common_fingerprints) / len(old_elements) if old_elements else 0
        
        # 새 요소
        new_fingerprints = set(new_elements.keys()) - set(old_elements.keys())
        
        compatible = overlap_ratio >= 0.80 and len(new_fingerprints) >= 2
        
        return {
            'compatible': compatible,
            'overlap_ratio': overlap_ratio,
            'common_elements': len(common_fingerprints),
            'new_elements': len(new_fingerprints),
            'old_total': len(old_elements),
            'new_total': len(new_elements),
        }
    
    def validate_template(self, template_path: str, document_json: Dict[str, Any]) -> Dict[str, Any]:
        """
        템플릿 검증: 문서에 템플릿을 적용한 후 스타일이 변경되지 않았는지 확인
        
        Args:
            template_path: 템플릿 파일 경로
            document_json: 문서 JSON 데이터
            
        Returns:
            검증 결과 {element_id: {valid: bool, message: str, ...}}
        """
        import hashlib
        
        # 템플릿 로드
        with open(template_path, 'r', encoding='utf-8') as f:
            template = json.load(f)
        
        elements = template.get('elements', [])
        validation_results = {}
        
        for elem in elements:
            elem_id = elem.get('id', '')
            locator = elem.get('locator', {})
            expected_style_fp = elem.get('style_fingerprint')
            
            if not expected_style_fp:
                validation_results[elem_id] = {
                    'valid': False,
                    'message': '템플릿에 style_fingerprint가 없습니다.'
                }
                continue
            
            # locator로 대상 찾기
            targets = self._locate_targets(document_json, locator, elem.get('page', 1))
            
            if not targets:
                validation_results[elem_id] = {
                    'valid': False,
                    'message': f'locator로 대상을 찾을 수 없습니다: {locator}'
                }
                continue
            
            # 각 대상의 스타일 해시 계산
            all_valid = True
            messages = []
            
            for target in targets:
                current_style = self._extract_style_from_target(target)
                current_fp = self._generate_style_fingerprint(current_style)
                
                if current_fp != expected_style_fp:
                    all_valid = False
                    messages.append(f'스타일 불일치: 예상={expected_style_fp[:8]}, 실제={current_fp[:8]}')
            
            validation_results[elem_id] = {
                'valid': all_valid,
                'message': '; '.join(messages) if messages else '검증 통과',
                'targets_found': len(targets)
            }
        
        return validation_results
    
    def _locate_targets(self, document_json: Dict[str, Any], locator: Dict[str, Any], page: int) -> List[Dict[str, Any]]:
        """locator로 문서에서 대상 찾기"""
        locator_type = locator.get('type', 'unknown')
        targets = []
        
        if locator_type == 'bookmark':
            # bookmark로 찾기
            name = locator.get('name')
            targets = self._find_by_bookmark(document_json, name, page)
        elif locator_type == 'text_exact':
            # 정확한 텍스트로 찾기
            text = locator.get('text')
            targets = self._find_by_text_exact(document_json, text, page)
        elif locator_type == 'text_regex':
            # 정규식으로 찾기
            pattern = locator.get('pattern')
            targets = self._find_by_text_regex(document_json, pattern, page)
        elif locator_type == 'region':
            # 영역 좌표로 찾기
            x_pct = locator.get('x_pct', 0)
            y_pct = locator.get('y_pct', 0)
            w_pct = locator.get('w_pct', 100)
            h_pct = locator.get('h_pct', 100)
            targets = self._find_by_region(document_json, x_pct, y_pct, w_pct, h_pct, page)
        elif locator_type == 'style_name':
            # 스타일명으로 찾기
            name = locator.get('name')
            targets = self._find_by_style_name(document_json, name, page)
        
        return targets
    
    def _find_by_bookmark(self, document_json: Dict[str, Any], bookmark_name: str, page: int) -> List[Dict[str, Any]]:
        """bookmark로 찾기"""
        # TODO: HWPX JSON에서 bookmark 찾기 구현
        return []
    
    def _find_by_text_exact(self, document_json: Dict[str, Any], text: str, page: int) -> List[Dict[str, Any]]:
        """정확한 텍스트로 찾기"""
        # TODO: HWPX JSON에서 텍스트 찾기 구현
        return []
    
    def _find_by_text_regex(self, document_json: Dict[str, Any], pattern: str, page: int) -> List[Dict[str, Any]]:
        """정규식으로 찾기"""
        import re
        # TODO: HWPX JSON에서 정규식으로 찾기 구현
        return []
    
    def _find_by_region(self, document_json: Dict[str, Any], x_pct: float, y_pct: float, 
                       w_pct: float, h_pct: float, page: int) -> List[Dict[str, Any]]:
        """영역 좌표로 찾기"""
        # TODO: HWPX JSON에서 영역으로 찾기 구현
        return []
    
    def _find_by_style_name(self, document_json: Dict[str, Any], style_name: str, page: int) -> List[Dict[str, Any]]:
        """스타일명으로 찾기"""
        # TODO: HWPX JSON에서 스타일명으로 찾기 구현
        return []
    
    def _extract_style_from_target(self, target: Dict[str, Any]) -> Dict[str, Any]:
        """대상에서 스타일 추출"""
        style = {}
        
        # 폰트 정보
        if 'font' in target:
            font = target['font']
            if font.get('name'):
                style['font'] = font.get('name')
            if font.get('size_pt'):
                style['size_pt'] = font.get('size_pt')
            if font.get('bold') is not None:
                style['bold'] = font.get('bold')
            if font.get('color_hex'):
                style['color'] = font.get('color_hex')
        
        # 문단 스타일
        if 'style' in target:
            para_style = target['style']
            if para_style.get('align'):
                style['align'] = para_style.get('align')
        
        return style

