# 문서 규칙 추출 파이프라인

전체 파이프라인 흐름과 사용 방법을 설명합니다.

## 파이프라인 구조

```
[문서들] → (A) JSON 변환
        → (B) 문서별 규칙 추출 (candidates_*.json)
        → (C) 정규화·상속 병합 (normalize + computed.charPr)
        → (D) 집계/통계 (corpus_stats.json)
        → (E) 합의 규칙 산출 (company_rules.json)
        → (F) base 대비 차이만 (company_diff.json)
```

## 단계별 설명

### (A) JSON 변환
- `converter/docx_to_json.py`: DOCX → JSON
- `converter/hwpx_to_json.py`: HWPX → JSON
- 기존 코드 사용 (수정 없음)

### (B) 문서별 규칙 추출
- `analyzer/rule_extractor.py`: 단일 문서에서 규칙 추출
- `main.py batch`: 여러 문서 일괄 처리 및 `candidates_*.json` 저장
- 기존 `extract_rules()` 함수 그대로 사용

### (C~E) 정규화·집계·합의 규칙 산출
- `utils/rules_normalizer.py`: 정규화 모듈
- `utils/rules_aggregator.py`: 집계/통계/합의 규칙 산출
- `scripts/rules_aggregate.py`: 메인 집계 스크립트

### (F) base 대비 차이 추출
- `scripts/rules_diff.py`: base 규칙과 비교하여 차이점만 추출
- 기존 `utils/rule_merger.py`의 `extract_differences()` 활용

## 사용 방법

### 1단계: 여러 문서 일괄 처리 (B 단계)

```bash
# input/ 디렉토리의 모든 DOCX/HWPX 파일 처리
python main.py batch input/ output/candidates/
```

**출력:**
- `output/candidates/candidates_*.json`: 각 문서의 규칙 추출 결과

### 2단계: 규칙 집계 (C~E 단계)

```bash
# 기본 사용법
python scripts/rules_aggregate.py output/candidates/ output/aggregated/

# 엄격형 모드 (공문, 지원도 ≥ 0.7)
python scripts/rules_aggregate.py output/candidates/ output/aggregated/ --strict

# 출력 파일 경로 지정
python scripts/rules_aggregate.py --in_dir output/candidates/ \
  --out_stats output/corpus_stats.json \
  --out_rules output/company_rules.json \
  --organization "ACME Corp"
```

**출력:**
- `output/aggregated/corpus_stats.json`: 집계 통계 (지원도·빈도·합의 스코어)
- `output/aggregated/company_rules.json`: 합의 규칙 (primary + alternates + confidence + evidence)

### 3단계: base 대비 차이 추출 (F 단계)

```bash
python scripts/rules_diff.py output/aggregated/company_rules.json base_public_v4.json output/company_diff.json
```

**출력:**
- `output/company_diff.json`: base 규칙과 다른 부분만 포함 (동치 비교, confidence 기반 필터링)

### 4단계: 규칙 적용

```bash
python main.py apply input.txt output/company_diff.json output.docx
```

## 파일 구조

```
프로젝트 루트/
├── main.py                      # 메인 스크립트 (extract/batch/apply 모드)
├── analyzer/
│   └── rule_extractor.py        # 문서별 규칙 추출기 (B 단계) - 수정 없음
├── utils/
│   ├── rule_merger.py           # base 대비 차이 추출 (F 단계) - 기존 코드
│   ├── rules_normalizer.py      # 정규화 모듈 (C 단계) - 새로 추가
│   └── rules_aggregator.py      # 집계/통계 모듈 (D~E 단계) - 새로 추가
├── scripts/
│   ├── rules_aggregate.py       # 집계 스크립트 (C~E 단계) - 새로 추가
│   └── rules_diff.py            # 차이 추출 스크립트 (F 단계) - 새로 추가
└── converter/
    ├── docx_to_json.py          # DOCX 변환 (A 단계) - 수정 없음
    └── hwpx_to_json.py          # HWPX 변환 (A 단계) - 수정 없음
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
  ...
}
```

### candidates_normalized_*.json (C 단계)
```json
{
  "format": {
    "date": {
      "tokens": ["2025. 10. 3", "2025-10-03"],
      "primary": "YYYY. M. D.",
      "group": "dot"
    },
    "number": {
      "thousand_separator": ",",
      "percent": {"space": false}
    },
    "currency": {
      "symbol": "원",
      "position": "suffix",
      "space": false,
      "examples": ["1,234원"]
    }
  },
  "typography": {
    "body": {"name": "휴먼명조", "size": 11.0}
  },
  "numbering": {
    "levels": {"0": "roman_upper", "1": "digit", "2": "hangul"},
    "examples": ["Ⅰ. 개요", "1. 배경", "가. 목적"]
  },
  "writing": {"ending": []},
  "report": {
    "font_mix": {
      "distribution": [{"font": "휴먼명조", "ratio": 0.8}]
    }
  }
}
```

