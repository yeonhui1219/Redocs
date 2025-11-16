# -*- coding: utf-8 -*-
# checker/structured_parser.py
"""
구조화된 보고서 파서 모듈

템플릿 기반 보고서(Insight Plus 등)를 구조화된 dict로 변환합니다.
- 제목/요약 추출
- 섹션 나누기 (1., 2., 3.1 등)
- 메타데이터 파싱 (overview 섹션)
- 테이블/불릿/문단 블록 인식
"""
import re
from typing import List, Dict, Any, Optional, Tuple


def extract_title_and_summary(lines: List[str], data: Dict[str, Any]) -> List[str]:
    """
    제목/요약 라인을 추출하고 나머지 라인 반환
    
    Args:
        lines: 입력 라인 리스트
        data: 결과를 저장할 dict (title, summary 필드에 저장)
    
    Returns:
        제목/요약 라인을 제거한 나머지 라인 리스트
    """
    new_lines = []
    
    for line in lines:
        stripped = line.strip()
        
        if stripped.startswith("제목:"):
            data["title"] = stripped.replace("제목:", "").strip()
        elif stripped.startswith("요약:"):
            data["summary"] = stripped.replace("요약:", "").strip()
        else:
            new_lines.append(line)
    
    return new_lines


def split_sections(lines: List[str]) -> List[Dict[str, Any]]:
    """
    섹션 번호(1., 2., 3.1 등) 기준으로 섹션 나누기
    
    Returns:
        [{"id": "1", "title": "...", "lines": [...]}, ...]
    """
    sections = []
    current_section = None
    
    # 섹션 헤더 패턴: "1. 제목", "1) 제목", "1 제목" 등 모두 매칭
    # 그룹1: "1", "2", "3.1", "3.2"
    # 그룹2: ".", ")" (있을 수도, 없을 수도)
    # 그룹3: 제목 텍스트
    section_header_re = re.compile(r"^\s*(\d+(?:\.\d+)*)([.)])?\s*(.+)$")
    
    for line in lines:
        stripped = line.strip()
        m = section_header_re.match(stripped)
        
        if m:
            # 새 섹션 시작
            if current_section:
                sections.append(current_section)
            
            sec_id = m.group(1)  # "1", "2", "3.1"
            title = m.group(3).strip()  # "보고 개요"
            
            print(f"[DEBUG] 섹션 감지: id={sec_id}, title={title}")
            
            current_section = {
                "id": sec_id,
                "title": title,
                "lines": []
            }
        else:
            if current_section is None:
                # 섹션 앞에 있는 잡 텍스트는 무시
                continue
            
            current_section["lines"].append(line)
    
    if current_section:
        sections.append(current_section)
    
    print(f"[DEBUG] 총 {len(sections)}개 섹션 감지됨")
    return sections


def guess_section_type(sec_id: str, title: str) -> str:
    """
    섹션 ID와 제목으로부터 섹션 타입 추정
    
    Returns:
        "overview", "background", "analysis_status", "analysis_issues",
        "findings", "action_plan", "conclusion", "generic"
    """
    title = title.strip()
    
    if sec_id == "1" or title.startswith("보고 개요"):
        return "overview"
    if sec_id.startswith("2"):
        return "background"
    if sec_id.startswith("3.1"):
        return "analysis_status"
    if sec_id.startswith("3.2"):
        return "analysis_issues"
    if sec_id.startswith("4"):
        return "findings"
    if sec_id.startswith("5"):
        return "action_plan"
    # ★ 6번 섹션이거나 제목에 "결론"이 포함되면 conclusion
    if sec_id.startswith("6") or "결론" in title:
        return "conclusion"
    
    return "generic"


def parse_overview_section(lines: List[str], parsed: Dict[str, Any]):
    """
    overview 섹션(1번) 파싱: 메타데이터(- 키: 값) 추출
    
    Args:
        lines: 섹션 내부 라인들
        parsed: 결과를 저장할 dict (meta, blocks 필드에 저장)
    """
    parsed["meta"] = {}
    parsed["blocks"] = []
    
    for line in lines:
        s = line.strip()
        if not s:
            continue
        
        # "- 작성일자: 2025.11.30" 형식 → meta
        if s.startswith("- ") and ":" in s:
            key_value = s[2:].strip()  # "- " 제거
            parts = key_value.split(":", 1)
            if len(parts) == 2:
                key = parts[0].strip()
                value = parts[1].strip()
                parsed["meta"][key] = value
        # "- 항목" (콜론 없음) → bullet block
        elif s.startswith("- "):
            parsed["blocks"].append({"type": "bullet", "text": s[2:].strip()})
        # 대시 없이 "작성일자: 2025.11.30" 같은 것도 meta로 처리
        elif ":" in s and not s.startswith("- "):
            parts = s.split(":", 1)
            if len(parts) == 2:
                key = parts[0].strip()
                value = parts[1].strip()
                parsed["meta"][key] = value
        else:
            # 나머지는 일반 문단으로 blocks에 추가
            parsed["blocks"].append({"type": "paragraph", "text": s})


