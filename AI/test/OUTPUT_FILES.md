# 파이프라인 결과 파일 설명

파이프라인 실행 후 생성되는 3개의 주요 JSON 파일에 대한 상세 설명입니다.

---

## 📁 파일 개요

파이프라인 실행 후 `output/[회사명]/aggregated/` 디렉토리에 다음 3개의 파일이 생성됩니다:

1. **`corpus_stats.json`** - 통계 정보 및 데이터 분포
2. **`company_rules.json`** - 합의된 전체 규칙 세트
3. **`company_diff.json`** - Base 규칙 대비 차이점만

---

## 1️⃣ corpus_stats.json

### 역할
여러 문서에서 수집한 원시 데이터의 통계와 분포 정보를 담은 파일입니다.

### 생성 단계
- **D 단계**: 집계/통계 계산 단계에서 생성
- 여러 `candidates_*.json` 파일을 분석하여 통계 산출

### 주요 내용

```json
{
  "docs": 3,                    // 분석한 문서 개수
  "font_distribution": [],      // 폰트 분포 통계
  "date_formats": {
    "primary": "YYYY년 M월 D일",  // 가장 많이 사용된 날짜 형식
    "alternates": [],            // 대체 날짜 형식들
    "support": 0.333,            // 지원도 (3개 중 1개 = 33.3%)
    "weight": 0.25,              // 문서 내 분포 가중치
    "consensus_score": 0.083    // 합의도 점수 (support × weight)
  },
  "numbering_levels": {},       // 번호 체계 레벨별 통계
  "numbering_examples": []      // 번호 체계 예시
}
```

### 주요 필드 설명

| 필드 | 설명 | 예시 |
|------|------|------|
| `docs` | 분석한 문서 개수 | `3` |
| `support` | 규칙이 등장한 문서 비율 (0~1) | `0.333` = 33.3% |
| `weight` | 각 문서 내 분포 가중치 | `0.25` |
| `consensus_score` | 합의도 점수 = support × weight | `0.083` |
| `primary` | 가장 많이 사용된 형식 | `"YYYY년 M월 D일"` |
| `alternates` | 대체 형식 목록 | `["YYYY-MM-DD", "YYYY.MM.DD"]` |

### 용도

✅ **데이터 품질 확인**
- 규칙이 얼마나 일관되게 사용되는지 확인
- 신뢰도가 낮은 규칙(consensus_score < 0.1) 식별

✅ **디버깅 및 분석**
- 어떤 규칙이 어떤 문서에서 발견되었는지 추적
- 규칙 추출 실패 원인 파악

✅ **규칙 검증**
- 합의도가 낮은 규칙은 수동 검토 필요
- `consensus_score`가 높을수록 신뢰도 높음

### 예시 활용

```python
# corpus_stats.json 읽기
with open('corpus_stats.json', 'r', encoding='utf-8') as f:
    stats = json.load(f)

# 신뢰도 낮은 규칙 확인
if stats['date_formats']['consensus_score'] < 0.1:
    print("⚠️ 날짜 형식 합의도가 낮습니다. 수동 검토가 필요합니다.")
```

---

## 2️⃣ company_rules.json

### 역할
여러 문서에서 합의된 규칙을 종합한 **전체 규칙 세트**입니다.

### 생성 단계
- **E 단계**: 합의 규칙 산출 단계에서 생성
- `corpus_stats.json`을 기반으로 최종 규칙 결정

### 주요 내용

```json
{
  "context": {
    "organization": "A",           // 회사/조직명
    "document_types": [            // 문서 유형
      "official",
      "report",
      "press"
    ]
  },
  "typography": {
    "body": {
      "name": "휴먼명조",         // 본문 폰트
      "size": 11.0,               // 본문 폰트 크기
      "line_spacing": 160         // 행간 (%)
    },
    "heading": {
      "h1": {
        "name": "휴먼명조",
        "size": 16.0,
        "bold": true
      }
    }
  },
  "format": {
    "date": {
      "primary": "YYYY년 M월 D일",  // 날짜 형식
      "alternates": []              // 대체 형식
    },
    "number": {
      "thousand_separator": ",",     // 천단위 구분자
      "percent": {
        "space": false               // 퍼센트 공백 여부
      }
    },
    "currency": {
      "symbol": "원",                // 통화 기호
      "position": "suffix",         // 위치 (suffix/prefix)
      "space": false                 // 공백 여부
    }
  },
  "numbering": {
    "levels": {},                   // 번호 체계 레벨별 스타일
    "examples": [                   // 번호 체계 예시
      "Ⅰ. 개요",
      "1. 배경",
      "가. 목적"
    ]
  },
  "writing": {
    "tone": "격식체",              // 문체
    "ending": []                    // 어미 패턴
  },
  "font_policy": {
    "mode": "single_with_exceptions",  // 폰트 정책 모드
    "allowed_secondary_roles": [      // 허용된 예외 역할
      "heading",
      "tables.header",
      "caption"
    ],
    "normalize_misc_to_body": true,    // 기타 폰트를 본문 폰트로 정규화
    "secondary_threshold_pct": 0.15    // 예외 허용 임계값
  },
  "report": {
    "confidence": 0.08,               // 전체 신뢰도 (0~1)
    "evidence_samples": [             // 증거 샘플 (원문 일부)
      "날짜: YYYY년 M월 D일",
      "날짜: YYYY. MM. DD"
    ]
  }
}
```

