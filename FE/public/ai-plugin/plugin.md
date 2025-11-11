# OnlyOffice AI Plugin 개발 일지 (2025년 11월 11일)

## 1. 초기 문제 진단 및 Dockerfile 방식 시도

### 문제점
- OnlyOffice API (window.Asc) not found 오류 발생.
- 플러그인 로딩 및 API 접근 문제.

### Dockerfile 방식 시도
- `FE/Dockerfile` 생성: OnlyOffice Docker 이미지에 `ai-plugin` 폴더와 `my-fonts`를 복사하도록 설정.
- `FE/src/components/EditorPanel.tsx` 수정: `pluginsData` 경로를 OnlyOffice 서버 내부 경로(`/sdkjs-plugins/ai-plugin/config.json`)로 변경.
- `FE/src/components/ScriptLoader.tsx` 및 `isScriptLoaded` 상태 제거: `@onlyoffice/document-editor-react` 컴포넌트가 자체적으로 스크립트를 로드하므로 수동 로더 제거.

## 2. CORS 방식 회귀 및 "좀비 캐시" 문제 해결 시도

### 문제점
- Dockerfile 방식에서도 "API not found" 오류 지속.
- `EditorPanel.tsx`의 `pluginsData`에 `autostart` 설정 누락 및 `config.json`의 `baseUrl` 문제.
- Docker 컨테이너 내부의 "좀비 캐시"로 인해 변경 사항이 즉시 반영되지 않는 문제.

### 해결 시도
- `EditorPanel.tsx` 수정: `pluginsData`를 Next.js 서버 경로(`http://localhost:3000/ai-plugin/config.json`)로 되돌림.
- `FE/public/ai-plugin/config.json` 수정: `guid`를 `asc.{38E022EA-AD92-45FC-B22B-89494F89284A}`로 변경하고 `baseUrl` 추가.
- `FE/public/ai-plugin/index.html` 수정: `api.js` 스크립트 경로를 절대 경로(`http://localhost:8080/...`)로 변경.
- `FE/public/ai-plugin/plugin.js` 확인: `window.onload` 패턴 사용 확인 (이 시점에는 아직 `window.onload`가 유지됨).
- **Docker 배포 및 캐시 삭제 절차 반복**: `docker exec rm -rf`, `docker cp`, `docker exec supervisorctl restart all` (이후 `nginx reload`로 변경) 명령어를 통해 컨테이너 내부 플러그인 업데이트 및 캐시 초기화 시도.

## 3. `callCommand` 권한 문제 및 `EditorPanel.tsx` 권한 명시

### 문제점
- 플러그인 버튼 클릭 시 `callCommand`가 실패하는 문제 발생.
- `callCommand`는 문서 수정 권한이 필요하며, `editorConfig.mode` 또는 `document.permissions` 설정이 원인일 수 있다는 진단.

### 해결
- `FE/src/components/EditorPanel.tsx` 수정: `baseConfig.document` 객체에 `permissions: { edit: true, review: true, comment: true }`를 명시적으로 추가하여 편집 권한 부여.

## 4. `plugin.js`의 `window.onload` 문제 및 공식 권장 방식 적용

### 문제점
- `plugin.js`에서 `window.onload`를 사용하는 방식이 OnlyOffice 플러그인 로딩 방식과 충돌할 수 있다는 진단.
- `api.js`가 로드되기 전에 `plugin.js`가 실행되어 `window.Asc`가 `undefined`인 문제 발생.

### 해결
- `FE/public/ai-plugin/plugin.js` 수정: `window.onload` 래퍼를 제거하고, 공식 문서에서 권장하는 `window.Asc.plugin.init`을 직접 정의하는 방식으로 변경.

## 5. 기능 확장: 텍스트 스타일 변경 및 선택 영역 교체

### 기능 추가
- `FE/public/ai-plugin/index.html` 수정:
    - '굵게', '기울임', '밑줄', '취소선' 버튼 추가.
    - '글자 크기 +' 및 '글자 크기 -' 버튼 추가 (기존 숫자 입력 대체).
    - '선택 영역 텍스트로 바꾸기' 버튼 추가.
- `FE/public/ai-plugin/plugin.js` 수정:
    - `getSelectedRange` 헬퍼 함수를 사용하여 선택 영역 또는 현재 단어 가져오기.
    - 각 스타일 버튼에 대한 `onclick` 이벤트 리스너 추가: `oRange.SetBold(!oTextPr.b)` 등 토글 로직 구현.
    - '글자 크기 +' 및 '-' 버튼에 대한 `onclick` 이벤트 리스너 추가: `oRange.SetFontSize(currentSize +/- 2)` 로직 구현.
    - '선택 영역 텍스트로 바꾸기' 버튼에 대한 `onclick` 이벤트 리스너 추가: `oRange.SetText(replaceText)` 로직 구현.

## 6. UI 간소화

### UI 변경
- `FE/public/ai-plugin/index.html` 수정:
    - '찾을 내용' 입력 필드 및 '선택 범위에서 바꾸기', '문서 전체에서 바꾸기' 버튼 제거.
    - '선택 영역 텍스트로 바꾸기' 버튼의 텍스트를 '선택 영역을 위 텍스트로 변경'으로 변경.
- `FE/public/ai-plugin/plugin.js` 수정:
    - 제거된 버튼들에 대한 이벤트 리스너 삭제.

## 7. `window.Asc` undefined 문제 재발 및 폴링(Polling) 방식 도입

### 문제점
- `plugin.js:147 Plugin script: window.Asc or window.Asc.plugin is undefined.` 오류 재발.
- `api.js`는 `200 OK`로 로드되지만, `window.Asc`가 정의되지 않는 문제.
- `window.onload` 재도입 후에도 문제 지속.

### 해결 시도
- `FE/public/ai-plugin/plugin.js` 수정:
    - `window.onload` 래퍼를 제거하고, `window.Asc` 객체가 정의될 때까지 100ms 간격으로 최대 50회(5초) 동안 확인하는 폴링(Polling) 메커니즘 도입.
    - `checkApiReady` 함수를 통해 `window.Asc`가 준비되면 `initializePluginLogic` 실행.
    - `window.parent.Asc` 존재 여부를 확인하는 `console.log` 추가 시도 (사용자 취소).

---
**모든 코드 변경 후에는 항상 다음 단계를 수행했습니다:**
1.  `docker exec zealous_hermann rm -rf /var/www/onlyoffice/documentserver/sdkjs-plugins/ai-plugin`
2.  `docker cp FE/public/ai-plugin zealous_hermann:/var/www/onlyoffice/documentserver/sdkjs-plugins/`
3.  `docker exec zealous_hermann supervisorctl restart all` (또는 `sudo service nginx reload`)
4.  브라우저 캐시 완전 삭제 후 시크릿 모드에서 테스트.
