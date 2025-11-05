# 빠른 시작 가이드

## 전체 파이프라인 실행 순서

### 전체 흐름
```
[여러 문서] → candidates_*.json → corpus_stats.json + company_rules.json → company_diff.json
```

---

## 🚀 빠른 실행 (권장)

### 통합 파이프라인: 한 번에 실행

```bash
# 기본 실행 (유연형 모드)
python main.py pipeline input/ output/ --company 삼성전자

# 엄격형 모드 (공문용, 지원도 ≥ 0.7)
python main.py pipeline input/ output/ --company 삼성전자 --strict
```

**한 번의 명령으로 다음이 모두 실행됩니다:**
1. ✅ 문서별 규칙 추출 (candidates_*.json)
2. ✅ 규칙 정규화 및 집계 (corpus_stats.json)
3. ✅ 합의 규칙 산출 (company_rules.json)
4. ✅ base 대비 차이 추출 (company_diff.json)

**출력 구조:**
```
output/
└── 삼성전자/
    ├── candidates/              # 1단계 결과
    │   ├── candidates_temp.json
    │   └── ...
    ├── doc_1/                   # 문서별 변환 결과
    ├── doc_2/
    └── aggregated/              # 2~4단계 결과
        ├── corpus_stats.json
        ├── company_rules.json
        └── company_diff.json    # 최종 결과!
```

---

## 단계별 실행 명령어 (고급 사용자용)

### 1단계: 여러 문서 일괄 처리 (B 단계)

```bash
python main.py batch input/ output/
```

**설명:**
- `input/` 디렉토리의 모든 DOCX/HWPX 파일을 처리
- 각 문서별로 `candidates_*.json` 생성
- `output/candidates/` 폴더에 저장

**출력:**
- `output/candidates/candidates_temp.json`
- `output/candidates/candidates_temp1.json`
- `output/candidates/candidates_temp2.json`
- ... (각 문서별)

---

### 2단계: 규칙 집계 (C~E 단계)

```bash
python scripts/rules_aggregate.py output/candidates output/aggregated/
```

**또는 (옵션 지정):**
```bash
# 엄격형 모드 (공문, 지원도 ≥ 0.7)
python scripts/rules_aggregate.py output/candidates output/aggregated/ --strict

# 조직명 지정
python scripts/rules_aggregate.py output/candidates output/aggregated/ --organization "회사명"
```

**출력:**
- `output/aggregated/corpus_stats.json` (통계 정보)
- `output/aggregated/company_rules.json` (통합 규칙)

---

### 3단계: base 대비 차이 추출 (F 단계)

```bash
python scripts/rules_diff.py output/aggregated/company_rules.json base_public_v4.json output/company_diff.json
```

**출력:**
- `output/company_diff.json` (base와 다른 부분만)

---

### 4단계: 규칙 적용 (선택사항)

```bash
python main.py apply input.txt output/company_diff.json output.docx
```

**출력:**
- `output.docx` (규칙이 적용된 문서)

---

## 전체 실행 예시

### 방법 1: 통합 파이프라인 (권장) ⭐

```bash
# 한 번에 모든 단계 실행
python main.py pipeline input/ output/ --company 삼성전자

# 완료! output/삼성전자/aggregated/company_diff.json이 최종 규칙 파일입니다
```

### 방법 2: 단계별 실행 (세밀한 제어)

```bash
# 1단계: 여러 문서 처리
python main.py batch input/ output/ --company 삼성전자

# 2단계: 규칙 집계
python scripts/rules_aggregate.py output/삼성전자/candidates output/삼성전자/aggregated/

# 3단계: base 대비 차이 추출
python scripts/rules_diff.py output/삼성전자/aggregated/company_rules.json base_public_v4.json output/삼성전자/aggregated/company_diff.json

# 완료! output/삼성전자/aggregated/company_diff.json이 최종 규칙 파일입니다
```

---

## 최종 결과물 구조

### 통합 파이프라인 실행 시

```
output/
└── [회사명]/                      # --company로 지정한 이름
    ├── candidates/                # 1단계: 문서별 규칙
    │   ├── candidates_temp.json
    │   ├── candidates_temp1.json
    │   └── candidates_temp2.json
    │
    ├── doc_1/                     # 문서별 변환 결과
    ├── doc_2/
    │   └── ...
    │
    └── aggregated/                # 2~4단계: 집계 및 차이
        ├── corpus_stats.json      # 통계 정보
        ├── company_rules.json     # 통합 규칙
        └── company_diff.json      # 최종 결과! (base 대비 차이)
```

### 단계별 실행 시

```
output/
├── candidates/                    # 1단계 결과
│   ├── candidates_temp.json
│   └── ...
│
└── aggregated/                    # 2~3단계 결과
    ├── corpus_stats.json
    ├── company_rules.json
    └── company_diff.json          # 최종 결과!
```

---

## 주의사항

1. **실행 전**: `input/` 디렉토리에 DOCX/HWPX 파일이 있어야 합니다
2. **base 규칙**: `base_public_v4.json` 파일이 프로젝트 루트에 있어야 합니다 (차이점 추출용)
3. **회사명**: `--company` 옵션을 지정하지 않으면 자동으로 폴더명이 결정됩니다
4. **모드 선택**: 
   - 기본(유연형): 보고서/보도자료에 적합
   - `--strict`: 공문에 적합, 지원도 ≥ 0.7 요구

---

## 문제 해결

### 오류: "Candidates 파일을 찾을 수 없습니다"
- 해결: `output/candidates/` 폴더에 `candidates_*.json` 파일이 있는지 확인
- 경로 확인: `dir output\candidates\candidates*.json`

### 오류: "기본 규칙 파일을 찾을 수 없습니다"
- 해결: `base_public_v4.json` 파일이 프로젝트 루트에 있는지 확인

---

## 📚 관련 문서

- **[OUTPUT_FILES.md](OUTPUT_FILES.md)** - 결과 파일 상세 설명 (corpus_stats.json, company_rules.json, company_diff.json)
- [README_PIPELINE.md](README_PIPELINE.md) - 파이프라인 상세 설명

