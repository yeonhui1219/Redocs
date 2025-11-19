"""파일 입출력 유틸리티"""
import os
import json
from pathlib import Path
from typing import Dict, Any


def ensure_dir(path: str):
    """디렉토리가 없으면 생성"""
    os.makedirs(path, exist_ok=True)


def read_json(file_path: str) -> Dict[str, Any]:
    """JSON 파일 읽기"""
    with open(file_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def write_json(data: Dict[str, Any], file_path: str, indent: int = 2):
    """JSON 파일 쓰기"""
    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=indent)


def get_file_name(file_path: str, with_ext: bool = False) -> str:
    """파일명 추출"""
    name = Path(file_path).name
    if not with_ext:
        name = Path(name).stem
    return name

