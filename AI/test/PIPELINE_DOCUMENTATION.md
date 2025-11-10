# 문서 규칙 추출 파이프라인

전체 파이프라인 흐름과 사용 방법을 설명합니다.

## 파이프라인 구조

```
[문서들] → (B) 문서별 규칙 추출 (candidates_*.json)
        → (C) 정규화 (normalize)
        → (D) 집계/통계 (corpus_stats)
        → (E) 합의 규칙 산출 (company_rules)
        → (F) base 대비 차이만 추출 (diff_rules.json) + AI 검증
        → (G) LLM용 형식으로 변환 (review.json)
        → (H) 템플릿 추출 및 고정 (frozen_template.json)
```

## 단계별 설명

### (B) 문서별 규칙 추출

- **`pipeline/batch_processor.py`**: `mode_batch()` - 여러 문서 일괄 처리
- **`converter/docx_to_json.py`**: DOCX → JSON 변환
- **`converter/hwpx_to_json.py`**: HWPX → JSON 변환
- **`analyzer/rule_extractor.py`**: `extract_rules()` - 단일 문서에서 규칙 추출
- **출력**: `output/{company}/candidates/candidates_*.json`

### (C~E) 정규화·집계·합의 규칙 산출

- **`utils/rules_normalizer.py`**: `RulesNormalizer.normalize_rule()` - 정규화 모듈
- **`utils/rules_aggregator.py`**: 
  - `RulesAggregator.load_candidates()` - candidates 파일 로드
  - `RulesAggregator.generate_corpus_stats()` - 집계/통계 계산
  - `RulesAggregator.generate_company_rules()` - 합의 규칙 산출
- **출력**: 메모리 내 `company_rules` (파일로 저장하지 않음)

### (F) base 대비 차이 추출 + AI 검증

- **`utils/rule_merger.py`**: 
  - `extract_differences()` - base 규칙과 비교하여 차이점만 추출
  - `should_validate_with_ai()` - AI 검증 필요 여부 확인
  - `ai_validate_differences()` - AI 검증 실행
- **`analyzer/ai_rule_extractor.py`**: `AIRuleExtractor` - GPT API 호출
- **출력**: `output/{company}/diff_rules.json`

### (G) LLM용 형식으로 변환

- **`utils/rule_formatter.py`**: `convert_rules_to_llm_format()` - 규칙을 LLM/RAG용 형식으로 변환
- **출력**: `output/rules/{company}/review.json` 또는 `output/{type}/{company}/{jobId}/review.json`

### (H) 템플릿 추출 및 고정

- **`utils/template_aggregator.py`**: 
  - `TemplateAggregator.add_document()` - 템플릿 요소 수집
  - `TemplateAggregator.aggregate()` - 템플릿 요소 집계
  - `TemplateAggregator.get_promotion_candidates()` - 승격 후보 추출
- **`utils/template_freezer.py`**: `TemplateFreezer.freeze_template()` - 템플릿 고정
- **`utils/rule_formatter.py`**: `add_template_to_review_json()` - review.json에 템플릿 정보 추가
- **출력**: 
  - `output/{company}/templates/{company}_v1.json`
  - `review.json`에 템플릿 정보 추가됨

## 사용 방법

### 전체 파이프라인 실행 (B~H 단계 통합)

```bash
# 기본 사용법
python main.py pipeline input/ output/ --company 삼성전자

# 엄격형 모드 (공문, 지원도 ≥ 0.7)
python main.py pipeline input/ output/ --company 삼성전자 --strict

# base 규칙 파일 지정
python main.py pipeline input/ output/ base_public_v5.json --company 삼성전자

# 단일 파일도 처리 가능 (파일이 있는 디렉토리 지정)
mkdir single_file_dir
cp input.docx single_file_dir/
python main.py pipeline single_file_dir/ output/ --company 삼성전자
```

**출력 파일:**
- `output/{company}/candidates/candidates_*.json` - 각 문서의 규칙 추출 결과
- `output/{company}/doc_*/flattened_document.json` - 변환된 JSON
- `output/{company}/diff_rules.json` - base 규칙과의 차이점
- `output/rules/{company}/review.json` - LLM용 규칙 (또는 `output/{type}/{company}/{jobId}/review.json`)
- `output/{company}/templates/{company}_v1.json` - 고정된 템플릿

## 파일 구조