def detect_table_blocks(lines: List[str]) -> List[Tuple[int, int]]:
    """
    테이블 블록 감지 (| 3개 이상인 연속 라인)
    
    Returns:
        [(start_line, end_line), ...] 리스트
    """
    spans = []
    in_table = False
    start = None
    
    for i, line in enumerate(lines):
        s = line.strip()
        pipes = s.count("|")
        
        if pipes >= 3:
            if not in_table:
                in_table = True
                start = i
            # 정렬 라인 체크: "|---|---|" 같은 패턴도 테이블 내부
            elif re.match(r"^\s*\|[\s\-:]+\|", s):
                continue  # 테이블 내부로 간주
        else:
            if in_table:
                spans.append((start, i - 1))
                in_table = False
    
    if in_table:
        spans.append((start, len(lines) - 1))
    
    return spans


def is_alignment_row(cells: List[str]) -> bool:
    """
    정렬 행인지 확인 (마크다운 테이블의 구분선 행)
    
    Args:
        cells: 셀 내용 리스트
    
    Returns:
        정렬 행이면 True
    """
    for c in cells:
        s = c.strip()
        if not s:
            continue
        # 각 셀 내용이 -, :, 공백만으로 구성되어 있으면 정렬 행
        if not all(ch in "-: " for ch in s):
            return False
    return True


def parse_markdown_table(table_lines: List[str]) -> Dict[str, Any]:
    """
    마크다운 테이블 파싱
    
    Args:
        table_lines: 테이블 라인 리스트 (헤더 + 정렬선 + 데이터)
    
    Returns:
        {"header": [...], "rows": [{...}, ...]}
    """
    if len(table_lines) < 1:
        return {"header": [], "rows": []}
    
    # 1) 라인별로 split
    parsed_rows = []
    for line in table_lines:
        line = line.strip()
        # 앞뒤 | 제거
        if line.startswith("|"):
            line = line[1:]
        if line.endswith("|"):
            line = line[:-1]
        cells = [c.strip() for c in line.split("|")]
        parsed_rows.append(cells)
    
    if not parsed_rows:
        return {"header": [], "rows": []}
    
    # 2) 첫 줄 = 헤더
    header = parsed_rows[0]
    if not header:
        return {"header": [], "rows": []}
    
    # 3) 두 번째 줄이 정렬 행이면 버리기
    body_rows = parsed_rows[1:]
    if body_rows and is_alignment_row(body_rows[0]):
        body_rows = body_rows[1:]
    
    # 4) 딕셔너리 리스트로 변환
    data_rows = []
    for r in body_rows:
        if not r:  # 빈 행은 건너뛰기
            continue
        row_dict = {}
        for i, col in enumerate(header):
            if i < len(r):
                row_dict[col] = r[i]
            else:
                row_dict[col] = ""
        data_rows.append(row_dict)
    
    return {"header": header, "rows": data_rows}


def looks_like_vertical_table_block(lines: List[str]) -> bool:
    """
    수직 테이블 블록 패턴인지 확인
    
    패턴:
    - 첫 줄에 | 구분 | 개선 과제 | ... 같은 마크다운 헤더가 있음
    - 그 다음 줄에 :-:, :---- 같은 정렬 표시가 있음
    
    Args:
        lines: 확인할 줄 리스트
        
    Returns:
        수직 테이블 패턴이면 True
    """
    if len(lines) < 2:
        return False
    
    first = lines[0].strip()
    second = lines[1].strip()
    
    # 첫 줄에 |가 3개 이상 있어야 함
    if first.count("|") < 3:
        return False
    
    # 두 번째 줄이 정렬 표시 패턴인지 확인 (:-:, :---- 등)
    if not all(ch in "-:" for ch in second):
        return False
    
    return True


