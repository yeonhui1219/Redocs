# /workspace/ai-doc-checker/checker/date_updater.py
# 작성일자 자동 교체 모듈

import re
from datetime import datetime, timedelta, timezone
from typing import Optional

def get_today_string(date_format: Optional[str] = None) -> str:
    """
    오늘 날짜를 지정된 형식으로 반환
    
    Args:
        date_format: 날짜 형식 문자열
            - "YYYY.MM.DD" 또는 None: "2025.11.20"
            - "YYYY. M. D.": "2025. 11. 20."
            - "YYYY년 M월 D일": "2025년 11월 20일"
            - 기타 형식도 확장 가능
    
    Returns:
        포맷된 오늘 날짜 문자열
    """
    kst = timezone(timedelta(hours=9))
    today = datetime.now(kst)
    
    if date_format == "YYYY. M. D.":
        return f"{today.year}. {today.month}. {today.day}."
    elif date_format == "YYYY년 M월 D일":
        return f"{today.year}년 {today.month}월 {today.day}일"
    elif date_format == "YYYY.MM.DD" or date_format is None:
        # 기본값: "2025.11.20"
        return today.strftime("%Y.%m.%d")
    else:
        # 알 수 없는 형식이면 기본값 사용
        return today.strftime("%Y.%m.%d")

def update_created_date(text: str, date_format: Optional[str] = None) -> str:
    """
    텍스트에서 '작성일자: YYYY.MM.DD' 형식을 찾아서 오늘 날짜로 교체
    
    - 줄 맨 앞에 있는 "작성일자:"만 처리 (본문 중간의 예시는 건드리지 않음)
    - 첫 번째 매칭만 교체 (count=1)
    - 작성일자가 없으면 원본 그대로 반환
    
    Args:
        text: 원본 텍스트
        date_format: 날짜 형식 (None이면 "YYYY.MM.DD" 사용)
    
    Returns:
        작성일자가 교체된 텍스트 (없으면 원본 그대로)
    """
    if not text:
        return text
    
    today_str = get_today_string(date_format)
    
    # 패턴: 줄 맨 앞에 있는 "작성일자:" 또는 "작성 일자:" 뒤의 날짜
    # (?m) → 멀티라인 모드 (^가 각 줄의 시작을 의미)
    # ^ → 줄 맨 앞
    # 작성\s*일자 → "작성일자" 또는 "작성 일자" (공백 허용)
    # \s*:\s* → 콜론 앞뒤 공백 허용
    # (\d{4}\.\s*\d{1,2}\.\s*\d{1,2}) → 날짜 패턴 (YYYY.M.D 또는 YYYY.MM.DD)
    pattern = r"(?m)^(작성\s*일자\s*:\s*)(\d{4}\.\s*\d{1,2}\.\s*\d{1,2})"
    
    # 첫 번째 매칭만 교체 (count=1)
    replaced = re.sub(pattern, rf"\1{today_str}", text, count=1)
    
    return replaced

