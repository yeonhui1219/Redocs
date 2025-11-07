# BE/onlyoffice 서비스 분석 요약

이 문서는 `BE/onlyoffice` 디렉토리에 포함된 FastAPI 애플리케이션의 기능, 구조 및 동작 방식을 요약합니다.

## 핵심 기능

1.  **AI 기반 문서 생성**:
    *   클라이언트로부터 텍스트 입력을 받아 AI 서비스에 전달하여 `.docx` 문서를 생성하는 것을 목표로 합니다.
    *   현재는 실제 AI 모델 대신 더미 데이터를 반환하는 `call_my_ai_model` 함수가 플레이스홀더로 구현되어 있습니다.

2.  **OnlyOffice 연동**:
    *   생성된 문서를 OnlyOffice Document Server에서 즉시 열고 편집할 수 있도록 필요한 설정(`config`)을 생성합니다.
    *   이 설정에는 문서의 URL, 고유 키, 제목 등의 정보가 포함됩니다.

3.  **보안 및 인증**:
    *   **API 보호**: `/generate-and-view` 엔드포인트는 `X-Mvp-Pin`이라는 HTTP 헤더를 통해 간단한 PIN 기반 인증을 거칩니다.
    *   **OnlyOffice 통신**: FastAPI 백엔드와 OnlyOffice 서버 간의 통신은 JWT(JSON Web Token)로 보호됩니다. 백엔드는 5분 동안 유효한 일회용 토큰을 생성하며, OnlyOffice 서버는 공유된 `JWT_SECRET`을 사용해 이 토큰을 검증합니다.

## 시스템 아키텍처 및 요청 흐름

전체 시스템은 `docker-compose.yml`을 통해 두 개의 컨테이너로 실행됩니다.

*   `fastapi-backend`: 본 애플리케이션 (포트 `8001`)
*   `onlyoffice`: OnlyOffice Document Server (포트 `8082`)

### 요청 처리 순서

1.  **클라이언트 요청**:
    *   클라이언트(주로 프론트엔드)가 `text`가 포함된 JSON 본문과 `X-Mvp-Pin` 헤더를 `POST /generate-and-view` 엔드포인트로 전송합니다.

2.  **FastAPI 서버 처리**:
    *   서버는 `X-Mvp-Pin`을 검증하여 요청을 인가합니다.
    *   AI 모델을 호출하여 `.docx` 파일 데이터를 받습니다.
    *   받아온 데이터를 `uploads/` 디렉토리에 `uuid.uuid4().docx` 형태의 고유한 파일명으로 저장합니다.
    *   OnlyOffice 편집기에 필요한 설정 객체를 생성합니다. 이 객체에는 방금 저장한 파일에 접근할 수 있는 공개 URL(`BACKEND_PUBLIC_URL/uploads/...`)이 포함됩니다.
    *   이 설정 객체를 페이로드로 하는 JWT를 생성합니다.
    *   생성된 JWT(`token`)와 설정 객체(`config`)를 클라이언트에 반환합니다.

3.  **클라이언트 OnlyOffice 초기화**:
    *   클라이언트는 서버로부터 받은 `token`과 `config`를 사용하여 프론트엔드에서 OnlyOffice 에디터를 초기화합니다.
    *   OnlyOffice 에디터는 `config`에 명시된 문서 URL을 통해 FastAPI 서버로부터 문서를 로드하여 사용자에게 보여줍니다.

## 주요 설정 및 환경 변수

설정은 주로 `.env` 파일을 통해 관리되며, `docker-compose.yml`을 통해 컨테이너에 주입됩니다.

*   `JWT_SECRET`: FastAPI와 OnlyOffice 서버 간에 공유되는 JWT 비밀 키입니다.
*   `MVP_PIN`: API 접근을 위한 PIN 번호입니다.
*   `BACKEND_PUBLIC_URL`: 외부에서 FastAPI 서버에 접근할 수 있는 주소입니다. OnlyOffice가 문서를 다운로드할 때 사용됩니다.
*   `ONLYOFFICE_SERVER_URL`: OnlyOffice Document Server의 주소입니다.
*   `ALLOWED_ORIGINS`: CORS(Cross-Origin Resource Sharing)를 허용할 출처 목록입니다.

