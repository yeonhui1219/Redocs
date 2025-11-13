OnlyOffice 연동 체크리스트
이 체크리스트는 Redocs 프로젝트에 OnlyOffice를 연동하기 위한 필수 단계들을 요약합니다. Nginx를 사용하지 않고 각 서비스의 포트를 직접 노출하는 방식으로 변경되었습니다.

1. Docker Compose 파일 (docker-compose.yml) 수정
[ ] `BE/onlyoffice/docker-compose.yml` 파일에 다음 서비스들의 포트가 직접 노출되도록 설정되었는지 확인:
    [ ] `onlyoffice`: `8082:80`
    [ ] `jenkins`: `8080:8080`
    (다른 서비스들도 필요에 따라 포트를 직접 노출해야 할 수 있습니다.)

2. 애플리케이션 코드 (환경 변수) 수정
FE (React/Next.js)
[ ] .env.production 수정:
    [ ] `REACT_APP_API_BASE_URL`: 백엔드 서비스의 직접 접근 주소 (예: `http://<백엔드_서버_IP>:8081`)
    [ ] `REACT_APP_AI_BASE_URL`: AI 서비스의 직접 접근 주소 (예: `http://<AI_서버_IP>:8000`)
    [ ] OnlyOffice 스크립트 로드 주소: OnlyOffice 서비스의 직접 접근 주소 (예: `http://<OnlyOffice_서버_IP>:8082/web-apps/apps/api/documents/api.js`)

BE (FastAPI)
[ ] CORS 설정 수정:
    [ ] `origins` 목록에 프론트엔드 서비스의 직접 접근 주소 추가 (예: `http://<프론트엔드_서버_IP>:80`)
[ ] OnlyOffice 콜백 URL 수정:
    [ ] 공개된 BE 주소로 업데이트 (예: `http://<백엔드_서버_IP>:8081/api/be/onlyoffice-callback`).

3. Frontend OnlyOffice Integration
[x] `FE/src/components/EditorPanel.tsx` 수정:
    [x] 기존 `fetch` 방식 대신, **SSE(Server-Sent Events)** 구독 방식으로 변경.
    [x] `FE/src/utils/onlyofficeStream.ts`의 `subscribeToOnlyOfficeStream` 함수를 사용하여 백엔드 `/api/onlyoffice/stream` 엔드포인트에 연결.
    [x] `onlyoffice_ready` 이벤트를 수신하여 문서 설정(docKey, s3Url, token)을 비동기적으로 받아오도록 로직 수정.
    [x] 편집기 모드를 'edit'으로 설정.
    [x] `documentServerUrl`을 `http://<OnlyOffice_서버_IP>:8082`로 설정. (로컬 개발 시 `http://localhost:8082`)

4. Frontend JobId and Draft Management
[x] `FE/src/store/draftStore.ts` 수정:
    [x] `jobId` 상태 추가.
    [x] `jobId`만 업데이트하는 `setJobId` 액션 추가.
    [x] 초안 내용은 유지하되 새로운 작업을 시작할 수 있도록 `startNewDraftSession` 액션 추가.
[x] `FE/src/app/review/page.tsx` 생성 및 수정:
    [x] 페이지 로드 시 항상 새로운 `jobId`를 백엔드 API (`/api/jobs/new`)로부터 발급받도록 구현.
    [x] 발급받은 `jobId`를 스토어에 업데이트하여, 기존에 작성하던 `title`이나 `draft` 내용은 유지되도록 구현 (초안 복제/포크 모델).

5. Docker Compose 파일 리팩토링
[x] `BE/onlyoffice/Dockerfile` 생성:
    [x] `onlyoffice/documentserver` 이미지를 기반으로 커스텀 폰트와 플러그인을 포함하는 새로운 Docker 이미지를 정의합니다.
[x] `BE/onlyoffice/docker-compose.yml` 수정:
    [x] `onlyoffice` 서비스가 `image` 대신 `build: .` 설정을 사용하도록 변경하여, `Dockerfile`로부터 이미지를 직접 빌드하도록 수정.
    [x] 플러그인 관련 볼륨 마운트 제거.
[x] `BE/onlyoffice/docker-compose.override.yml` 수정:
    [x] 개발 환경 전용 오버라이드 파일.
    [x] 폰트 관련 볼륨 마운트 제거.
    [x] `env_file`을 통해 `.env` 파일 사용 설정.
[x] `BE/onlyoffice/docker-compose.prod.yml` 수정:
    [x] 프로덕션 환경 전용 오버라이드 파일로 재구성.
    [x] Nginx 서비스 관련 설정 제거.
    [x] OnlyOffice 서비스의 프로덕션 전용 볼륨 경로 설정.