def parse_vertical_table_block(lines: List[str]) -> Dict[str, Any]:
    """
    수직으로 떨어진 셀들을 행으로 재구성하는 파서
    
    lines 예시:
    [
      "5. 개선 방안 및 실행 계획 | 구분 | 개선 과제  | 담당 부서 | 일정  | 비고  |",
      ":-:",
      ":---------------------",
      ":----",
      ":-:",
      ":-",
      "2025.11.30",
      "AI 추천 알고리즘 개선",
      "개발팀",
      "2025.11.30",
      "알고리즘 성능 향상",
      ...
    ]
    
    Args:
        lines: 테이블 라인 리스트
        
    Returns:
        {"header": [...], "rows": [{...}, ...]}
    """
    # 1) 첫 줄에서 헤더만 뽑기
    first = lines[0].strip()
    parts = [p.strip() for p in first.split("|")]
    # "5. 개선 방안 및 실행 계획", "구분", "개선 과제", ..., "비고", "" 이런 식
    header = [p for p in parts[1:] if p]  # 첫 토큰(섹션 제목)은 버리고, 빈 문자열도 제거
    
    if not header:
        return {"header": [], "rows": []}
    
    # 2) 정렬 행 스킵 (:-:, :----, ...)
    body_lines = [s.strip() for s in lines[1:] if s.strip()]
    
    # 앞에서 alignment 후보 줄 제거 (전부 -와 :로만 이루어진 것)
    i = 0
    while i < len(body_lines) and all(ch in "-:" for ch in body_lines[i]):
        i += 1
    
    # align_lines는 버리고, 나머지부터가 실제 데이터
    data_cells = body_lines[i:]
    
    # 3) 남은 줄들을 헤더 길이만큼씩 묶어서 행 만들기
    rows = []
    n = len(header)
    
    for j in range(0, len(data_cells), n):
        chunk = data_cells[j:j+n]
        if len(chunk) < n:
            break  # 마지막에 애매하게 남으면 버림
        
        row = {col: chunk[k] for k, col in enumerate(header)}
        rows.append(row)
    
    print(f"[DEBUG] 수직 테이블 파싱: {len(header)}개 컬럼, {len(rows)}개 행")
    return {"header": header, "rows": rows}


def parse_conclusion_section(lines: List[str], parsed: Dict[str, Any]):
    """
    6. 결론 전용 파서
    - "핵심 요약:", "향후 추진 방향:", "요청 사항:" → labeled block
    - 그 외 줄은 일반 paragraph
    """
    parsed["blocks"] = []
    
    for line in lines:
        s = line.strip()
        if not s:
            continue
        
        # 핵심 요약
        if s.startswith("핵심 요약:"):
            label, body = s.split(":", 1)
            parsed["blocks"].append({
                "type": "labeled",
                "label": label.strip(),   # "핵심 요약"
                "text": body.strip(),     # 뒤 문장
                "role": "summary",
            })
        # 향후 추진 방향
        elif s.startswith("향후 추진 방향:"):
            label, body = s.split(":", 1)
            parsed["blocks"].append({
                "type": "labeled",
                "label": label.strip(),
                "text": body.strip(),
                "role": "direction",
            })
        # 요청 사항
        elif s.startswith("요청 사항:"):
            label, body = s.split(":", 1)
            parsed["blocks"].append({
                "type": "labeled",
                "label": label.strip(),
                "text": body.strip(),
                "role": "request",
            })
        else:
            # 혹시 결론에 다른 줄이 추가될 수도 있으니 일반 문단으로 받기
            parsed["blocks"].append({
                "type": "paragraph",
                "text": s,
            })


