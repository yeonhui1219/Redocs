package io.ssafy.p.k13e109.redocs.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Profile;
import software.amazon.awssdk.regions.Region;
import software.amazon.awssdk.services.s3.presigner.S3Presigner;

@Configuration
public class S3Config {

    @Bean
    @Profile("dev")
    public S3Presigner s3PresignerDev(
            @Value("${app.s3.region}") String region,
            @Value("${app.aws.profile:redocs-dev}") String profile) {

        return S3Presigner.builder()
                .region(software.amazon.awssdk.regions.Region.of(region))
                .credentialsProvider(
                        software.amazon.awssdk.auth.credentials.ProfileCredentialsProvider.builder()
                                .profileName(profile)
                                .build()
                )
                .build();
    }

    @Bean
    @Profile("!dev") // prod/test 등
    public S3Presigner s3PresignerProd(@Value("${app.s3.region}") String region) {
        return S3Presigner.builder()
                .region(software.amazon.awssdk.regions.Region.of(region))
                .credentialsProvider(
                        software.amazon.awssdk.auth.credentials.DefaultCredentialsProvider.create()
                ) // EC2/ECS 역할, 컨테이너 롤, IMDS 사용
                .build();
    }
}
