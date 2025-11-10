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
    public S3Presigner s3Presigner(
            @Value("${app.s3.region}") String region,
            @Value("${app.aws.profile:redocs-dev}") String profile // 기본 redocs-dev
    ) {
        return S3Presigner.builder()
                .region(Region.of(region))
                .credentialsProvider(
                        software.amazon.awssdk.auth.credentials
                                .ProfileCredentialsProvider.create(profile)
                )
                .build();
    }
}