### 주요 섹션 설명

#### 📝 context
- `organization`: 회사/조직명
- `document_types`: 문서 유형 (official, report, press 등)

#### ✍️ typography
- `body`: 본문 폰트 설정
- `heading`: 제목 폰트 설정 (h1, h2, h3 등)

#### 📅 format
- `date`: 날짜 형식 (primary + alternates)
- `number`: 숫자 형식 (천단위 구분자, 퍼센트 등)
- `currency`: 통화 형식 (기호, 위치, 공백)

#### 🔢 numbering
- `levels`: 번호 체계 레벨별 스타일 매핑
- `examples`: 번호 체계 예시

#### 📖 writing
- `tone`: 문체 (격식체, 구어체 등)
- `ending`: 어미 패턴 (한다, 한다는 등)

#### 🎨 font_policy
- `mode`: 폰트 정책 모드
  - `single_with_exceptions`: 단일 본문체 + 예외 허용
  - `role_based`: 역할별 폰트 지정
- `allowed_secondary_roles`: 예외적으로 허용된 역할
- `normalize_misc_to_body`: 기타 폰트를 본문 폰트로 정규화 여부

#### 📊 report
- `confidence`: 전체 규칙의 신뢰도 (0~1)
  - 높을수록 신뢰도 높음
  - 낮으면 (< 0.1) 수동 검토 필요
- `evidence_samples`: 규칙을 뒷받침하는 원문 샘플

### 용도

✅ **회사 표준 규칙 문서**
- 최종 합의된 규칙을 문서화
- 팀 내 공유 및 검토용

✅ **문서 생성 시 전체 규칙 참조**
- 새 문서 생성 시 이 규칙을 적용
- 규칙 기반 문서 자동 생성

✅ **규칙 검증 및 검토**
- `confidence` 값으로 규칙 신뢰도 확인
- `evidence_samples`로 규칙 근거 확인

### 예시 활용

```python
# company_rules.json 읽기
with open('company_rules.json', 'r', encoding='utf-8') as f:
    rules = json.load(f)

# 본문 폰트 설정 확인
body_font = rules['typography']['body']['name']
body_size = rules['typography']['body']['size']
print(f"본문: {body_font} {body_size}pt")

# 날짜 형식 확인
date_format = rules['format']['date']['primary']
print(f"날짜 형식: {date_format}")

# 신뢰도 확인
confidence = rules['report']['confidence']
if confidence < 0.1:
    print("⚠️ 규칙 신뢰도가 낮습니다. 수동 검토가 필요합니다.")
```

---

## 3️⃣ company_diff.json

### 역할
**Base 규칙(`base_public_v4.json`)과 다른 부분만** 추출한 파일입니다.

### 생성 단계
- **F 단계**: base 대비 차이 추출 단계에서 생성
- `company_rules.json`과 `base_public_v4.json`을 비교

### 주요 내용

```json
{
  "metadata": {
    "type": "company_diff",
    "description": "base 규칙과 다른 부분만 포함한 회사별 규칙",
    "company_rules": "output/A/aggregated/company_rules.json",
    "base_rules": "base_public_v4.json"
  },
  "format": {
    "date": {
      "primary": "YYYY년 M월 D일",  // base와 다른 날짜 형식
      "alternates": []
    }
  },
  "numbering": {
    "levels": {},
    "examples": [
      "Ⅰ. 개요",
      "1. 배경",
      "가. 목적"
    ]
  },
  "report": {
    "confidence": 0.08,
    "evidence_samples": [...],
    "review_needed": true          // 수동 검토 필요 플래그
  }
}
```

### 주요 특징

✅ **차이점만 포함**
- Base 규칙과 동일한 항목은 제외
- 파일 크기가 작아짐 (저장 공간 절약)

