package io.ssafy.p.k13e109.redocs.s3.service;

import io.ssafy.p.k13e109.redocs.s3.domain.Job;
import io.ssafy.p.k13e109.redocs.s3.domain.JobFile;
import io.ssafy.p.k13e109.redocs.s3.dto.PresignBatchRequest;
import io.ssafy.p.k13e109.redocs.s3.dto.PresignBatchResponse;
import io.ssafy.p.k13e109.redocs.s3.dto.PresignItem;
import io.ssafy.p.k13e109.redocs.s3.model.JobStatus;
import io.ssafy.p.k13e109.redocs.s3.repository.JobFileRepository;
import io.ssafy.p.k13e109.redocs.s3.repository.JobRepository;
import io.ssafy.p.k13e109.redocs.s3.support.KeyBuilder;
import io.ssafy.p.k13e109.redocs.s3.support.UploadPolicyValidator;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import software.amazon.awssdk.services.s3.model.PutObjectRequest;
import software.amazon.awssdk.services.s3.presigner.S3Presigner;
import software.amazon.awssdk.services.s3.presigner.model.PresignedPutObjectRequest;
import software.amazon.awssdk.services.s3.presigner.model.PutObjectPresignRequest;

import java.time.Duration;
import java.time.Instant;
import java.util.*;

@Service
@RequiredArgsConstructor
public class UploadBatchService {

    private final S3Presigner presigner;
    private final KeyBuilder keyBuilder;
    private final UploadPolicyValidator policyValidator;
    private final JobRepository jobRepository;
    private final JobFileRepository jobFileRepository;

    @Value("${app.s3.bucket}")
    private String bucket;

    @Value("${app.s3.presign-exp-seconds:900}")
    private int expSec;

    @Transactional
    public PresignBatchResponse presignBatch(PresignBatchRequest req, String ownerId, String idempotencyKey) {
        // 1) 정책 검증
        policyValidator.validate(req);

        // 2) Job 생성
        String jobId = UUID.randomUUID().toString();
        Job job = Job.builder()
                .id(jobId)
                .ownerId(ownerId)
                .jobName(req.jobName())
                .expectedCount(req.files().size())
                .uploadedCount(0)
                .status(JobStatus.UPLOADING)
                .createdAt(Instant.now())
                .updatedAt(Instant.now())
                .build();
        jobRepository.save(job);

        // 3) Presign 생성 + JobFile 저장
        List<PresignItem> items = new ArrayList<>();
        for (var f : req.files()) {
            String fileId = UUID.randomUUID().toString();
            String key = keyBuilder.rawKey(jobId, fileId, f.filename());

            jobFileRepository.save(JobFile.builder()
                    .id(fileId)
                    .jobId(jobId)
                    .originalName(f.filename())
                    .s3Key(key)
                    .size(f.size())
                    .md5Base64(f.md5Base64())
                    .status("PRESIGNED")
                    .build());

            // 필수/선택 헤더 구성
            Map<String, String> requiredHeaders = new LinkedHashMap<>();
            requiredHeaders.put("Content-Type",
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document");
            if (f.md5Base64() != null && !f.md5Base64().isBlank()) {
                requiredHeaders.put("Content-MD5", f.md5Base64());
            }
            requiredHeaders.put("x-amz-meta-job-id", jobId);
            requiredHeaders.put("x-amz-meta-file-id", fileId);

            PutObjectRequest put = PutObjectRequest.builder()
                    .bucket(bucket)
                    .key(key)
                    .contentType(requiredHeaders.get("Content-Type"))
                    .metadata(Map.of(
                            "job-id", jobId,
                            "file-id", fileId
                    ))
                    // Content-MD5는 presign에 직접 지정하지 않고, 클라이언트가 헤더로 전송 (서명 범위 내)
                    .build();

            PutObjectPresignRequest presign = PutObjectPresignRequest.builder()
                    .signatureDuration(Duration.ofSeconds(expSec))
                    .putObjectRequest(put)
                    .build();

            PresignedPutObjectRequest signed = presigner.presignPutObject(presign);

            items.add(new PresignItem(fileId, key, signed.url().toString(), requiredHeaders));
        }

        return new PresignBatchResponse(jobId, expSec, items);
    }
}
