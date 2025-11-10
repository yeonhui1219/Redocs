# Gemini AI Assistant Project Guide

## 실행 방법 (How to Run)

1.  **FE 서버 실행**:
    ```bash
    npm i
    npm run dev
    ```

2.  **OnlyOffice Document Server 실행**:
    ```bash
    docker run -i -t -d -p 8080:80 -e JWT_ENABLED=true -e JWT_SECRET=my-secret-key -e DOC_SERVER_ALLOW_PRIVATE_IP_ADDRESS=true --restart=always onlyoffice/documentserver
    ```

3.  **백엔드 서버 실행**:
    `backend` 디렉토리로 이동하여 FastAPI 서버를 실행합니다.
    ```bash
    cd backend
    pip install -r requirements.txt
    uvicorn main:app --reload --host 0.0.0.0 --port 8001
    ```

이 문서는 AI 어시스턴트가 이 프로젝트의 구조와 규칙을 이해하고, 더 효과적으로 지원하기 위해 작성되었습니다.

## 1. 기술 스택 (Tech Stack)

- **Framework**: [Next.js](https://nextjs.org/) (v16)
- **Language**: [TypeScript](https://www.typescriptlang.org/)
- **UI Library**: [React](https://react.dev/) (v19)
- **Styling**: [Tailwind CSS](https://tailwindcss.com/) (v4)
- **State Management**: [Zustand](https://zustand-demo.pmnd.rs/)
- **Linting**: [ESLint](https://eslint.org/)

## 2. 프로젝트 구조 (Project Structure)

```
/
├── public/              # 정적 파일 (이미지, 폰트 등)
├── src/
│   ├── api/             # API 연동 함수
│   ├── app/             # Next.js 라우팅 및 핵심 페이지
│   │   ├── layout.tsx   # 전역 레이아웃
│   │   └── page.tsx     # 메인 페이지
│   ├── assets/          # 빌드 과정에 포함되는 에셋
│   ├── components/      # 재사용 가능한 React 컴포넌트
│   ├── hooks/           # 커스텀 React 훅
│   ├── store/           # Zustand 상태 관리 스토어
│   ├── styles/          # 전역 스타일 (주로 Tailwind 설정)
│   ├── types/           # TypeScript 타입 정의
│   └── utils/           # 유틸리티 함수
├── .gitignore           # Git 무시 파일 목록
├── next.config.ts       # Next.js 설정
├── package.json         # 프로젝트 의존성 및 스크립트
├── postcss.config.mjs   # PostCSS 설정 (Tailwind CSS 연동)
├── tsconfig.json        # TypeScript 설정
└── eslint.config.mjs    # ESLint 린팅 규칙 설정
```

## 3. 주요 명령어 (Available Scripts)

`package.json`에 정의된 주요 스크립트입니다.

- `npm run dev`: 개발 서버를 실행합니다. (http://localhost:3000)
- `npm run build`: 프로덕션용으로 프로젝트를 빌드합니다.
- `npm run start`: 프로덕션 서버를 시작합니다.
- `npm run lint`: ESLint를 사용하여 코드 스타일 및 오류를 검사합니다.

## 4. 저장소 규칙 (Repository Rules)

- **브랜치 전략**:
  - `main`: 프로덕션 배포 브랜치
  - `develop`: 개발 통합 브랜치
  - `feature/[기능이름]`: 기능 개발 브랜치
  - `fix/[이슈번호]`: 버그 수정 브랜치
- **커밋 메시지**: [Conventional Commits](https://www.conventionalcommits.org/) 규칙을 따릅니다.
  - `feat`: 새로운 기능 추가
  - `fix`: 버그 수정
  - `docs`: 문서 변경
  - `style`: 코드 스타일 변경 (포맷팅 등)
  - `refactor`: 코드 리팩토링
  - `test`: 테스트 코드 추가/수정
- **코드 스타일**: ESLint 규칙을 준수합니다. 커밋 전에 `npm run lint`를 실행하여 오류가 없는지 확인해주세요.

## 5. 핵심 파일 (Core Files)

- `src/app/page.tsx`: 애플리케이션의 메인 페이지 컴포넌트. 전체적인 레이아웃을 담당하며, 핵심 기능은 `DraftingPanel`과 `EditorPanel`에 위임합니다.
- `src/app/layout.tsx`: 모든 페이지에 공통으로 적용되는 최상위 레이아웃입니다.
- `src/store/draftStore.ts`: Zustand를 사용한 전역 상태 관리 파일입니다. 문서 초안, AI 결과 등 핵심 상태를 다룹니다.
- `src/components/`: 모든 주요 UI 컴포넌트가 이곳에 위치합니다.
  - `DraftingPanel.tsx`: 초기 문서 작성 및 파일 업로드 화면
  - `EditorPanel.tsx`: `@onlyoffice/document-editor-react` 래퍼 컴포넌트를 사용하여 OnlyOffice 에디터를 렌더링하고, 관련 설정 및 JWT 토큰 요청을 모두 처리하는 핵심 컴포넌트입니다.
  - `CorrectionPanel.tsx`: AI 교정 제안 화면
- `tailwind.config.ts` (또는 `postcss.config.mjs`): Tailwind CSS의 테마, 플러그인 등을 설정합니다. (현재 프로젝트는 `postcss.config.mjs`를 통해 연동)

## 6. 금지 사항 (Prohibited Items)

- **민감 정보 하드코딩 금지**: API 키, 비밀번호 등 민감한 정보는 `.env` 파일을 사용하여 환경 변수로 관리합니다.
- **DOM 직접 조작 금지**: `document.getElementById` 와 같은 DOM 직접 조작 대신 React의 `state`와 `ref`를 사용하세요.
- **ESLint 규칙 무시 금지**: 특별한 이유 없이 `eslint-disable` 주석을 사용하지 마세요.
- **거대한 커밋 지양**: 기능 단위로 잘게 나누어 커밋하여 리뷰와 추적을 용이하게 하세요.
- **임의의 CSS 작성 지양**: 가급적 Tailwind CSS 유틸리티 클래스를 사용하고, 필요한 경우에만 `globals.css`에 최소한의 CSS를 추가하세요.

## 7. 변경 내역 (Changelog)

- **2025-11-10**: AI 교정 플러그인 아키텍처 도입
  - **아키텍처 요약**: `CorrectionPanel.tsx` (React)는 더 이상 "리모컨"이 아니며, OnlyOffice 에디터 내부에 로드되는 "AI 교정 플러그인" (HTML/JS)이 실제 문서 수정의 주체가 됩니다.
  - **실행 플로우**:
    1.  **FE (DraftingPanel)**: 사용자가 파일을 업로드합니다.
    2.  **FE → BE (:8001)**: FE가 BE(FastAPI)의 `/api/upload`로 파일을 전송합니다.
    3.  **BE (FastAPI)**: BE는 파일을 저장(`uploads/`)하고, `config`에 필요한 정보(Key, URL)와 `token`을 생성하여 FE로 응답합니다.
    4.  **FE (EditorPanel)**: FE가 BE로부터 받은 `config` 객체에 `plugins` 속성을 추가합니다. 이 속성은 AI 교정 플러그인(`http://localhost:3000/ai-plugin/config.json`)을 가리킵니다.
        ```javascript
        // EditorPanel.tsx (config 조립)
        const config = {
          ...baseConfig, // (documentKey, fileUrl, token 등)
          editorConfig: {
            ...baseEditorConfig,
            // ★★★ 플러그인 로드 ★★★
            plugins: {
              pluginsData: ["http://localhost:3000/ai-plugin/config.json"]
            }
          }
        };
        ```
    5.  **OnlyOffice 엔진 (:8080)**: FE로부터 이 `config`를 받아, (A) 문서를 로드하고, (B) **"AI 교정 플러그인"**을 로드하여 편집기 **"내부"**의 오른쪽 사이드바에 띄웁니다.
    6.  **AI 교정 데이터 요청**:
        - **옵션 A (권장)**: "AI 교정 플러그인"(내부 JS)이 BE(:8001)의 `/api/ai-correct`를 직접 호출하여 "수정 지시서 JSON"을 받아옵니다.
        - **옵션 B**: FE(React)가 BE에서 JSON을 받아, `editor.executeMethod()`로 "플러그인"에 전달합니다.
    7.  **실시간 수정**:
        - 사용자가 **"플러그인 내부"**의 [수정] 버튼을 클릭합니다.
        - **"플러그인 내부"**의 `plugin.js`가 `Api.GetDocument().SearchAndReplace(...)` (내부 API)를 호출합니다.
        - 문서 텍스트가 실시간으로 수정됩니다.

- **2025-11-10**: OnlyOffice 플러그인 구현 및 문제 해결 과정
  - **개요**: OnlyOffice 에디터에 AI 교정 플러그인을 성공적으로 구현하고, 이 과정에서 발생한 다양한 문제점들을 해결했습니다.
  - **주요 해결 과정**:
    1.  **플러그인 파일 생성**: `public/ai-plugin` 디렉토리 내에 `config.json`, `index.html`, `plugin.js`, `icon.png` 파일들을 생성했습니다.
    2.  **`EditorPanel.tsx` 설정**: `pluginsData` 경로를 `http://localhost:8080/sdkjs-plugins/ai-plugin/config.json`으로 설정하여 OnlyOffice 서버의 플러그인을 참조하도록 했습니다.
    3.  **CORS 문제 해결**: `next.config.ts`에 `Access-Control-Allow-Origin: *` 헤더를 추가하여 React 앱(:3000)과 OnlyOffice 에디터(:8080) 간의 교차 출처 요청을 허용했습니다.
    4.  **플러그인 파일 배포 아키텍처 변경**: `ai-plugin` 폴더를 React 앱의 `public` 디렉토리에서 OnlyOffice Docker 컨테이너의 `sdkjs-plugins` 디렉토리(`docker cp public/ai-plugin awesome_dirac:/var/www/onlyoffice/documentserver/sdkjs-plugins/`)로 이동하여 플러그인과 에디터가 **동일 출처(Same-Origin)**에서 실행되도록 했습니다. 이는 `SecurityError`를 해결하는 핵심 조치였습니다.
    5.  **`config.json` 수정**: `baseUrl`을 제거하고 `url`과 `icons` 경로를 상대 경로(`"index.html"`, `["icon.png"]`)로 되돌렸습니다. `name`과 `description`은 영어("AI Plugin")로 변경했습니다.
    6.  **`index.html` 수정**: `plugin.js` 스크ript 태그를 `<body>`의 맨 아래로 이동시켰습니다. 또한, `window.Asc` 객체 로드 문제를 해결하기 위해 `api.js` 스크립트 태그를 `<head>`에 추가했습니다.
    7.  **`plugin.js` 수정**: 플러그인 초기화 시점의 경주 상태(Race Condition)를 해결하기 위해 `window.onload` 이벤트와 `if (window.Asc && window.Asc.plugin)` 조건을 사용하여 `window.Asc` API가 완전히 로드된 후에 플러그인 로직이 실행되도록 "표준 양식"으로 코드를 수정했습니다.
  - **결과**: 이 과정을 통해 OnlyOffice 에디터의 `[Plugins]` 탭에 "AI Plugin" 버튼이 성공적으로 나타나고, `SearchAndReplace` 기능이 정상적으로 작동하게 되었습니다.

- **2025-11-10**: React 래퍼 환경에서 OnlyOffice 문서 수정 방법 확립
  - **문제**: `@onlyoffice/document-editor-react` 래퍼를 통해 얻은 에디터 인스턴스에서 문서 내용을 직접 수정하는 `Api.GetDocument()`와 같은 저수준 API에 접근할 수 없음.
  - **원인**: React 래퍼는 보안상의 이유로 저수준 문서 API를 직접 노출하지 않음. `window.DocEditor.instances[key]`로 얻은 객체는 문서 API가 아닌, `downloadAs`와 같은 상위 레벨의 "컨트롤러" 객체임.
  - **해결책**: 래퍼가 제공하는 `executeMethod()` 함수를 "명령 실행기"로 사용. React 앱에서 `SearchAndReplace`와 같은 내부 명령을 JSON 데이터로 구성하여 `executeMethod('asc_pluginRun', ...)` 형태로 전달하면, OnlyOffice가 내부적으로 해당 명령을 실행함. 이는 외부에서 문서 내용을 수정하는 공식적인 방법임.

- **2025-11-04**: `layout.tsx` 구조 리팩토링 및 `metadata` 내보내기 오류 해결
  - **문제**: `'use client'`가 적용된 `layout.tsx`에서 `metadata`를 내보내려 할 때 Next.js 빌드 오류 발생.
  - **해결**: 서버/클라이언트 컴포넌트 관심사를 분리.
    1.  **`src/components/ScriptLoader.tsx`**: OnlyOffice 스크립트 로딩을 전담하는 새로운 클라이언트 컴포넌트 생성.
    2.  **`src/app/layout.tsx`**: `'use client'` 지시어를 제거하여 서버 컴포넌트로 복원하고, `metadata`를 다시 내보내도록 수정. `ScriptLoader` 컴포넌트를 가져와 사용.
    3.  **결과**: SEO를 위한 `metadata`와 클라이언트 측 스크립트 로딩 기능을 모두 유지하면서 Next.js 모범 사례에 부합하는 구조로 개선.

- **2025-11-04**: OnlyOffice 연동 방식 리팩토링 (`@onlyoffice/document-editor-react` 도입)
  - **문제**: `useEffect`를 사용한 수동 초기화 방식은 코드가 복잡하고, 경쟁 상태(race condition) 등 잠재적 오류 발생 가능성이 높음.
  - **해결**: 공식 React 래퍼(wrapper)인 `@onlyoffice/document-editor-react` 패키지를 도입.
    1.  **`EditorPanel.tsx`**: 이제 이 컴포넌트가 `<DocumentEditor>`를 직접 렌더링하고, `config` 생성, 토큰 요청 등 모든 연동 로직을 담당. 관심사를 명확히 분리.
    2.  **`page.tsx`**: 복잡한 `useEffect` 초기화 로직을 모두 제거하고, 스토어(`docEditor`)를 통해 준비된 에디터 인스턴스를 받아 사용하는 역할만 수행하도록 단순화.
    3.  **안정성 향상**: 래퍼의 `onReady` prop을 통해 에디터 API가 완전히 준비된 상태에서만 인스턴스를 받아오므로, "Api not available" 같은 오류를 원천적으로 방지.

- **2025-11-04**: OnlyOffice 런타임 오류 수정 (`TypeError: endsWith`)
  - **문제**: 에디터 로드 시 `Cannot read properties of undefined (reading 'endsWith')` 런타임 오류 발생.
  - **원인**: `@onlyoffice/document-editor-react` 컴포넌트에 필수 prop인 `documentServerUrl`이 누락됨. 이로 인해 컴포넌트 내부에서 서버 주소를 찾지 못해 URL 관련 처리 중 오류 발생.
  - **해결**: `EditorPanel.tsx`의 `<DocumentEditor>` 컴포넌트에 `documentServerUrl="http://localhost:8080"` prop을 명시적으로 추가하여 문제를 해결.


- **2025-10-30**: 한글 파일명 웹소켓 오류 해결 (UUID 전략 적용)
  - **문제**: 한글 파일명 사용 시 OnlyOffice 웹소켓 연결 실패 (400 Bad Request).
  - **원인**: OnlyOffice Document Server가 URL 경로에 ASCII가 아닌 문자가 포함되는 것을 처리하지 못함.
  - **해결책**: 파일명 처리 전략을 변경하여, 내부적으로는 안전한 UUID 기반 파일명을 사용하고 사용자에게는 원본 한글 파일명을 표시.
    1.  **Backend (`main.py`)**: 파일 업로드 시 `uuid` 모듈을 사용하여 고유한 영문/숫자 파일명(예: `a1b2c3d4.docx`)을 생성하여 저장. `fileUrl`과 `key`는 이 안전한 파일명을 기반으로 생성. `title`은 원본 한글 파일명 사용.
    2.  **Frontend (`page.tsx`)**: OnlyOffice `config` 객체 초기화 시 `key` 값으로 백엔드에서 받은 UUID 기반의 안전한 `documentKey`를 사용하고, `title` 값으로는 원본 `uploadedFileName`을 사용하도록 수정.



- **2025-10-30**: OnlyOffice 연동 심층 디버깅 및 JWT 보안 적용
  - **문제**: OnlyOffice 편집기에서 문서 로드 시 "Download Failed", "The document security token is not correctly formed" 등 다양한 오류 발생.
  - **과정**:
    1. 파일 경로, CORS, 콜백 핸들러, 방화벽, Docker 네트워크 등 다각도로 문제 분석 및 수정.
    2. `docker exec wget` 테스트를 통해 컨테이너-호스트 간 네트워크 연결은 정상임을 최종 확인.
    3. `JWT_ENABLED=false` 옵션이 기대와 다르게 동작하거나, 다른 설정과 충돌하여 오해의 소지가 있는 오류를 발생시키는 것으로 결론.
  - **최종 해결책**: 공식 문서의 권장 사항에 따라 JWT 보안을 정식으로 구현.
    1. **Docker:** `-e JWT_ENABLED=true` 및 `-e JWT_SECRET=my-secret-key` 옵션으로 컨테이너를 재시작.
    2. **Backend:** JWT 토큰을 동적으로 생성하고 서명하는 Python FastAPI 백엔드 서버(`FE/backend/main.py`)를 신규 구현. 토큰 Payload 구조와 만료 시간을 표준에 맞게 설정.
    3. **Frontend:** `page.tsx`에서 편집기 초기화 전에 새로운 백엔드 API를 호출하여 유효한 토큰을 받아오도록 로직을 비동기 방식으로 변경.


- **2025-10-30**: OnlyOffice 통합
  1. `draftStore.ts`: `pdfUrl` 및 `cleanupPdfUrl`을 `fileUrl` 및 `cleanupFileUrl`로 각각 변경하여 범용 파일 처리를 지원하도록 업데이트했습니다.
  2. `src/types/index.ts`: 스토어의 상태 및 액션 타입 정의를 위 변경 사항에 맞춰 업데이트했습니다.
  3. `EditorPanel.tsx`: PDF `iframe`을 OnlyOffice 편집기를 렌더링할 `div` 컨테이너 (`id="onlyoffice-editor"`)로 교체하고, `fileUrl`을 사용하도록 수정했습니다.
  4. `page.tsx`:
      - 스토어에서 `fileUrl` 및 `uploadedFileName`을 가져오도록 수정했습니다.
      - `cleanupFileUrl` 액션을 호출하도록 수정했습니다.
      - `viewMode`가 'reviewing'일 때 OnlyOffice 편집기를 초기화하고, 컴포넌트 언마운트 시 편집기 인스턴스를 파괴하는 `useEffect` 훅을 추가했습니다.

- **2025-10-30**: OnlyOffice 로드 오류 수정
  - **원인**: OnlyOffice API 스크립트(`api.js`)가 로드되기 전에 편집기 초기화 코드가 실행되어 `window.DocsAPI`가 `undefined`가 되는 문제.
  - **해결**: 
    1. **`draftStore.ts` & `types/index.ts`**: 스크립트 로드 상태를 관리하기 위한 `isScriptLoaded` 상태와 `setScriptLoaded` 액션을 추가했습니다.
    2. **`layout.tsx`**: `next/script`의 `onLoad` 콜백을 사용하여 스크립트 로드가 완료되면 `isScriptLoaded` 상태를 `true`로 설정하도록 수정했습니다. 이를 위해 `layout.tsx`를 클라이언트 컴포넌트(`'use client'`)로 전환했습니다.
    3. **`page.tsx`**: 편집기 초기화 `useEffect` 훅이 `isScriptLoaded`가 `true`일 때만 실행되도록 조건을 추가하여, 스크립트가 완전히 로드된 후에만 편집기를 생성하도록 보장했습니다.

## 8. 배포 가이드 (Deployment Guide)

실제 서비스 환경(`k13e109.p.ssafy.io`)에 배포할 때 필요한 주요 변경 사항입니다.

### 1. 프론트엔드 주소 변경

- **대상 파일**: `src/components/EditorPanel.tsx`, `src/components/ScriptLoader.tsx`
- **도메인**: 모든 `localhost` 주소는 실제 서비스 도메인(예: `k13e109.p.ssafy.io`) 기반의 주소로 변경되어야 합니다.

#### `src/components/EditorPanel.tsx`

`EditorPanel.tsx` 내부에서 OnlyOffice 설정을 담당하므로, 두 개의 주요 주소를 변경해야 합니다.

1.  **`documentServerUrl` 변경**:
    -   **기존 (로컬)**: `http://localhost:8080`
    -   **변경 (배포)**: `http://k13e109.p.ssafy.io/onlyoffice/`
        ```jsx
        <DocumentEditor
          documentServerUrl="http://k13e109.p.ssafy.io/onlyoffice/"
          // ... other props
        />
        ```

2.  **`callbackUrl` 변경**:
    -   **기존 (로컬)**: `http://host.docker.internal:3000/api/onlyoffice/callback`
    -   **변경 (배포)**: `http://k13e109.p.ssafy.io/api/onlyoffice/callback`
        ```typescript
        const baseConfig = {
            // ...
            editorConfig: {
                callbackUrl: "http://k13e109.p.ssafy.io/api/onlyoffice/callback",
                // ...
            },
        };
        ```

#### `src/components/ScriptLoader.tsx`

1.  **OnlyOffice API 스크립트 주소 변경**:
    -   **기존 (로컬)**: `http://localhost:8080/.../api.js`
    -   **변경 (배포)**: `http://k13e109.p.ssafy.io/onlyoffice/web-apps/apps/api/documents/api.js`
        ```jsx
        <Script src="http://k13e109.p.ssafy.io/onlyoffice/web-apps/apps/api/documents/api.js" ... />
        ```

### 2. OnlyOffice Docker 실행 명령어 (배포용)

- `DOC_SERVER_ALLOW_PRIVATE_IP_ADDRESS` 옵션은 Nginx가 프록시 역할을 하므로 더 이상 필요하지 않습니다.
- `JWT_SECRET`은 실제 프로덕션 환경에 맞는 강력한 비밀 키로 변경해야 합니다.

#### 기본 명령어
```bash
docker run -i -t -d -p 8080:80 \
  -e JWT_ENABLED=true \
  -e JWT_SECRET=my-production-secret-key \
  --restart=always onlyoffice/documentserver
```

#### 한글 폰트 적용 명령어 (Dockerfile 방식)

로컬 폰트 폴더 마운트(`-v` 옵션) 방식이 불안정한 경우, 폰트를 포함한 커스텀 Docker 이미지를 직접 빌드하는 것이 가장 확실한 방법입니다.

1.  **`Dockerfile` 생성**:
    프로젝트 루트(`FE` 폴더)에 `Dockerfile`이라는 이름의 파일을 생성하고 아래 내용을 추가합니다.

    ```dockerfile
    FROM onlyoffice/documentserver

    # my-fonts 폴더를 이미지 안으로 복사
    COPY my-fonts/ /usr/share/fonts/my-fonts/

    # 폰트 캐시를 업데이트하고 서비스를 재시작
    RUN documentserver-generate-allfonts.sh
    ```

2.  **커스텀 이미지 빌드**:
    `FE` 폴더에서 아래 명령어를 실행하여 `my-onlyoffice-fonts`라는 이름의 새 이미지를 빌드합니다. (`my-fonts` 폴더와 `Dockerfile`이 같은 위치에 있어야 합니다.)

    ```bash
    docker build -t my-onlyoffice-fonts .
    ```

3.  **빌드된 이미지로 컨테이너 실행**:
    이제 `-v` 옵션 없이, 새로 만든 이미지 이름으로 컨테이너를 실행합니다.

    ```bash
    docker run -i -t -d -p 8080:80 \
      -e JWT_ENABLED=true \
      -e JWT_SECRET=my-production-secret-key \
      --restart=always my-onlyoffice-fonts
    ```
    이 방식은 폰트가 이미지에 포함되어 있으므로, 컨테이너를 새로 실행할 때마다 폰트 캐시를 갱신할 필요가 없습니다.

### 3. 새로운 글꼴 추가 시

`my-fonts` 폴더에 새로운 글꼴 파일(.ttf, .otf 등)을 추가한 경우, 변경 사항을 적용하려면 커스텀 이미지를 다시 빌드해야 합니다.

1.  **새 글꼴 파일 추가**: 로컬의 `my-fonts` 폴더에 새 글꼴 파일을 복사합니다.
2.  **이미지 재빌드**:
    ```bash
    docker build -t my-onlyoffice-fonts .
    ```
3.  **기존 컨테이너 중지/삭제 후 새 이미지로 재실행**: 위 3단계의 `docker run` 명령어를 다시 실행하여 새 컨테이너를 시작합니다.
4.  **브라우저 새로고침**: 웹 브라우저에서 OnlyOffice 편집기 페이지를 강제로 새로고침(`Ctrl + Shift + R`)하여 변경 사항을 적용합니다.
    ```