```
프로젝트 루트/
├── main.py                      # 메인 스크립트 (pipeline 모드)
├── pipeline/
│   ├── __init__.py
│   ├── batch_processor.py       # B 단계: 문서별 규칙 추출
│   └── pipeline_runner.py       # 전체 파이프라인 실행 (B~H 단계)
├── analyzer/
│   ├── rule_extractor.py        # 문서별 규칙 추출기 (B 단계)
│   └── ai_rule_extractor.py     # AI 검증 (F 단계)
├── utils/
│   ├── rule_merger.py           # base 대비 차이 추출 + AI 검증 (F 단계)
│   ├── rules_normalizer.py      # 정규화 모듈 (C 단계)
│   ├── rules_aggregator.py     # 집계/통계 모듈 (D~E 단계)
│   ├── template_aggregator.py   # 템플릿 집계 (H 단계)
│   ├── template_freezer.py      # 템플릿 고정 (H 단계)
│   └── rule_formatter.py        # LLM용 형식 변환 (G 단계) + 템플릿 추가 (H 단계)
├── converter/
│   ├── docx_to_json.py          # DOCX 변환 (B 단계 내부)
│   └── hwpx_to_json.py          # HWPX 변환 (B 단계 내부)
└── scripts/
    ├── rules_aggregate.py       # (참고용, mode_pipeline에서 직접 사용하지 않음)
    └── rules_diff.py             # (참고용, mode_pipeline에서 직접 사용하지 않음)
```

## 실행 흐름도 (파일 경로 포함)

```
main.py
  │
  ├─→ main() [main.py]
  │   │
  │   └─→ mode_pipeline() [pipeline/pipeline_runner.py]
  │       │
  │       ├─→ [B] mode_batch() [pipeline/batch_processor.py]
  │       │   ├─→ convert_docx_to_json() [converter/docx_to_json.py]
  │       │   ├─→ convert_hwpx_to_json() [converter/hwpx_to_json.py]
  │       │   └─→ extract_rules() [analyzer/rule_extractor.py]
  │       │
  │       ├─→ [C~E] RulesAggregator [utils/rules_aggregator.py]
  │       │   ├─→ load_candidates() [utils/rules_aggregator.py]
  │       │   │
  │       │   ├─→ RulesNormalizer [utils/rules_normalizer.py]
  │       │   │   └─→ normalize_rule() [utils/rules_normalizer.py]
  │       │   │
  │       │   ├─→ generate_corpus_stats() [utils/rules_aggregator.py]
  │       │   └─→ generate_company_rules() [utils/rules_aggregator.py]
  │       │
  │       ├─→ [F] extract_differences() [utils/rule_merger.py]
  │       │   └─→ [조건부] ai_validate_differences() [utils/rule_merger.py]
  │       │       └─→ AIRuleExtractor [analyzer/ai_rule_extractor.py]
  │       │
  │       ├─→ [G] convert_rules_to_llm_format() [utils/rule_formatter.py]
  │       │
  │       └─→ [H] TemplateAggregator [utils/template_aggregator.py]
  │           ├─→ add_document() [utils/template_aggregator.py]
  │           ├─→ aggregate() [utils/template_aggregator.py]
  │           ├─→ get_promotion_candidates() [utils/template_aggregator.py]
  │           │
  │           ├─→ TemplateFreezer [utils/template_freezer.py]
  │           │   └─→ freeze_template() [utils/template_freezer.py]
  │           │
  │           └─→ add_template_to_review_json() [utils/rule_formatter.py]
```

## 출력 파일 구조

### candidates_*.json (B 단계)

```json
{
  "metadata": {
    "source_file": "input/temp.hwpx",
    "file_index": 1,
    "total_files": 3
  },
  "font": {"name": "휴먼명조", "size": 11},
  "date_format": {"format": "YYYY. M. D.", "patterns": [...]},
  "template_elements": [...],
  ...
}
```

**위치**: `output/{company}/candidates/candidates_*.json`

### diff_rules.json (F 단계)

```json
{
  "metadata": {
    "type": "diff_rules",
    "description": "base 규칙과의 차이점만 포함한 규칙",
    "base_version": "v5",
    "company": "삼성전자",
    "base_rules": "base_public_v5.json",
    "extracted_at": "2025-01-10T12:00:00"
  },
  "typography": {"body": {"name": "휴먼명조"}},
  "format": {"date": {"primary": "YYYY. M. D.", "alternates": ["YYYY-MM-DD"]}},
  "styles": {
    "heading1": {"font_size": 16, "bold": true},
    "heading2": {"font_size": 13, "bold": true}
  }
}
```

**위치**: `output/{company}/diff_rules.json`

### review.json (G 단계)

```json
[
  {
    "title": "공문서 작성법",
    "section": "typography-body-name",
    "content": "휴먼명조"
  },
  {
    "title": "공문서 작성법",
    "section": "format-date-primary",
    "content": "YYYY. M. D."
  },
  {
    "title": "공문서 작성법",
    "section": "template-metadata",
    "content": "{...}"
  },
  {
    "title": "공문서 작성법",
    "section": "template-elements-text",
    "content": "[...]"
  }
]
```

**위치**: 
- `output/rules/{company}/review.json` (기본)
- `output/{type}/{company}/review.json` (report_format 지정 시)
- `output/{type}/{company}/{jobId}/review.json` (job_id 지정 시)

### frozen_template.json (H 단계)

```json
{
  "version": "1.0",
  "publisher": "삼성전자",
  "created_at": "2025-01-10T12:00:00",
  "total_documents": 3,
  "elements": [
    {
      "id": "heading-1",
      "type": "text",
      "page": 1,
      "y_pct": 5.0,
      "x_pct": 10.0,
      "text": "제목",
      "locator": {"type": "bookmark", "name": "title"},
      "style": {"font_size": 16, "bold": true},
      "locked": true,
      "support": 1.0,
      "confidence": 0.95
    }
  ]
}
```