[x] `BE/onlyoffice/docker-compose.dev.yml` 삭제:
    [x] `docker-compose.override.yml`로 대체됨에 따라 기존 개발용 파일 삭제.
[x] `BE/onlyoffice/8081` 디렉토리 삭제:
    [x] 이전 OnlyOffice 연동 워크플로우 관련 코드 (FastAPI 서버) 삭제.

6. 운영 가이드 (Operation Guide)
이 섹션은 `BE/onlyoffice` 폴더의 Dockerfile 및 Docker Compose 설정을 바탕으로 서버를 실행하고, 폰트 및 플러그인을 관리하는 방법을 요약합니다.

[ ] **서버 실행**
    - **로컬 개발 환경:**
        - `BE/onlyoffice` 디렉터리에서 `docker-compose up -d` 명령을 실행합니다.
        - 최초 실행 시 또는 `Dockerfile` 변경 시, Docker는 `onlyoffice` 이미지를 빌드합니다. 이 과정은 몇 분 정도 소요될 수 있습니다.
        - 빌드가 완료되면 컨테이너가 시작되고, OnlyOffice Document Server는 `http://localhost:8082`에서 접근할 수 있습니다.
    - **서버 운영 환경:**
        - 서버의 `BE/onlyoffice` 디렉터리에서 `docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d` 명령을 실행합니다.
        - 마찬가지로 최초 실행 시 이미지를 빌드합니다.

[ ] **폰트 및 플러그인 추가/수정 방법**
    이제 폰트와 플러그인은 Docker 이미지에 포함되므로, 추가/수정 시 이미지를 다시 빌드해야 합니다.

    1. **파일 추가/수정:**
        - **폰트:** `BE/onlyoffice/my-fonts` 디렉터리에 폰트 파일(.ttf, .otf)을 추가하거나 수정합니다.
        - **플러그인:** `BE/onlyoffice/plugins` 디렉터리 내에 플러그인 파일을 추가하거나 수정합니다.

    2. **이미지 다시 빌드:**
        - 터미널에서 `BE/onlyoffice` 디렉터리로 이동한 후, 다음 명령어를 실행하여 `onlyoffice` 서비스의 이미지만 다시 빌드합니다.
        ```bash
        docker-compose build onlyoffice
        ```

    3. **컨테이너 재시작:**
        - 새로운 이미지로 컨테이너를 다시 시작합니다.
        ```bash
        docker-compose up -d
        ```

[ ] **참고 파일 (`main.py`)**
    - `BE/onlyoffice/main.py` 파일은 실제 서비스에 포함되지 않는 **프로토타입/참고용** 파일입니다.
    - 백엔드에서 OnlyOffice 연동 로직(JWT 토큰 생성 등)을 구현할 때 참고할 수 있습니다.

## 🚨 (중요) "변경 사항이 적용되지 않을 경우"
만약 위 절차대로 진행했는데도 폰트나 플러그인이 보이지 않는다면, Docker 캐시 문제일 수 있습니다.

이때는 `--build` 플래그를 사용하여 컨테이너를 시작하면 강제로 이미지를 다시 빌드하여 적용할 수 있습니다.

```bash
# 컨테이너를 시작하면서 강제로 'onlyoffice' 이미지를 다시 빌드합니다.
docker-compose up -d --build onlyoffice
```
또는, 아래와 같이 모든 컨테이너를 내리고 다시 올리는 "완전 재시작"을 시도할 수 있습니다.

```bash
# 모든 컨테이너를 중지하고 삭제
docker-compose down

# 컨테이너를 새로 시작 (필요 시 이미지를 다시 빌드)

docker-compose up -d

```



7. FE Code Refactoring and Bug Fixes

[x] `FE/src/components/CorrectionPanel.tsx` 수정:

    [x] "초안 재작성" 버튼의 `onClick` 핸들러를 `/review`로 네비게이션하도록 변경.

[x] Build Error Fixes:

    [x] `FE/src/utils/onlyofficeStream.ts`: `OnlyOfficeReadyData` 인터페이스의 `title` 속성을 선택적으로 변경.

    [x] `FE/src/store/draftStore.ts`: 중복된 `setJobId` 정의 제거.

    [x] `FE/src/components/style-check/StyleCheckForm.tsx`: `StyleCheckFormProps`의 올바른 속성을 사용하도록 버그 수정.

[x] Dummy Data Removal:

    [x] `FE/src/app/edit/[jobId]/page.tsx`: 더미 데이터 로직 제거.
