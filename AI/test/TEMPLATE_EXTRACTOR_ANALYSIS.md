# Template Extractor 개선사항 분석

## 현재 코드 상태 분석

### ✅ 이미 적용된 부분

#### 1. LayoutElement 구조 (16-35줄)
- `bookmark`, `style_name`, `para_pr_id`, `char_pr_id` 필드가 이미 정의되어 있음
- locator 정보를 저장할 수 있는 구조는 준비되어 있음

#### 2. bin_bbox 함수 (94-101줄)
- bbox 버킷팅 기능이 구현되어 있음
- 다만 `bin_size`가 1.0으로 고정되어 있음 (권장: 1.5~2.0)

#### 3. _extract_font_from_hwpx 함수 (159-195줄)
- char_pr_map을 파라미터로 받을 수 있는 구조
- 폰트 정보 추출 로직이 구현되어 있음
- **문제**: 실제 호출 시 char_pr_map이 전달되지 않음 (460-466줄)

#### 4. 정규화 패턴 (41-57줄)
- 기본적인 정규화 패턴이 구현되어 있음
- 날짜, 숫자, URL, 이메일 마스킹 지원
- **문제**: 제안된 확장 패턴들이 누락됨

#### 5. 이미지 추출 (229-366줄)
- HWPX 이미지 추출 로직이 구현되어 있음
- 위치 정보 추출 및 bbox 계산 지원
- 첫 페이지 이미지를 logo로 처리 (284줄)

---

### ❌ 적용되지 않은 부분

#### 1. HWPX 텍스트 bbox가 0인 문제 (471-479줄)

**현재 상태:**
```python
# bbox는 HWPX에서 직접 추출하기 어려우므로 기본값 사용
bbox = {
    'x': 0,
    'y': 0,
    'width': 0,
    'height': 0,
}
bbox_pct = {'x_pct': 0, 'y_pct': 0, 'width_pct': 0, 'height_pct': 0}
```

**문제점:**
- 모든 HWPX 텍스트 요소의 bbox가 0으로 설정됨
- 위치 기반 fingerprint 생성 불가능
- 공통 레이아웃 요소(상단 제목, 하단 문의처 등) 매칭 어려움

**제안된 해결책:**
- 페이지 상대 슬롯(TOP 15%, HEADER BAND, BODY, FOOTER 10%) 도입
- 문단 순서 + 스타일로 대략의 y 슬롯 추정

---

#### 2. 폰트/스타일 맵 주입 미적용 (460-466줄)

**현재 상태:**
```python
# 폰트 정보 추출 (간단한 버전 - 실제로는 charPr 맵이 필요)
font = {
    'name': '',
    'size_pt': 11.0,  # 기본값
    'bold': False,
    'color_hex': '#000000',
}
```

**문제점:**
- `_extract_font_from_hwpx()` 함수는 char_pr_map을 받을 수 있지만
- 실제 호출 시 char_pr_map이 전달되지 않음
- paraPr/charPr 맵을 json_data에서 추출하는 로직이 없음
- 모든 텍스트가 기본값(11pt, False)으로 설정됨

**제안된 해결책:**
- `_build_hwpx_style_maps()` 함수 추가
- json_data['index']에서 paraPr/charPr 맵 추출
- `_extract_hwpx_sections()`에서 맵을 전달하여 실제 폰트 정보 추출

---

#### 3. 표(Table) 추출 기능 없음

**현재 상태:**
- `_extract_tables_from_hwpx()` 함수가 존재하지 않음
- `extract_from_json()`에서 표 추출 로직 없음 (530-532줄)

**문제점:**
- 보도자료의 '배포일시/배포부서/담당자/연락처' 표를 템플릿으로 추출 불가
- hp:tbl 파싱 로직이 없음
- 메타 영역을 하나의 슬롯으로 묶을 수 없음

**제안된 해결책:**
- `_extract_tables_from_hwpx()` 함수 추가
- hp:tbl → hp:tr → hp:tc → hp:p 구조 파싱
- 셀 텍스트 합치기 및 정규화
- RELEASE_META/CONTACT 슬롯으로 분류

---

#### 4. 정규화 패턴 확장 부족 (41-49줄)

**현재 상태:**
```python
NORMALIZATION_PATTERNS = [
    (r'\d{4}-\d{2}-\d{2}', '{DATE}'),
    (r'\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.', '{DATE}'),
    (r'공보\s*\d{4}-\d{2}-\d{2}\s*호', '공보 {DATE}호'),
    (r'제\s*\d+\s*호', '제 {NUM}호'),
    (r'\d+', '{NUM}'),
    (r'https?://[^\s]+', '{URL}'),
    (r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', '{EMAIL}'),
]
```

**누락된 패턴:**
- 날짜 형식: `YYYY.MM.DD(요일)`, `M월 D일`
- 시간 형식: `HH:MM`, `H시 M분`
- 전화/팩스: `0XX-XXXX-XXXX`, `팩스 : 0XX-XXXX-XXXX`
- 라벨 변형: `자료문의`, `홍보담당`, `언론담당`, `공보관`, `배포일시`, `배포일자`, `담당부서`
- 콜론/전각·반각 통일
- 괄호 변형, '붙임/첨부' 항목, 쪽번호 패턴

