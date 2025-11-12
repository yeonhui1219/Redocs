package io.ssafy.p.k13e109.redocs.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import software.amazon.awssdk.auth.credentials.AwsCredentialsProvider;
import software.amazon.awssdk.auth.credentials.ProfileCredentialsProvider;
import software.amazon.awssdk.regions.Region;
import software.amazon.awssdk.services.s3.S3Client;
import software.amazon.awssdk.services.s3.presigner.S3Presigner;

@Configuration
public class S3Config {

    @Value("${app.s3.region:ap-northeast-2}")
    private String region;

    /** 사용할 로컬 프로파일 이름 (미설정 시 'default') */
    @Value("${app.aws.profile:default}")
    private String profile;

    private AwsCredentialsProvider credentialsProvider() {
        // ✅ 무조건 로컬 프로파일만 사용 (IMDS/IAM Role 미사용)
        return ProfileCredentialsProvider.builder()
                .profileName(profile)
                .build();
    }

    @Bean
    public S3Presigner s3Presigner() {
        return S3Presigner.builder()
                .region(Region.of(region))
                .credentialsProvider(credentialsProvider())
                .build();
    }

    @Bean
    public S3Client s3Client() {
        return S3Client.builder()
                .region(Region.of(region))
                .credentialsProvider(credentialsProvider())
                .build();
    }
}