**위치**: `output/{company}/templates/{company}_v1.json`

## 문서 유형별 분리 (권장)

같은 회사라도 공문/보고서/보도자료는 패턴이 다를 수 있습니다.

```bash
# 공문
python main.py pipeline input/official/ output/ --company 삼성전자 --strict

# 보고서
python main.py pipeline input/report/ output/ --company 삼성전자

# 보도자료
python main.py pipeline input/press/ output/ --company 삼성전자
```

## AI 검증 (F 단계)

AI 검증은 다음 조건을 모두 만족할 때만 실행됩니다:

1. **AI 활성화**: `config.py`의 `AI_RULE_EXTRACTION["enabled"] = True`
2. **API 키 존재**: `GMS_KEY` 환경변수 설정
3. **차이점 존재**: `styles` 또는 `replacements`가 차이점에 포함
4. **검증 활성화**: `AI_RULE_EXTRACTION["validate_rules"]["styles"]` 또는 `["replacements"]`가 `True`

**검증 대상:**
- `styles`: 제목 스타일, 정렬, 페이지 브레이크 등
- `replacements`: 금칙어/권장어 치환 패턴

**검증 결과:**
- AI가 검증한 규칙은 `diff_rules.json`에 반영됨
- 검증 실패 시 코드 추출 결과 사용

## 체크리스트 확인

### ✅ 입출력 스키마 고정

- `normalize_rule()`이 요구사항 스키마(`format`, `typography`, `numbering`, `writing`, `report`)에 맞춰 출력 구조 변환

### ✅ 정규화 → 집계 순서 보장

- `mode_pipeline()`에서 정규화 후 집계 진행
- `aggregator.rules_by_doc`에 정규화된 결과만 할당

### ✅ 대표+대체 포맷

- 날짜: `primary` + `alternates` (최대 2개)
- 통화: `symbol`, `position`, `space`, `examples`
- 천단위: `thousand_separator`

### ✅ 레벨 매핑

- `numbering.levels`: `{"0": "roman_upper", "1": "digit", "2": "hangul", "3": "paren_digit"}`
- `numbering.examples`: 실제 사용 예시

### ✅ 증거/신뢰도

- `report.confidence`: 합의 스코어 기반 계산
- `report.evidence_samples`: 문서에서 실제 사용된 예시

### ✅ diff 최소화

- `are_values_equivalent()`: 동치 비교 (날짜 포맷 변형 등)
- `confidence < 0.5`: `review_needed: true` 표시
- None/기본값 스킵

### ✅ 템플릿 추출

- `template_elements`: 각 문서에서 레이아웃 요소 추출
- 동적 임계치: 문서 수에 따라 `min_documents`, `min_support_ratio` 조정
- 필수/선택/제외 요소 분류
- Locator 기반 요소 식별 (bookmark, text_exact, text_regex, region, style_name)

## 주의사항

1. **통합 실행**: 모든 단계가 `mode_pipeline()` 하나로 통합 실행됨
2. **의존성**: B → C~E → F → G → H 순서로 실행되며, 이전 단계 실패 시 다음 단계 진행 안 됨
3. **AI 검증**: 선택적 실행 (조건 만족 시에만)
4. **템플릿**: H 단계는 선택사항이지만, 템플릿 요소가 있으면 자동 실행

## 성공 기준

- **재현성**: 같은 문서 셋 → 같은 `diff_rules.json`, `review.json`
- **안정성**: 새 문서 추가해도 기존 대표 규칙이 쉽게 뒤집히지 않음 (히스테리시스)
- **가독성**: `review.json`은 LLM/RAG에서 활용 가능한 평탄화된 형식
- **템플릿**: 공통 레이아웃 요소가 정확히 식별되고 고정됨

## 흔한 함정 & 예방

1. **정규화 누락**: 날짜/통화/천단위/번호 기호 동치화 확실히 ✅
2. **AI 검증 실패**: API 키 확인 및 네트워크 연결 확인
3. **템플릿 요소 부족**: 문서에 공통 레이아웃이 없으면 템플릿 추출 건너뜀
4. **diff 과대**: 동치 비교 + None/기본값 스킵 ✅

## SQS 연동 (redocs_worker.py)

S3 업로드 시 SQS 메시지가 트리거되면 `redocs_worker.py`가 자동으로 `mode_pipeline()`을 호출합니다.

```python
# redocs_worker.py 내부
from pipeline.pipeline_runner import mode_pipeline

mode_pipeline(
    input_dir=str(local_input_dir),
    output_dir=str(local_output_dir),
    base_rules_path="base_public_v5.json",
    company_name=company,
    strict_mode=False,
    report_format=file_type,  # "report" or "news"
    job_id=job_id
)
```

**S3 업로드 경로:**
- 입력: `raw/{type}/{companySlug}/{jobId}/{fileId}`
- 출력: `review/{type}/{companySlug}/{jobId}/review.json`