**제안된 해결책:**
- 제안된 확장 패턴들을 NORMALIZATION_PATTERNS에 추가
- LABEL_NORMALIZATION 확장

---

#### 5. fingerprint에 style/para/char/bookmark 미포함 (103-130줄)

**현재 상태:**
```python
components = [
    element.type,
    element.text_norm or "",
    element.font.get('name', '') if element.font else '',
    str(round(element.font.get('size_pt', 0) * 2) / 2) if element.font else '',
    element.font.get('color_hex', '') if element.font else '',
    str(element.bbox_pct.get('x_pct', 0)),
    str(element.bbox_pct.get('y_pct', 0)),
]
```

**문제점:**
- `style_name`, `para_pr_id`, `char_pr_id`, `bookmark`가 LayoutElement에는 있지만
- fingerprint 생성 시 포함되지 않음
- 동일 스타일/책갈피 기반의 안정적 매칭 어려움
- 좌표가 bin 값이 아닌 원본 값으로 들어감

**제안된 해결책:**
- fingerprint에 `style_name`, `para_pr_id`, `char_pr_id`, `bookmark` 추가
- 좌표는 `bin_bbox()` 결과 사용 (bin_size 1.5~2.0)

---

#### 6. 페이지 슬롯화 없음

**현재 상태:**
- 페이지 상대 슬롯(TOP 15%, HEADER BAND, BODY, FOOTER 10%) 개념 없음
- HWPX 텍스트의 y 위치가 항상 0

**문제점:**
- 문단 순서로만 위치 추정 불가
- 상단/본문/하단 구분 어려움

**제안된 해결책:**
- 문단 순서 + 스타일로 y 슬롯 추정
- 예: `y_slot = 10 if para_idx < 5 else (50 if para_idx < 50 else 90)`

---

#### 7. bin_size가 1.0으로 고정 (94줄)

**현재 상태:**
```python
def bin_bbox(self, bbox_pct: Dict[str, float], bin_size: float = 1.0) -> Dict[str, float]:
```

**문제점:**
- bin_size가 1.0으로 고정되어 있어 미세한 레이아웃 차이를 허용하지 않음
- 문서 간 살짝 다른 레이아웃이 별개의 요소로 분리됨

**제안된 해결책:**
- bin_size를 1.5~2.0으로 완화
- 또는 동적으로 조정 가능하도록 개선

---

#### 8. 슬롯 추출기(후처리) 없음

**현재 상태:**
- 원시 요소 리스트를 그대로 반환
- TITLE/SUBTITLE/RELEASE_META/CONTACT/BOILERPLATE/BODY/FOOTER 등으로 군집화하는 로직 없음

**문제점:**
- 요소들이 개별적으로만 관리됨
- 의미 있는 슬롯 단위로 묶이지 않음

**제안된 해결책:**
- `collapse_elements_to_slots(elements)` 함수 추가
- 슬롯별 공통 요소(폰트계열/정렬/대략 위치/라벨) 추출

---

## 개선 우선순위

### 🔴 높은 우선순위 (즉시 적용 필요)

1. **HWPX 텍스트 bbox 근사치/페이지 슬롯화** (471-479줄)
   - 위치 기반 매칭의 핵심
   - 가장 큰 문제점

2. **폰트/스타일 맵 주입** (460-466줄)
   - 제목/본문/꼬리말 구분을 위해 필수
   - 이미 함수는 있으나 호출 시 맵 전달 필요

3. **표 추출 기능 추가**
   - 보도자료 메타 영역 추출을 위해 필수

### 🟡 중간 우선순위

4. **정규화 패턴 확장** (41-49줄)
   - 다양한 변형 커버를 위해 필요

5. **fingerprint 강화** (103-130줄)
   - 안정적 매칭을 위해 필요

6. **bin_size 조정** (94줄)
   - 레이아웃 미세 차이 허용

### 🟢 낮은 우선순위

7. **슬롯 추출기(후처리)**
   - 템플릿 집계 단계에서 처리 가능

---

## 요약

### 적용된 부분 (5개)
- ✅ LayoutElement 구조 (locator 필드)
- ✅ bin_bbox 함수
- ✅ _extract_font_from_hwpx 함수 (구조만)
- ✅ 기본 정규화 패턴
- ✅ 이미지 추출

### 미적용 부분 (8개)
- ❌ HWPX 텍스트 bbox 근사치/슬롯화
- ❌ 폰트/스타일 맵 실제 주입
- ❌ 표 추출 기능
- ❌ 정규화 패턴 확장
- ❌ fingerprint에 style/para/char/bookmark 포함
- ❌ 페이지 슬롯화
- ❌ bin_size 조정
- ❌ 슬롯 추출기(후처리)

### 핵심 문제
1. **HWPX 텍스트 bbox가 모두 0** → 위치 기반 매칭 불가
2. **폰트 정보가 기본값** → 제목/본문 구분 어려움
3. **표 추출 없음** → 메타 영역 추출 불가

이 세 가지가 보도자료 공통 템플릿 추출 실패의 주요 원인입니다.



