# OnlyOffice 통합 개발 계획서

## 1. 개요

본 문서는 기존 `BE/redocs` Java 백엔드와 OnlyOffice Document Server를 통합하여, 일관성 있고 안정적인 문서 편집 환경을 구축하기 위한 개발 계획을 정의합니다. 별도의 FastAPI 백엔드(`BE/onlyoffice`)를 제거하고, 모든 관련 기능을 Java 백엔드에서 처리하는 것을 목표로 합니다.

---

## 1.5. 서비스별 역할 분배

각 서버는 명확하게 분리된 역할을 수행합니다.

-   **프론트엔드 (리모컨, FE @ Port 3000)**
    -   사용자에게 UI를 제공하고, 모든 상호작용의 시작점 역할을 합니다.
    -   파일 업로드, 토큰 요청 등 필요한 작업을 **백엔드**에 요청합니다.
    -   **OnlyOffice 엔진**으로부터 뷰어 API(e.g., `SearchAndReplace`)를 받아 실시간 수정을 제어합니다.

-   **백엔드 (두뇌, BE @ Port 8081)**
    -   모든 비즈니스 로직, 인증, 데이터 영속성을 책임집니다.
    -   OnlyOffice용 JWT 토큰을 **발급**합니다.
    -   파일을 S3나 서버에 **저장**하고, 접근 가능한 URL을 생성합니다.
    -   OnlyOffice 저장 신호(Callback)를 받아 수정된 파일을 **최종 저장**합니다.
    -   AI 서버(:8000)와 통신하여 교정/분석 결과를 받아옵니다.

-   **OnlyOffice 엔진 (엔진, Docker @ Port 8082)**
    -   문서 렌더링, 편집 UI 제공 등 핵심 "엔진"의 역할을 수행하는 블랙박스입니다.
    -   백엔드가 발급한 JWT 토큰을 **검증**합니다.
    -   백엔드가 제공한 URL에서 문서를 **가져와** 화면에 표시합니다.
    -   편집 내용 저장 시, 백엔드의 Callback URL로 **신호를 보냅니다.**

---

## 2. 최종 서버 아키텍처 (k13e109.p.ssafy.io)

배포 환경에서는 Nginx를 리버스 프록시로 사용하여 외부 요청(Port 80)을 내부 서비스로 라우팅합니다. 이를 통해 도메인 기반의 깔끔한 URL을 사용하고 포트 충돌을 방지합니다.

-   **`http://k13e109.p.ssafy.io/` (Port 80, Nginx)**
    -   `location /`: 프론트엔드 (FE, Next.js) `localhost:3000`으로 프록시
    -   `location /api/`: Java 백엔드 (BE) `localhost:8081`으로 프록시
    -   `location /onlyoffice/`: OnlyOffice Docker `localhost:8082`으로 프록시
-   **`localhost:8000`**: AI 서버
-   **`localhost:8080`**: Jenkins 서버
-   **`localhost:8081`**: **Redocs 백엔드 (BE, Java/Spring Boot)**
-   **`localhost:8082`**: **OnlyOffice Docker 엔진**

---

## 3. 개발 작업 목록

### 3.1. 환경 설정

1.  **Nginx 설정 (담당자: 서버 인프라 담당)**
    -   **목표**: 외부 도메인 요청을 내부 서비스 포트로 올바르게 전달합니다.
    -   **작업**: Nginx 설정 파일에 위 아키텍처에 명시된 `proxy_pass` 규칙 3개를 추가합니다.

2.  **OnlyOffice Docker 서버 실행 (담당자: 백엔드/서버)**
    -   **목표**: Jenkins(8080) 및 Java(8081)와 충돌을 피하고, `8082` 포트에서 OnlyOffice를 실행합니다.
    -   **작업**: 아래 명령어를 사용하여 Docker 컨테이너를 실행합니다.
        ```bash
        docker run -i -t -d -p 8082:80 \
          -e JWT_ENABLED=true \
          -e JWT_SECRET=my-secret-key \
          -e DOC_SERVER_ALLOW_PRIVATE_IP_ADDRESS=true \
          --restart=always onlyoffice/documentserver
        ```

### 3.2. 백엔드 개발 (Java/Spring Boot)

-   **담당자**: 백엔드 팀
-   **목표**: Jenkins와의 포트 충돌을 피하고, OnlyOffice 연동 API를 구현합니다.

    1.  **포트 변경 (필수)**
        -   **파일**: `BE/redocs/src/main/resources/application.yml`
        -   **작업**: `server.port: 8081` 설정을 추가하여 애플리케이션 포트를 `8081`로 변경합니다.

    2.  **API 기능 추가 (필수)**
        -   **파일 업로드 API**: `POST /api/upload`
        -   **JWT 토큰 생성 API**: `POST /api/generate-token`
        -   **OnlyOffice 콜백 API**: `POST /api/onlyoffice/callback` (응답: `{"error": 0}`)

### 3.3. 프론트엔드 개발 (Next.js)

-   **담당자**: 프론트엔드 팀
-   **목표**: 모든 API 및 스크립트 요청 주소를 Nginx를 통해 라우팅되는 최종 도메인 주소로 변경합니다.

    1.  **OnlyOffice 스크립트 로더 (`ScriptLoader.tsx` 등)**
        -   **변경 후**: `src="http://k13e109.p.ssafy.io/onlyoffice/web-apps/apps/api/documents/api.js"`

    2.  **에디터 패널 (`EditorPanel.tsx`)**
        -   **`documentServerUrl`**: `"http://k13e109.p.ssafy.io/onlyoffice/"`
        -   **`callbackUrl`**: `"http://k13e109.p.ssafy.io/api/onlyoffice/callback"`
        -   **토큰 요청 `fetch` 주소**: `"http://k13e109.p.ssafy.io/api/generate-token"`

    3.  **파일 업로드 컴포넌트 (`DraftingPanel.tsx` 등)**
        -   **업로드 `fetch` 주소**: `"http://k13e109.p.ssafy.io/api/upload"`

---

## 4. 데이터 흐름 (시나리오: 파일 업로드 후 편집)

1.  **사용자**: 브라우저에서 `http://k13e109.p.ssafy.io/`에 접속하여 파일을 업로드합니다.
2.  **프론트엔드**: `http://k13e109.p.ssafy.io/api/upload`로 파일 전송을 요청합니다.
3.  **Nginx**: `/api/` 경로를 감지하여 이 요청을 Java 백엔드(`localhost:8081`)로 전달합니다.
4.  **백엔드**: 파일을 처리하고, Nginx를 통해 접근 가능한 URL(예: `http://k13e109.p.ssafy.io/uploads/uuid.docx`)을 응답합니다.
5.  **프론트엔드**: 받은 파일 URL로 `http://k13e109.p.ssafy.io/api/generate-token`에 JWT 토큰을 요청합니다.
6.  **백엔드**: JWT를 생성하여 프론트엔드에 응답합니다.
7.  **프론트엔드**: `documentServerUrl`을 `http://k13e109.p.ssafy.io/onlyoffice/`로 설정하여 에디터를 초기화합니다.
8.  **OnlyOffice 서버**: `config`의 파일 URL을 통해 Nginx를 거쳐 Java 백엔드로부터 문서를 다운로드합니다.
9.  **사용자**: 문서를 편집하고 저장합니다.
10. **OnlyOffice 서버**: `callbackUrl`(`http://k13e109.p.ssafy.io/api/onlyoffice/callback`)로 저장 결과를 전송합니다.
11. **백엔드**: 콜백을 받아 최신 파일을 저장하고 `{"error": 0}`을 응답합니다.
