# app/core/__init__.py
"""
Core 모듈: 설정, 유틸리티, 서비스 등 핵심 기능
"""

from .config import (
    API_PREFIX, AIDC_HOME, RULE_DIR, OUTPUT_DIR, WS_RULE_DIR, WS_INDEX,
    S3_BUCKET, RENDERED_PREFIX, FINAL_BASE_KEY_DEFAULT, LOCAL_MODE, s3, AWS_REGION
)
from .text_utils import (
    coerce_utf8_from_latin1, _read_as_text_from_upload,
    normalize_input_text, txt_to_docx_bytes
)
from .worker import run_auto_fix
from .rules_service import (
    deep_merge, sections_to_tree, coerce_to_indexable_rules,
    dump_compiled_markdown, write_rules_for_org, compile_sections_markdown,
    build_index
)
from .s3_service import (
    s3_read_text_optional, s3_put_bytes,
    list_company_json_items
)

__all__ = [
    # config
    "API_PREFIX", "AIDC_HOME", "RULE_DIR", "OUTPUT_DIR", "WS_RULE_DIR", "WS_INDEX",
    "S3_BUCKET", "RENDERED_PREFIX", "FINAL_BASE_KEY_DEFAULT", "LOCAL_MODE", "s3", "AWS_REGION",
    # text_utils
    "coerce_utf8_from_latin1", "_read_as_text_from_upload",
    "normalize_input_text", "txt_to_docx_bytes",
    # worker
    "run_auto_fix",
    # rules_service
    "deep_merge", "sections_to_tree", "coerce_to_indexable_rules",
    "dump_compiled_markdown", "write_rules_for_org", "compile_sections_markdown",
    "build_index",
    # s3_service
    "s3_read_text_optional", "s3_put_bytes",
    "list_company_json_items",
]

