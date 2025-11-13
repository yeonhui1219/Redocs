OnlyOffice 연동 체크리스트
이 체크리스트는 Redocs 프로젝트에 OnlyOffice를 연동하기 위한 필수 단계들을 요약합니다. Nginx 리버스 프록시 설정, Docker Compose 수정, Nginx 라우팅, 그리고 애플리케이션 코드 수정에 중점을 둡니다.

1. 리버스 프록시 서버 (Nginx) 설정
[ ] docker-compose.yml에 Nginx 서비스 추가:

[ ] Nginx가 호스트의 80 (HTTP) 및 443 (HTTPS) 포트를 사용하도록 설정.

[ ] SSL 인증서 (fullchain.pem, privkey.pem)를 Nginx 컨테이너 내부로 마운트.

[ ] Nginx 설정 파일 (nginx.conf)을 컨테이너 내부로 마운트.

2. Docker Compose 파일 (docker-compose.yml) 수정
[ ] Nginx를 제외한 모든 서비스의 ports: 설정 제거:

[ ] frontend

[ ] backend

[ ] ai

[ ] onlyoffice

[ ] jenkins

[ ] Nginx 서비스가 다음과 같이 설정되었는지 확인:

YAML

services:
  # ... (frontend, backend, ai, onlyoffice, jenkins - 'ports:' 설정 없음) ...

  nginx:
    image: nginx:latest
    ports:
      - "80:80"       # HTTP -> HTTPS 리디렉션용
      - "443:443"     # HTTPS 트래픽 처리
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf # Nginx 설정 파일
      - /etc/letsencrypt/live/redocs.co.kr/fullchain.pem:/etc/ssl/fullchain.pem # SSL 인증서
      - /etc/letsencrypt/live/redocs.co.kr/privkey.pem:/etc/ssl/privkey.pem   # SSL 키
    networks:
      - redocs-net
    depends_on: # FE, BE 등이 먼저 실행되도록 보장
      - frontend
      - backend
      - ai
      - onlyoffice
      - jenkins

# ... (networks, volumes 정의) ...
3. Nginx 라우팅 설정 (nginx.conf)
[ ] HTTP (80)를 HTTPS (443)로 리디렉션 설정.

[ ] SSL 설정 (마운트된 인증서 경로 지정).

[ ] server_name에 redocs.co.kr와 k13e109.p.ssafy.io 둘 다 명시.

[ ] 경로 기반 라우팅 (Location) 설정:

[ ] / (기본 경로) -> frontend (http://frontend:80)

[ ] /api/be/ -> backend (http://backend:8081)

[ ] /api/ai/ -> ai (http://ai:8000)

[ ] /onlyoffice/ -> OnlyOffice (http://onlyoffice:80)

[ ] /jenkins/ -> Jenkins (http://jenkins:8080)

[ ] (중요) 통신 시 Docker 내부 서비스 이름 사용 (예: http://backend:8081).

4. 애플리케이션 코드 (환경 변수) 수정
FE (React/Next.js)
[ ] .env.production 수정:

[ ] REACT_APP_API_BASE_URL=https://redocs.co.kr/api/be

[ ] REACT_APP_AI_BASE_URL=https://redocs.co.kr/api/ai

[ ] OnlyOffice 스크립트 로드 주소: https://redocs.co.kr/onlyoffice/web-apps/apps/api/documents/api.js

BE (FastAPI)
[ ] CORS 설정 수정:

[ ] origins 목록에 https://redocs.co.kr 추가.

[ ] origins 목록에 https://k13e109.p.ssafy.io 추가.

[ ] OnlyOffice 콜백 URL 수정:

[ ] 공개된 BE 주소로 업데이트 (예: https://redocs.co.kr/api/be/onlyoffice-callback).

5. Frontend OnlyOffice Integration
[x] `FE/src/components/EditorPanel.tsx` 수정:
    [x] 백엔드 API (`/api/onlyoffice/result`)로부터 문서 설정(docKey, s3Url, token)을 직접 받아오도록 로직 변경.
    [x] 편집기 모드를 'edit'으로 설정.
    [x] `callbackUrl` 설정 제거.
    [x] `documentServerUrl`을 `https://redocs.co.kr:8082`로 설정.

6. Frontend JobId and Draft Management
[x] `FE/src/store/draftStore.ts` 수정:
    [x] `jobId` 상태 추가.
    [x] `jobId`만 업데이트하는 `setJobId` 액션 추가.
    [x] 초안 내용은 유지하되 새로운 작업을 시작할 수 있도록 `startNewDraftSession` 액션 추가.
[x] `FE/src/app/review/page.tsx` 생성 및 수정:
    [x] 페이지 로드 시 항상 새로운 `jobId`를 백엔드 API (`/api/jobs/new`)로부터 발급받도록 구현.
    [x] 발급받은 `jobId`를 스토어에 업데이트하여, 기존에 작성하던 `title`이나 `draft` 내용은 유지되도록 구현 (초안 복제/포크 모델).

7. Docker Compose 파일 리팩토링
[x] `BE/onlyoffice/docker-compose.yml` 수정:
    [x] 모든 서비스의 기본 정의를 포함하는 베이스 파일로 재구성.
    [x] 환경별 설정(예: Nginx SSL 볼륨, OnlyOffice 포트 노출) 제거.
[x] `BE/onlyoffice/docker-compose.override.yml` 생성:
    [x] 개발 환경 전용 오버라이드 파일 생성.
    [x] OnlyOffice 서비스에 `8082:80` 포트 매핑 및 로컬 폰트 볼륨 마운트 추가.
    [x] `env_file`을 통해 `.env` 파일 사용 설정.
[x] `BE/onlyoffice/docker-compose.prod.yml` 수정:
    [x] 프로덕션 환경 전용 오버라이드 파일로 재구성.
    [x] Nginx 서비스의 포트 매핑 및 SSL 인증서 볼륨 마운트 추가.
    [x] OnlyOffice 서비스의 프로덕션 전용 볼륨 경로 설정.
[x] `BE/onlyoffice/docker-compose.dev.yml` 삭제:
    [x] `docker-compose.override.yml`로 대체됨에 따라 기존 개발용 파일 삭제.
[x] `BE/onlyoffice/8081` 디렉토리 삭제:
    [x] 이전 OnlyOffice 연동 워크플로우 관련 코드 (FastAPI 서버) 삭제.