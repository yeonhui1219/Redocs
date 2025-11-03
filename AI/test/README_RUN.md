# DOCX 규칙 추출 및 적용 실행 가이드

## 준비사항 확인

### 1. 필요한 파일 확인
```bash
# input 폴더 확인
ls input/

# 필요한 파일:
# - DOCX 파일 (규칙 추출용): company_template.docx
# - TXT 파일 (문서 생성용): test.txt (이미 있음)
# - base_public_v4.json (기본 규칙): 루트에 있음
```

## 실행 방법

### 단계 1: DOCX에서 규칙 추출

```bash
# 기본 실행
python main.py extract input/company_template.docx output/company_A

# 파일이 다른 경로에 있다면
python main.py extract "경로/파일명.docx" output/회사명
```

**실행 결과:**
- `output/company_A/docx_flattened.json` - DOCX 변환 JSON
- `output/company_A/custom_rules.json` - 차이점만 저장된 회사 규칙

### 단계 2: 텍스트에 규칙 적용하여 DOCX 생성

```bash
# 기본 실행
python main.py apply input/test.txt output/company_A/custom_rules.json output/result.docx

# 파일 경로가 다르다면
python main.py apply "입력텍스트.txt" "규칙파일.json" "출력.docx"
```

**실행 결과:**
- `output/result.docx` - 규칙이 적용된 최종 DOCX 파일

## 전체 예시

```bash
# 1. 규칙 추출
python main.py extract input/sample.docx output/company_A

# 2. 규칙 적용하여 문서 생성
python main.py apply input/test.txt output/company_A/custom_rules.json output/final_report.docx
```

## 주의사항

1. **DOCX 파일이 없는 경우:**
   - Word에서 `.doc` 파일을 `.docx`로 변환하거나
   - 새 DOCX 파일을 준비하세요

2. **base_public_v4.json 위치:**
   - 프로젝트 루트에 있어야 합니다
   - 없으면 전체 규칙을 추출합니다

3. **출력 폴더:**
   - `output/` 폴더는 자동 생성됩니다

