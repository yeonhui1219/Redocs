# 서버 실행 가이드 (통합 아키텍처 기준)

이 문서는 `integration_plan.md`에 정의된 최종 아키텍처를 기준으로 각 서버를 실행하는 방법을 안내합니다.

---

## 1. Redocs 백엔드 (Java) 실행

-   **포트**: `8081`

`BE/redocs` 프로젝트 디렉토리에서 아래 명령어를 실행합니다.
```bash
./gradlew bootRun
```

---

## 2. OnlyOffice Document Server 실행 (Docker Compose)

-   **포트**: `8082`

로컬 개발 환경에서는 `docker-compose.dev.yml` 파일을 사용하여 OnlyOffice 서버를 실행합니다.

1.  **`.env` 파일 확인**
    `BE/onlyoffice/.env` 파일에 `JWT_SECRET` 등 필요한 환경 변수가 올바르게 설정되어 있는지 확인합니다.

2.  **Docker Compose 실행 (로컬)**
    **프로젝트 루트 디렉토리**(`C:\Users\SSAFY\Desktop\1106dev\S13P31E109`)에서 아래 명령어를 실행합니다.

    ```bash
    # 로컬 개발용(-dev) compose 파일을 지정하여 백그라운드에서 실행합니다.
    docker-compose -f .\BE\onlyoffice\docker-compose.dev.yml up -d
    ```

3.  **상태 확인 및 종료**
    ```bash
    # 실행 상태 확인
    docker-compose -f .\BE\onlyoffice\docker-compose.dev.yml ps

    # 실행 중지 및 컨테이너 삭제
    docker-compose -f .\BE\onlyoffice\docker-compose.dev.yml down
    ```

---

## 3. (선택) 폰트 추가 후 캐시 갱신

`BE/onlyoffice/my-fonts` 폴더에 새로운 폰트를 추가한 경우, 실행 중인 OnlyOffice 컨테이너가 이를 인식하도록 폰트 캐시를 갱신해야 합니다.

1.  **컨테이너 이름 확인**
    `docker-compose ... ps` 명령어로 컨테이너의 이름(`redocs-onlyoffice-engine-dev`)을 확인합니다.

2.  **폰트 캐시 갱신 명령어 실행**
    ```bash
    docker exec redocs-onlyoffice-engine-dev documentserver-generate-allfonts.sh
    ```