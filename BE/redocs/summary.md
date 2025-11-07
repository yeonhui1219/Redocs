# BE/redocs 서비스 분석 요약

이 문서는 `BE/redocs` Spring Boot 애플리케이션의 기능, 구조, 설정 및 실행 방법을 요약합니다.

## 1. 핵심 기능

이 서비스의 주요 목적은 **HWP(한글) 파일을 처리하고, 그 기록을 데이터베이스에 저장하며, AWS S3와 연동하여 파일을 관리**하는 것입니다.

-   **HWP 파일 처리**: 로컬 경로에 있는 HWP 파일을 읽어 내용을 수정한 뒤 새로운 파일로 저장하는 기능을 제공합니다. (`HwpServiceImpl.createHwp`)
-   **HWP 처리 기록(Log) 관리**: HWP 파일 처리 기록(제목, S3 URL 등)을 데이터베이스에 저장하고 조회하는 API를 제공합니다. (`HwpController`)
-   **AWS S3 연동**: S3 버킷에 저장된 파일에 접근할 수 있는 임시 URL(Presigned URL)을 생성하는 기능이 구현되어 있습니다. 이를 통해 클라이언트가 직접 S3 파일에 안전하게 접근할 수 있습니다.

## 2. 시스템 아키텍처 및 기술 스택

-   **언어/프레임워크**: `Java 17`, `Spring Boot 3.5.7`
-   **데이터베이스**: `Spring Data JPA`를 사용하며, 개발 환경에서는 인메모리 DB인 `H2`를 사용합니다.
-   **파일 처리**: `kr.dogfoot:hwplib` 라이브러리를 사용하여 HWP 파일을 직접 파싱하고 수정합니다.
-   **클라우드 연동**: `AWS SDK for Java`를 통해 **Amazon S3**와 연동합니다.
-   **API**: Spring Web을 사용하여 RESTful API를 제공합니다.

## 3. 주요 API 엔드포인트

모든 API는 `/hwp` 경로 하위에 있습니다.

-   `POST /hwp`: HWP 파일을 생성(수정 후 저장)합니다.
    -   **요청 본문**: `{"filePath": "원본경로", "newFilePath": "저장경로"}`
-   `POST /hwp/log`: HWP 파일 처리 기록을 DB에 저장합니다.
    -   **요청 본문**: `{"title": "문서제목", "s3Url": "s3-url"}`
-   `GET /hwp/log`: 저장된 HWP 처리 기록을 조회합니다.

## 4. 주요 설정 (`application.yml`)

-   **프로필**: 기본 활성 프로필은 `dev` 입니다.
-   **S3 설정 (`app.s3`)**:
    -   `bucket`: `e109-redocs`
    -   `region`: `ap-northeast-2` (서울 리전)
    -   `presign-exp-seconds`: Presigned URL의 만료 시간 (900초 = 15분)
-   **파일 업로드 제한**:
    -   최대 파일 크기: 50MB
    -   총 업로드 용량: 1GB
-   **AWS 프로필**: `redocs-dev` 라는 이름의 AWS 자격 증명 프로필을 사용합니다.

## 5. 실행 환경 및 포트 정보

이 애플리케이션은 로컬 개발 환경과 Docker 컨테이너 환경, 두 가지 방식으로 실행될 수 있습니다.

### 로컬 개발 환경

-   **실행 방법**: IDE(IntelliJ 등)에서 `RedocsApplication.java`를 직접 실행하거나, 터미널에서 `./gradlew bootRun` 명령을 사용합니다.
-   **동작 방식**: Spring Boot에 내장된 웹 서버(기본적으로 Tomcat)가 애플리케이션을 실행합니다.
-   **포트 번호**: `application.yml`에 `server.port`가 별도로 지정되어 있지 않으므로, Spring Boot의 기본 포트인 **8080**번을 사용합니다.
-   **데이터베이스**: 개발(`dev`) 프로필에서는 별도의 설치가 필요 없는 인메모리 데이터베이스 **H2**를 사용합니다. 서버가 재시작될 때마다 데이터는 초기화됩니다.

### Docker 배포 환경

-   **실행 방법**: `Dockerfile`을 기반으로 생성된 Docker 컨테이너에서 `java -jar app.jar` 명령으로 실행됩니다.
-   **내부 포트**: 컨테이너 **내부에서** 애플리케이션은 로컬 환경과 동일하게 **8080**번 포트로 실행됩니다. (`Dockerfile`의 `EXPOSE 8080`)
-   **외부 포트 매핑**: `docker run -p 8080:8080 ...` 명령을 통해 컨테이너를 실행할 때, 호스트(서버)의 **8080**번 포트와 컨테이너의 **8080**번 포트를 연결합니다. 이 설정을 통해 외부에서 서버의 `8080` 포트로 들어온 요청이 컨테이너 안의 애플리케이션에 전달됩니다.
-   **프로필 변경**: `-e SPRING_PROFILES_ACTIVE=prod` 와 같은 환경 변수를 전달하여, `prod` 프로필(`application-prod.yml`)을 사용하도록 설정할 수 있습니다. 운영 환경에서는 H2 대신 실제 데이터베이스(예: PostgreSQL, MySQL)를 사용하도록 설정될 것입니다.
