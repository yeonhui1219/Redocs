"""
텍스트를 구조화된 JSON으로 변환
- 수신/참조/제목/본문/붙임/끝/날짜/발신/담당자 패턴 인식
- 항목 트리화
"""
import re
from typing import Dict, Any, List
from datetime import datetime


def structure_to_json(text: str, annotations: List[Dict[str, Any]] = None) -> Dict[str, Any]:
    """텍스트를 구조화된 JSON으로 변환"""
    if annotations is None:
        annotations = []
    
    lines = text.split('\n')
    
    # 메타 정보 추출
    meta = extract_meta(lines)
    
    # 본문 구조화
    body = structure_body(lines, annotations)
    
    # 붙임 추출
    attachments = extract_attachments(lines, annotations)
    
    # 끝 마커 추출
    ending = extract_ending(text, annotations)
    
    # 결과 구성
    result = {
        "meta": meta,
        "body": body,
        "attachments": attachments,
        "ending": ending,
        "metadata": {
            "rules_version": "v5",
            "generated_at": datetime.now().isoformat()
        }
    }
    
    return result


def extract_meta(lines: List[str]) -> Dict[str, Any]:
    """메타 정보 추출 (수신, 참조, 제목, 날짜, 발신, 담당자)"""
    meta = {}
    
    for line in lines:
        line_stripped = line.strip()
        
        # 수신
        if '수신' in line_stripped:
            meta['recipient'] = extract_after_colon(line_stripped, '수신')
        
        # 참조
        if '참조' in line_stripped:
            meta['cc'] = extract_after_colon(line_stripped, '참조')
        
        # 제목
        if '제목' in line_stripped or '제 명' in line_stripped:
            meta['title'] = extract_after_colon(line_stripped, ['제목', '제 명'])
        
        # 날짜 패턴 찾기
        date_match = re.search(r'(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})\.', line_stripped)
        if date_match:
            meta['date'] = date_match.group(0)
        
        # 발신
        if '발신' in line_stripped:
            meta['sender'] = extract_after_colon(line_stripped, '발신')
        
        # 담당자 정보
        if '담당' in line_stripped or '연락처' in line_stripped:
            if 'contact' not in meta:
                meta['contact'] = {}
            if '담당' in line_stripped:
                meta['contact']['name'] = extract_after_colon(line_stripped, '담당')
            if '연락처' in line_stripped:
                meta['contact']['tel'] = extract_after_colon(line_stripped, '연락처')
    
    return meta


def extract_after_colon(line: str, keywords) -> str:
    """콜론(:) 뒤의 값 추출"""
    if isinstance(keywords, str):
        keywords = [keywords]
    
    for keyword in keywords:
        if keyword in line:
            parts = line.split(':', 1)
            if len(parts) == 2:
                return parts[1].strip()
            # 콜론 없이 키워드만 있는 경우
            idx = line.find(keyword)
            if idx != -1:
                return line[idx + len(keyword):].strip()
    
    return ""


def structure_body(lines: List[str], annotations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """본문 구조화 (문단, 항목, 하위 항목)"""
    body = []
    current_item = None
    current_level = 0
    
    # 주석으로 제목/항목 위치 마킹
    title_lines = {ann.get('line', -1) for ann in annotations if ann.get('type') == 'title'}
    
    for i, line in enumerate(lines):
        line_stripped = line.strip()
        if not line_stripped:
            # 빈 줄은 문단 구분자로 처리하거나 생략
            continue
        
        # 메타 정보 라인은 건너뛰기
        if any(keyword in line_stripped for keyword in ['수신', '참조', '제목', '발신', '담당', '연락처']):
            continue
        
        # 제목 (1. 제목, 가. 제목 등)
        if re.match(r'^\s*[\d가-힣]+\.\s+', line_stripped):
            match = re.match(r'^\s*([\d가-힣]+)\.\s+(.+)', line_stripped)
            if match:
                label = match.group(1) + '.'
                text = match.group(2)
                
                # 레벨 판단 (숫자면 level 1, 가나다면 level 2)
                if re.match(r'^\d+$', match.group(1)):
                    level = 1
                elif re.match(r'^[가-힣]$', match.group(1)):
                    level = 2
                else:
                    level = 1
                
                body.append({
                    "type": "item",
                    "label": label,
                    "text": text,
                    "level": level
                })
                continue
        
        # 하위 항목 (1), 2), 가), 나) 등)
        if re.match(r'^\s*[\d가-힣]+\)\s+', line_stripped):
            match = re.match(r'^\s*([\d가-힣]+)\)\s+(.+)', line_stripped)
            if match:
                label = match.group(1) + ')'
                text = match.group(2)
                
                body.append({
                    "type": "subitem",
                    "label": label,
                    "text": text,
                    "level": 3
                })
                continue
        
        # 목록 항목 (-, •)
        if line_stripped.startswith('-') or line_stripped.startswith('•'):
            text = line_stripped[1:].strip()
            body.append({
                "type": "list_item",
                "text": text,
                "bullet": line_stripped[0]
            })
            continue
        
        # 일반 문단
        body.append({
            "type": "paragraph",
            "text": line_stripped
        })
    
    return body


def extract_attachments(lines: List[str], annotations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """붙임 정보 추출"""
    attachments = []
    attachment_lines = [ann.get('line', -1) for ann in annotations if ann.get('type') == 'attachment']
    
    for line_num in attachment_lines:
        if 0 <= line_num < len(lines):
            line = lines[line_num].strip()
            # "붙임 1, 2, 3" 또는 "붙임 파일명" 형식 파싱
            match = re.search(r'붙임\s*(.+)', line)
            if match:
                content = match.group(1).strip()
                # 번호 추출 (1, 2, 3)
                numbers = re.findall(r'\d+', content)
                if numbers:
                    for num in numbers:
                        attachments.append({
                            "title": f"붙임 {num}",
                            "count": int(num)
                        })
                else:
                    # 번호가 없으면 파일명으로 처리
                    attachments.append({
                        "title": content,
                        "count": 1
                    })
    
    return attachments


def extract_ending(text: str, annotations: List[Dict[str, Any]]) -> str:
    """끝 마커 추출"""
    ending_anns = [ann for ann in annotations if ann.get('type') == 'ending']
    if ending_anns:
        return ending_anns[0].get('value', '')
    
    # 주석으로 찾기
    if '끝.' in text:
        return '끝.'
    
    return ""

