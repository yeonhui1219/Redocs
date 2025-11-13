# OnlyOffice Document Server - 운영 가이드

## 1. 개요 (Overview)

이 디렉터리는 Redocs 프로젝트를 위한 OnlyOffice Document Server 및 관련 서비스를 실행하기 위한 Docker Compose 설정입니다.

개발(local) 및 운영(production) 환경을 모두 지원하며, Nginx 리버스 프록시를 통해 모든 서비스를 통합하여 관리합니다.

## 2. 파일 및 디렉터리 구조

-   `docker-compose.yml`: 모든 서비스(`frontend`, `backend`, `nginx` 등)의 기본 뼈대를 정의하는 핵심 파일입니다.
-   `docker-compose.override.yml`: 로컬 개발 환경을 위한 덮어쓰기 설정 파일입니다. `docker-compose up` 시 자동으로 병합됩니다.
-   `docker-compose.prod.yml`: 서버 운영 환경을 위한 덮어쓰기 설정 파일입니다. 배포 시 명시적으로 사용해야 합니다.
-   `nginx.conf`: 전체 서비스를 외부로 노출하고 각 서비스로 요청을 분배하는 리버스 프록시 설정 파일입니다.
-   `plugins/`: 커스텀 OnlyOffice 플러그인을 추가하는 디렉터리입니다.
-   `my-fonts/`: 로컬 개발 시 사용할 폰트를 추가하는 디렉터리입니다.
-   `main.py`: 참고용 프로토타입 서버입니다. 실제 서비스에서는 사용되지 않습니다.

## 3. 사전 준비사항 (Prerequisites)

-   **Docker Desktop** 또는 **Docker Engine/CLI** 설치
-   **Docker Compose** 설치 (Docker Desktop에 포함되어 있음)
-   아래 `4. 환경변수 설정`에 따라 `.env` 파일 생성

## 4. 환경변수 설정 (.env)

OnlyOffice의 JWT 토큰 서명을 위해 비밀 키가 필요합니다. 이 디렉터리(`BE/onlyoffice`)에 `.env` 파일을 생성하고 아래 내용을 추가하세요.

```
# .env

# OnlyOffice JWT 토큰 서명을 위한 비밀 키 (충분히 길고 무작위적인 문자열로 교체하세요)
JWT_SECRET=your-super-secret-key-that-is-long-and-random
```

## 5. 서버 실행

#### 🖥️ 로컬 개발 환경

`BE/onlyoffice` 디렉터리에서 아래 명령어를 실행합니다.

```bash
docker-compose up -d
```

-   `docker-compose.yml`과 `docker-compose.override.yml`이 자동으로 병합되어 실행됩니다.
-   OnlyOffice Document Server는 `http://localhost:8082`에서 접근할 수 있습니다.

#### 🚀 서버 운영 환경

서버의 `BE/onlyoffice` 디렉터리에서 아래 명령어를 실행합니다.

```bash
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

-   Nginx가 `80/443` 포트로 모든 요청을 받아 각 서비스로 전달합니다.

## 6. 폰트 및 플러그인 추가

#### 🖋️ 새 폰트 추가

1.  **파일 추가:**
    -   **개발 환경:** `BE/onlyoffice/my-fonts/` 폴더 안에 폰트 파일(`new-font.ttf`)을 복사합니다.
    -   **운영 환경:** 서버의 `/home/ubuntu/redocs/fonts/` 폴더 안에 폰트 파일을 복사합니다.
2.  **서버 재시작:** 위 `5. 서버 실행`의 해당 환경에 맞는 명령어를 다시 실행합니다.

#### 🧩 새 플러그인 추가

1.  **파일 추가:** `BE/onlyoffice/plugins/` 폴더 안에 플러그인 폴더(`new-plugin-folder`)를 통째로 복사/생성합니다.
2.  **서버 재시작:** 위 `5. 서버 실행`의 해당 환경에 맞는 명령어를 다시 실행합니다.

## 7. 문제 해결 (Troubleshooting)

만약 폰트나 플러그인을 추가한 후 `docker-compose up -d` 명령어로 재시작했는데도 변경 사항이 보이지 않는다면, Docker의 캐시 문제일 수 있습니다.

이때는 아래 명령어로 **"완전 재시작"**을 해주면 100% 적용됩니다.

1.  **컨테이너 완전 종료:**
    ```bash
    docker-compose down
    ```
2.  **컨테이너 새로 시작:**
    ```bash
    # 개발 환경
    docker-compose up -d

    # 운영 환경 (필요 시 -f 플래그 추가)
    # docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d
    ```
