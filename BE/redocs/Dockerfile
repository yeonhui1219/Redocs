# ---- Builder 단계 ----
FROM gradle:8.8-jdk17 AS builder
WORKDIR /app

# BE/redocs만 복사 (Docker build 컨텍스트가 BE/ 이므로 경로는 redocs/)
COPY redocs/ .

# gradlew 권한 보장 후 bootJar 빌드
RUN chmod +x ./gradlew \
 && ./gradlew clean bootJar --no-daemon

# ---- Runtime 단계 ----
FROM eclipse-temurin:17-jre
WORKDIR /app

# 생성된 부트 JAR 복사 (bootJar 산출물)
COPY --from=builder /app/build/libs/*.jar app.jar

# Spring Boot 기본 포트
EXPOSE 8080

# Jenkins에서 SPRING_PROFILES_ACTIVE=prod 를 넘기는 설계에 맞춤
ENTRYPOINT ["sh","-c","java $JAVA_OPTS -jar app.jar --spring.profiles.active=${SPRING_PROFILES_ACTIVE}"]
