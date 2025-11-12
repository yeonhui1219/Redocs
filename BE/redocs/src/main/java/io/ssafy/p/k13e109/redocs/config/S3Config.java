package io.ssafy.p.k13e109.redocs.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import software.amazon.awssdk.auth.credentials.AwsCredentialsProvider;
import software.amazon.awssdk.auth.credentials.AwsCredentialsProviderChain;
import software.amazon.awssdk.auth.credentials.EnvironmentVariableCredentialsProvider;
import software.amazon.awssdk.auth.credentials.ProfileCredentialsProvider;
import software.amazon.awssdk.auth.credentials.SystemPropertyCredentialsProvider;
import software.amazon.awssdk.regions.Region;
import software.amazon.awssdk.services.s3.S3Client;
import software.amazon.awssdk.services.s3.presigner.S3Presigner;
import software.amazon.awssdk.services.sqs.SqsClient;

@Configuration
public class S3Config {

    @Value("${app.s3.region:ap-northeast-2}")
    private String region;

    @Value("${app.aws.profile:redocs-dev}")
    private String profile;

    @Bean
    AwsCredentialsProvider awsCredentialsProvider() {
        // IAM Role/IMDS 비활성 (의도 유지)
        System.setProperty("aws.ec2MetadataDisabled", "true");

        // ✅ ENV → System props → Profile 순으로 시도
        return AwsCredentialsProviderChain.of(
                EnvironmentVariableCredentialsProvider.create(),                 // AWS_ACCESS_KEY_ID/SECRET...
                SystemPropertyCredentialsProvider.create(),                      // -Daws.accessKeyId=...
                ProfileCredentialsProvider.builder().profileName(profile).build()// ~/.aws/credentials
        );
    }

    @Bean
    public S3Presigner s3Presigner(AwsCredentialsProvider creds) {
        return S3Presigner.builder()
                .region(Region.of(region))
                .credentialsProvider(creds)
                .build();
    }

    @Bean
    public S3Client s3Client(AwsCredentialsProvider creds) {
        return S3Client.builder()
                .region(Region.of(region))
                .credentialsProvider(creds)
                .build();
    }

    @Bean
    public SqsClient sqsClient(AwsCredentialsProvider creds) {
        return SqsClient.builder()
                .region(Region.of(region))
                .credentialsProvider(creds)
                .build();
    }
}