✅ **메타데이터 포함**
- 원본 파일 경로 정보
- 생성 시점 정보

✅ **review_needed 플래그**
- 신뢰도가 낮거나 모호한 규칙 표시
- 수동 검토가 필요한 경우 `true`

### 용도

✅ **실제 사용 시 규칙 병합**
```python
# Base 규칙 + 회사별 차이 = 전체 규칙
전체_규칙 = merge(base_public_v4.json, company_diff.json)
# → company_rules.json과 동일한 결과
```

✅ **규칙 저장 공간 절약**
- 전체 규칙 대신 차이점만 저장
- 파일 크기가 작아짐

✅ **Base 규칙 업데이트 시 영향 범위 파악**
- Base가 업데이트되어도 diff만 확인하면 영향 파악 가능
- 규칙 관리 용이

### 예시 활용

```python
# company_diff.json 읽기
with open('company_diff.json', 'r', encoding='utf-8') as f:
    diff = json.load(f)

# Base 규칙 읽기
with open('base_public_v4.json', 'r', encoding='utf-8') as f:
    base = json.load(f)

# 전체 규칙 생성 (병합)
from utils.rule_merger import deep_merge
full_rules = deep_merge(base, diff)

# company_rules.json과 동일한 결과
```

---

## 📊 파일 간 관계도

```
[여러 문서]
    ↓
candidates_*.json (각 문서별 규칙)
    ↓
    ├─→ corpus_stats.json (통계/분포)
    │       ↓
    │   company_rules.json (전체 합의 규칙)
    │       ↓
    │   company_diff.json (base 대비 차이만)
    │
    └─→ [base_public_v4.json]
                ↓
            (비교)
```

---

## 🔄 사용 시나리오

### 시나리오 1: 새 문서 생성

```python
# 1. Base 규칙과 회사별 차이를 병합
from utils.rule_merger import deep_merge

with open('base_public_v4.json', 'r', encoding='utf-8') as f:
    base_rules = json.load(f)

with open('company_diff.json', 'r', encoding='utf-8') as f:
    company_diff = json.load(f)

# 전체 규칙 생성
full_rules = deep_merge(base_rules, company_diff)

# 2. 전체 규칙으로 문서 생성
# → company_rules.json을 직접 사용해도 동일
```

### 시나리오 2: 규칙 검토

1. **`corpus_stats.json`** 확인
   - 데이터 품질 확인
   - 합의도가 낮은 규칙 식별

2. **`company_rules.json`** 확인
   - 전체 규칙 검토
   - 신뢰도 및 증거 샘플 확인

3. **`company_diff.json`** 확인
   - Base와 어떤 부분이 다른지 확인
   - `review_needed: true` 항목 수동 검토

### 시나리오 3: 규칙 저장 및 관리

```python
# 저장 공간 절약: diff만 저장
# 실제 사용 시 base와 병합

# ✅ 효율적
save_file = 'company_diff.json'  # 작은 파일

# ❌ 비효율적
save_file = 'company_rules.json'  # 큰 파일 (base 포함)

# Base 업데이트 시
# 1. 새 base_public_v4.json 로드
# 2. 기존 company_diff.json과 병합
# 3. 새 company_rules.json 생성
```

---

## 📋 요약 비교표

| 파일 | 역할 | 내용 | 크기 | 용도 |
|------|------|------|------|------|
| **corpus_stats.json** | 통계 정보 | 분포, 지원도, 빈도 | 중간 | 분석/검증 |
| **company_rules.json** | 전체 규칙 | 합의된 모든 규칙 | 큼 | 표준 문서 |
| **company_diff.json** | 차이점만 | Base와 다른 부분 | 작음 | 실제 사용 ⭐ |

---

## ⚠️ 주의사항

1. **`company_diff.json`은 항상 Base 규칙과 함께 사용**
   - Base 없이는 불완전한 규칙
   - Base 업데이트 시 diff 재적용 필요

2. **신뢰도가 낮은 규칙은 수동 검토 필수**
   - `confidence < 0.1` 또는 `review_needed: true`
   - `corpus_stats.json`의 `consensus_score` 확인

3. **파일 간 일관성 유지**
   - `company_rules.json` = `base_rules` + `company_diff.json`
   - 파이프라인 재실행 시 모든 파일이 함께 업데이트됨

---

## 📚 관련 문서

- [QUICK_START.md](QUICK_START.md) - 빠른 시작 가이드
- [README_PIPELINE.md](README_PIPELINE.md) - 파이프라인 상세 설명