### corpus_stats.json (D 단계)
```json
{
  "docs": 3,
  "font_distribution": [
    {"font": "휴먼명조", "ratio": 0.78, "support": 1.0},
    {"font": "휴먼고딕", "ratio": 0.19, "support": 0.67}
  ],
  "date_formats": {
    "primary": "YYYY. M. D.",
    "alternates": ["YYYY-MM-DD"],
    "support": 0.67,
    "weight": 0.85,
    "consensus_score": 0.57
  },
  "numbering_levels": {"0": "roman_upper", "1": "digit", "2": "hangul"},
  "numbering_examples": ["Ⅰ. 개요", "1. 배경", "가. 목적"]
}
```

### company_rules.json (E 단계)
```json
{
  "context": {"organization": "ACME", "document_types": ["official", "report", "press"]},
  "typography": {
    "body": {"name": "휴먼명조", "size": 11.0, "line_spacing": 160},
    "heading": {"h1": {"name": "휴먼명조", "size": 16.0, "bold": true}}
  },
  "numbering": {
    "levels": {"0": "roman_upper", "1": "digit", "2": "hangul"},
    "examples": ["Ⅰ. 개요", "1. 배경", "가. 목적"]
  },
  "format": {
    "date": {
      "primary": "YYYY. M. D.",
      "alternates": ["YYYY-MM-DD"]
    },
    "number": {
      "thousand_separator": ",",
      "percent": {"space": false}
    },
    "currency": {
      "symbol": "원",
      "position": "suffix",
      "space": false,
      "examples": ["1,234원"]
    }
  },
  "writing": {
    "tone": "격식체",
    "ending": []
  },
  "font_policy": {
    "mode": "single_with_exceptions",
    "allowed_secondary_roles": ["heading", "tables.header", "caption"],
    "normalize_misc_to_body": true,
    "secondary_threshold_pct": 0.15
  },
  "report": {
    "confidence": 0.86,
    "evidence_samples": ["날짜: 2025. 10. 3", "번호: Ⅰ. 개요"]
  }
}
```

### company_diff.json (F 단계)
```json
{
  "metadata": {
    "type": "company_diff",
    "description": "base 규칙과 다른 부분만 포함한 회사별 규칙",
    "company_rules": "output/company_rules.json",
    "base_rules": "base_public_v4.json"
  },
  "typography": {"body": {"name": "휴먼명조"}},
  "format": {"date": {"primary": "YYYY. M. D.", "alternates": ["YYYY-MM-DD"]}},
  "numbering": {"levels": {"0": "roman_upper", "1": "digit", "2": "hangul"}}
}
```

## 문서 유형별 분리 (권장)

같은 회사라도 공문/보고서/보도자료는 패턴이 다를 수 있습니다.

```bash
# 공문
python main.py batch input/official/ output/official/candidates/
python scripts/rules_aggregate.py output/official/candidates/ output/official/aggregated/ --strict

# 보고서
python main.py batch input/report/ output/report/candidates/
python scripts/rules_aggregate.py output/report/candidates/ output/report/aggregated/

# 보도자료
python main.py batch input/press/ output/press/candidates/
python scripts/rules_aggregate.py output/press/candidates/ output/press/aggregated/
```

## 체크리스트 확인

### ✅ 입출력 스키마 고정
- `normalize_rule()`이 요구사항 스키마(`format`, `typography`, `numbering`, `writing`, `report`)에 맞춰 출력 구조 변환

### ✅ 정규화 → 집계 순서 보장
- `rules_aggregate.py`에서 정규화 후 집계 진행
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

## 주의사항

1. **기존 코드 수정 없음**: `rule_extractor.py`, `rule_merger.py` 등은 그대로 사용
2. **새로운 파일만 추가**: `rules_normalizer.py`, `rules_aggregator.py`, `rules_aggregate.py`, `rules_diff.py`
3. **main.py 최소 수정**: `mode_batch()` 함수만 추가

## 성공 기준

- **재현성**: 같은 문서 셋 → 같은 `company_rules.json`
- **안정성**: 새 문서 추가해도 기존 대표 규칙이 쉽게 뒤집히지 않음 (히스테리시스)
- **가독성**: `company_rules.json`은 사람이 읽어도 명확 (대표/대체/근거/신뢰)

## 흔한 함정 & 예방

1. **정규화 누락**: 날짜/통화/천단위/번호 기호 동치화 확실히 ✅
2. **폰트 상속 미반영**: `computed.charPr` 병합 필요 (향후 개선)
3. **diff 과대**: 동치 비교 + None/기본값 스킵 ✅

---

## 관련 문서

- [QUICK_START.md](QUICK_START.md) - 빠른 시작 가이드
- **[OUTPUT_FILES.md](OUTPUT_FILES.md)** - 결과 파일 상세 설명 (corpus_stats.json, company_rules.json, company_diff.json)

