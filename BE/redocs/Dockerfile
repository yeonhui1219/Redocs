# ---- Builder ----
FROM gradle:8.8-jdk17 AS builder
WORKDIR /app
COPY . .
RUN chmod +x ./gradlew && ./gradlew clean bootJar --no-daemon

# ---- Runtime ----
FROM eclipse-temurin:17-jre
WORKDIR /app
# 환경변수
ENV AWS_PROFILE=redocs-dev \
    AWS_SDK_LOAD_CONFIG=1 \
    AWS_SHARED_CREDENTIALS_FILE=/home/ubuntu/.aws/credentials \
    AWS_CONFIG_FILE=/home/ubuntu/.aws/config
# 🔧 여기 경로를 redocs → (없음) 으로 수정
COPY --from=builder /app/build/libs/*.jar app.jar
EXPOSE 8080
ENTRYPOINT ["sh","-c","java $JAVA_OPTS -jar app.jar --spring.profiles.active=${SPRING_PROFILES_ACTIVE}"]

