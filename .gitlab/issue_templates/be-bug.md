/label ~BE ~bug 
/assign @kimxminsu @rksvkrl

## 🗂️ 백엔드 버그 종류
**발생한 백엔드 버그의 종류를 선택하세요:**

- [ ] 🔌 **API 엔드포인트** - REST API 응답 오류, 파라미터 검증 실패
- [ ] 🗄️ **데이터베이스** - JPA/MyBatis 쿼리 오류, 트랜잭션 처리 문제
- [ ] 🔐 **인증/인가** - Spring Security, JWT 토큰 검증, 권한 처리 오류
- [ ] 💼 **비즈니스 로직** - Service 계층 로직 오류, 데이터 가공 문제
- [ ] 📨 **메시징** - Kafka/RabbitMQ 메시지 발행/구독 오류
- [ ] 📧 **외부 연동** - 외부 API 호출, 이메일/SMS 발송 실패
- [ ] ⚡ **성능** - 응답 지연, 메모리 누수, N+1 쿼리 문제
- [ ] 🔄 **배치/스케줄러** - @Scheduled, Quartz 작업 실행 오류
- [ ] 🛡️ **보안** - SQL Injection, 취약점, 민감 데이터 노출
- [ ] 🧪 **테스트** - JUnit, MockMvc 테스트 실패

## 🖥️ 실행 환경
**버그가 발생한 실행 환경을 선택해주세요:**

- [ ] ☁️ **EC2 배포 환경** - 프로덕션/스테이징 서버
- [ ] 💻 **로컬 개발 환경** - IntelliJ/Eclipse 직접 실행
- [ ] 🐳 **로컬 Docker 환경** - docker-compose up 실행

**환경 상세 정보:**
```
=== 실행 환경 세부 정보 ===
환경 유형: [EC2 / 로컬 / 로컬 Docker]
서버 URL: http://localhost:8080 또는 https://api.example.com
Java 버전: 17.0.9
Spring Boot 버전: 3.2.0
빌드 도구: Gradle 8.5 / Maven 3.9.5

[EC2 배포 환경인 경우]
- EC2 인스턴스 ID: i-1234567890abcdef0
- 배포 브랜치: main / develop
- 배포 시각: 2025-10-28 10:30 KST
- 실행 프로파일: prod / staging
- JVM 옵션: -Xms2g -Xmx4g

[로컬 Docker 환경인 경우]
- Docker 버전: 24.0.6
- docker-compose 버전: 2.21.0
- 컨테이너 이름: backend-app
- 포트 매핑: 8080:8080
- 연결된 DB 컨테이너: mysql:8.0
```

## 🔗 재현 환경 링크
**문제를 재현할 수 있는 환경이 있다면 첨부해주세요.**

- API 문서: https://api-dev.example.com/swagger-ui.html
- 테스트 서버: https://api-dev.example.com

## 🔁 재현 단계
**버그가 발생한 상황을 단계별로 상세히 작성해주세요.**

```
예시:
1. POST /api/v1/users 엔드포인트로 회원가입 요청
2. Request Body: {"email": "test@example.com", "password": "1234"}
3. 응답으로 500 Internal Server Error 반환
4. 로그에서 NullPointerException 발생 확인
```

## ✅ 기대한 동작
**정상적으로 동작했을 때 기대하는 결과를 작성해주세요.**

```
예: 201 Created 응답과 함께 생성된 사용자 정보 반환
{
  "id": 1,
  "email": "test@example.com",
  "createdAt": "2025-10-28T12:00:00"
}
```

## ❌ 실제 동작
**버그 발생 시 실제로 나타난 현상을 작성해주세요.**

```
예: 500 Internal Server Error 반환
{
  "timestamp": "2025-10-28T12:00:00",
  "status": 500,
  "error": "Internal Server Error",
  "message": "Cannot invoke method on null object"
}
```

## 📝 애플리케이션 로그
**애플리케이션 로그 및 스택 트레이스를 첨부해주세요:**

```
[ERROR]
```

**도커 로그 추출 명령어:**
`docker logs backend-app`

**로컬 로그 파일 경로:**
`logs/application.log` 또는 `logs/spring.log`

## 🔍 추가 정보
**버그 해결에 도움이 될 만한 추가 정보를 작성해주세요.**

- 데이터베이스 상태:
- 관련 API 호출 이력:
- 최근 코드 변경 사항:
- 특정 데이터로만 재현되는 경우 해당 데이터:
