 # 🚀 서버 실행 및 폰트 추가 가이드

이 문서는 FastAPI 백엔드와 OnlyOffice Document Server를 연동하여 실행하고, 커스텀 폰트를 추가하는 방법을 안내합니다.

**핵심 원칙: 폰트 경로는 프로젝트 루트의 `onlyoffice-fonts`로 통일합니다.**

---

### 1. 서버 실행 가이드

#### 1.1. 로컬 개발 환경 (개별 실행)

*   **FastAPI 백엔드 실행:**
    1.  `C:\Users\SSAFY\Desktop\1106dev\S13P31E109\BE\onlyoffice` 경로로 이동합니다.
    2.  가상 환경을 활성화하고 의존성을 설치합니다:
        ```bash
        pip install -r requirements.txt
        ```
    3.  FastAPI 애플리케이션을 실행합니다:
        ```bash
        python main.py
        ```

*   **OnlyOffice Document Server 실행 (Docker):**
    OnlyOffice 컨테이너를 실행합니다. **폰트 폴더는 프로젝트 루트에 위치한 `onlyoffice-fonts` 디렉터리**를 사용합니다.

    ```bash
    docker run -i -t -d -p 8080:80 \
      -v "C:/Users/SSAFY/Desktop/1106dev/S13P31E109/onlyoffice-fonts":/usr/share/fonts/local \
      -e JWT_ENABLED=true \
      -e JWT_SECRET=my-secret-key \
      --restart=always onlyoffice/documentserver
    ```
    > **참고**: 컨테이너 내부 마운트 경로는 `/usr/share/fonts/local`을 사용합니다. 이는 OnlyOffice가 폰트를 안정적으로 인식하는 표준 경로 중 하나입니다.

#### 1.2. 통합 개발/배포 환경 (Docker Compose)

이 방법은 FastAPI 백엔드와 OnlyOffice Document Server를 함께 Docker 컨테이너로 실행하고 관리하는 데 권장됩니다.

1.  **폰트 폴더 생성:**
    프로젝트 루트 디렉터리(`C:\Users\SSAFY\Desktop\1106dev\S13P31E109`)에 `onlyoffice-fonts`라는 이름의 폴더를 생성하고, 사용할 폰트 파일(`*.ttf`, `*.otf`)들을 이 안에 넣어둡니다.

2.  **Docker Compose 실행:**
    프로젝트 루트 디렉터리에서 다음 명령어를 실행합니다.
    ```bash
    docker-compose up -d
    ```
    이 명령은 `docker-compose.yml` 파일에 정의된 `fastapi-backend`와 `onlyoffice` 서비스를 빌드하고 백그라운드에서 실행합니다.

---

### 2. 실제 서버 환경에서 폰트 추가 가이드

이 가이드는 `docker-compose.yml`을 사용하여 폰트를 영구적으로 관리하는 방법을 설명합니다.

**1단계: 서버에 폰트 폴더 생성 및 파일 복사**

1.  **서버 접속:** SSH 등으로 실제 배포할 서버(VM)에 접속합니다.
2.  **폰트 폴더 생성:** 폰트를 보관할 전용 디렉터리를 만듭니다.
    ```bash
    # (예시) 프로젝트 루트 경로에 onlyoffice-fonts 폴더를 만듭니다.
    mkdir -p /path/to/redocs-project/onlyoffice-fonts
    ```
3.  **폰트 파일 업로드:** 라이선스가 확보된 `.ttf`, `.otf` 폰트 파일들을 생성한 폴더(`/path/to/redocs-project/onlyoffice-fonts`) 안에 업로드합니다. (SFTP, SCP 등을 이용)

**2단계: `docker-compose.yml` 수정**

`docker-compose.yml` 파일의 `onlyoffice` 서비스에 `volumes` 설정을 추가하여 호스트의 폰트 폴더와 컨테이너의 폰트 폴더를 연결합니다.

```yaml
# docker-compose.yml (일부 발췌)
services:
  onlyoffice:
    # ...
    volumes:
      # 🚨 폰트 볼륨 추가
      - /path/to/redocs-project/onlyoffice-fonts:/usr/share/fonts/local
      # 기존 데이터 볼륨 유지
      - onlyoffice_data:/var/www/onlyoffice/Data
      - onlyoffice_logs:/var/log/onlyoffice
```

**3단계: Docker Compose 재시작**

`docker-compose.yml` 파일이 있는 경로에서 서버의 터미널을 통해 실행 중인 컨테이너를 중지하고 다시 띄웁니다.
```bash
docker-compose down # 기존 컨테이너 중지 및 제거
docker-compose up -d # 새 설정으로 컨테이너 다시 실행
```

**4단계: 폰트 캐시 갱신 (반드시 필요)**

OnlyOffice 서버가 마운트된 새 폰트를 인식하도록 캐시를 갱신해야 합니다.

1.  **컨테이너 ID 확인:**
    ```bash
    docker ps
    ```
2.  **폰트 캐시 갱신 명령어 실행:**
    ```bash
    sudo docker exec [컨테이너ID] documentserver-generate-allfonts.sh
    ```