def parse_generic_section(lines: List[str], parsed: Dict[str, Any]):
    """
    일반 섹션 파싱: bullet / paragraph / table 블록 인식
    
    Args:
        lines: 섹션 내부 라인들
        parsed: 결과를 저장할 dict (blocks 필드에 저장)
    """
    parsed["blocks"] = []
    
    # 0) 수직 테이블 블록 먼저 감지 (일반 마크다운 테이블보다 우선)
    if looks_like_vertical_table_block(lines):
        table_data = parse_vertical_table_block(lines)
        if table_data.get("header") and len(table_data.get("header", [])) > 0:
            parsed["blocks"].append({
                "type": "table",
                "data": table_data,
            })
            print(f"[DEBUG] 수직 테이블 감지: {len(table_data.get('header', []))}개 컬럼, {len(table_data.get('rows', []))}개 행")
            return  # 제목은 이미 섹션 제목으로 처리했으니, 이 블록 안에서는 문단 따로 안 만듦
    
    # 1) 일반 마크다운 테이블 block 감지
    table_spans = detect_table_blocks(lines)  # [(start_idx, end_idx), ...]
    used = set()
    
    for s, e in table_spans:
        used.update(range(s, e + 1))
        table_lines = [lines[j].strip() for j in range(s, e + 1)]
        table_data = parse_markdown_table(table_lines)
        
        # 테이블 데이터가 유효한지 확인
        if table_data.get("header") and len(table_data.get("header", [])) > 0:
            parsed["blocks"].append({
                "type": "table",
                "data": table_data,
            })
            print(f"[DEBUG] 테이블 감지: {len(table_data.get('header', []))}개 컬럼, {len(table_data.get('rows', []))}개 행")
        else:
            # 테이블 파싱 실패 시 일반 텍스트로 처리
            print(f"[WARN] 테이블 파싱 실패 (라인 {s}-{e}), 일반 텍스트로 처리")
            used.discard(s)  # 첫 번째 라인은 다시 처리하도록
    
    # 2) 테이블이 아닌 나머지는 paragraph/bullet/labeled로
    for i, line in enumerate(lines):
        if i in used:
            continue
        
        s = line.strip()
        if not s:
            continue
        
        # 라벨+본문 형식 감지 (예: "핵심 요약: ...")
        if ":" in s and not s.startswith("- "):
            # "핵심 요약:", "주요 내용:" 같은 패턴
            parts = s.split(":", 1)
            if len(parts) == 2:
                label = parts[0].strip()
                body = parts[1].strip()
                # 라벨이 짧고(20자 이하) 본문이 있는 경우
                if len(label) <= 20 and body:
                    # 특정 라벨 패턴 확인 (핵심 요약, 주요 내용, 결론 등)
                    common_labels = ["핵심 요약", "주요 내용", "결론", "요약", "개요", "배경"]
                    if any(label.startswith(common) for common in common_labels):
                        parsed["blocks"].append({
                            "type": "labeled",
                            "label": label,
                            "text": body,
                            "role": "summary" if "요약" in label or "결론" in label else "body"
                        })
                        continue
        
        if s.startswith("- "):
            parsed["blocks"].append({"type": "bullet", "text": s[2:].strip()})
        else:
            parsed["blocks"].append({"type": "paragraph", "text": s})


def parse_section(sec: Dict[str, Any]) -> Dict[str, Any]:
    """
    섹션 파싱 (타입별로 분기)
    
    Args:
        sec: {"id": "1", "title": "...", "lines": [...]}
    
    Returns:
        {"id": "...", "title": "...", "type": "...", "meta": {...}, "blocks": [...]}
    """
    sec_id = sec["id"]
    title = sec["title"]
    lines = sec["lines"]
    
    parsed = {
        "id": sec_id,
        "title": title,
        "type": guess_section_type(sec_id, title),
        "meta": {},
        "blocks": []
    }
    
    if parsed["type"] == "overview":
        parse_overview_section(lines, parsed)
    elif parsed["type"] == "conclusion":
        parse_conclusion_section(lines, parsed)
    else:
        parse_generic_section(lines, parsed)
    
    return parsed


def parse_report(text: str) -> Optional[Dict[str, Any]]:
    """
    텍스트를 구조화된 dict로 변환
    
    Args:
        text: 입력 텍스트
    
    Returns:
        {
            "title": "...",
            "summary": "...",
            "sections": [
                {
                    "id": "1",
                    "title": "보고 개요",
                    "type": "overview",
                    "meta": {...},
                    "blocks": [...]
                },
                ...
            ]
        } 또는 None (파싱 실패 시)
    """
    lines = [l.rstrip() for l in text.splitlines()]
    
    data = {
        "title": None,
        "summary": None,
        "sections": []
    }
    
    # 1) 제목/요약 추출
    lines = extract_title_and_summary(lines, data)
    
    # 2) 섹션 나누기
    sections = split_sections(lines)
    
    # 3) 각 섹션 파싱
    for sec in sections:
        parsed = parse_section(sec)
        data["sections"].append(parsed)
    
    # 최소 요건 체크
    if not data["sections"]:
        return None
    
    return data