## 로컬 환경 테스트

로컬에서 프론트엔드와 함께 서비스를 테스트하는 방법입니다.

### 1. `.env` 파일 설정

먼저 `BE/onlyoffice/.env` 파일의 내용을 로컬 환경에 맞게 수정해야 합니다.

*   `JWT_SECRET`: 원하는 시크릿 키로 변경합니다. (예: `my-local-secret`)
*   `MVP_PIN`: API 테스트에 사용할 PIN을 설정합니다. (예: `123456`)
*   `BACKEND_PUBLIC_URL`: **가장 중요합니다.** `localhost`가 아닌, 현재 컴퓨터의 실제 로컬 IP 주소로 설정해야 합니다. OnlyOffice Docker 컨테이너가 FastAPI 서버에 접근할 때 이 주소를 사용하기 때문입니다.
    *   Windows: `ipconfig`
    *   macOS/Linux: `ifconfig` 또는 `ip addr`
    *   예시: `BACKEND_PUBLIC_URL=http://192.168.0.10:8001`
*   `ALLOWED_ORIGINS`: 프론트엔드 개발 서버의 주소를 입력합니다. (기본값: `http://localhost:3000`)

### 2. OnlyOffice 서버 실행

OnlyOffice는 Docker를 통해 실행하는 것이 가장 편리합니다. `docker-compose.yml`이 이미 설정되어 있으므로, 아래 명령어로 OnlyOffice만 실행할 수 있습니다.

```bash
# /BE/onlyoffice 디렉토리에서 실행
docker-compose up -d onlyoffice
```

### 3. FastAPI 백엔드 실행

FastAPI 서버는 Python 가상 환경에서 직접 실행하여 실시간 코드 변경을 반영하는 것이 편리합니다.

```bash
# /BE/onlyoffice 디렉토리 기준

# 1. 가상환경 생성 및 활성화
python -m venv venv
source venv/bin/activate  # macOS/Linux
# venv\Scripts\activate  # Windows

# 2. 의존성 설치
pip install -r requirements.txt

# 3. 서버 실행
uvicorn main:app --reload --port 8001
```

이제 `http://localhost:8001`에서 FastAPI 서버가, `http://localhost:8080`에서 OnlyOffice 서버가 실행됩니다. 프론트엔드에서 API를 호출하여 전체 흐름을 테스트할 수 있습니다.

## 서버 배포 (Docker)

프로덕션 환경에서는 `docker-compose`를 사용하여 `fastapi-backend`와 `onlyoffice`를 함께 배포하는 것을 권장합니다.

### 1. `.env` 파일 설정

로컬 테스트와 마찬가지로, 배포 환경에 맞게 `.env` 파일의 변수들을 설정해야 합니다.

*   `BACKEND_PUBLIC_URL`: 서버의 공개 도메인 또는 IP 주소로 설정합니다. (예: `https://api.your-domain.com`)
*   `ALLOWED_ORIGINS`: 실제 서비스될 프론트엔드의 도메인을 입력합니다. (예: `https://www.your-domain.com`)
*   `JWT_SECRET`, `MVP_PIN`: 보안을 위해 강력하고 예측 불가능한 값으로 변경합니다.

### 2. Docker Compose 실행

아래 명령어로 모든 서비스를 빌드하고 백그라운드에서 실행합니다.

```bash
# /BE/onlyoffice 디렉토리에서 실행
docker-compose up -d --build
```

`--build` 옵션은 Dockerfile의 내용이 변경되었을 때 이미지를 새로 빌드하도록 보장합니다.

### 3. 상태 확인 및 로그

서비스가 정상적으로 실행되고 있는지 확인하고, 로그를 모니터링할 수 있습니다.

```bash
# 실행 중인 컨테이너 상태 확인
docker-compose ps

# FastAPI 백엔드 로그 실시간 확인
docker-compose logs -f fastapi-backend
```
