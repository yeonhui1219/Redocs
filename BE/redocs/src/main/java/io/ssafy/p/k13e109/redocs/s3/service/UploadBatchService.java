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
import lombok.extern.slf4j.Slf4j;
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

@Slf4j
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

    @Value("${app.s3.kmsKeyId:}")
    private String kmsKeyId;

    @Transactional
    public PresignBatchResponse presignBatch(PresignBatchRequest req, String ownerId, String idempotencyKey) {
        // 1) 정책 검증
        policyValidator.validate(req);

        // 2) companySlug/type 정규화
        final String companySlug = keyBuilder.toCompanySlug(req.company());
        final String type = normalizeType(req.type());

        // 3) Job 생성
        final String jobId = UUID.randomUUID().toString();
        Job job = Job.builder()
                .id(jobId)
                .ownerId(ownerId)
                .jobName(req.jobName())
                .companySlug(companySlug)
                .expectedCount(req.files().size())
                .uploadedCount(0)
                .status(JobStatus.UPLOADING)
                .createdAt(Instant.now())
                .updatedAt(Instant.now())
                .build();
        jobRepository.save(job);

        // 4) Presign 생성
        List<PresignItem> items = new ArrayList<>(req.files().size());

        for (PresignBatchRequest.FileItem f : req.files()) {
            final String fileId = UUID.randomUUID().toString();

            // ✅ 새 규칙: raw/{type}/{companySlug}/{jobId}/{fileId}
            final String key = keyBuilder.rawKey(type, companySlug, jobId, fileId);

            // DB 기록
            jobFileRepository.save(JobFile.builder()
                    .id(fileId)
                    .jobId(jobId)
                    .originalName(f.filename())
                    .s3Key(key)
                    .size(f.size())
                    .md5Base64(f.md5Base64())
                    .status("PRESIGNED")
                    .build());

            // 클라이언트가 그대로 전송해야 하는 헤더
            Map<String, String> requiredHeaders = buildRequiredHeaders(f, jobId, fileId);

            // PutObjectRequest (메타는 jobId/fileId만; company는 헤더/메타에 넣지 않음)
            PutObjectRequest.Builder putBuilder = PutObjectRequest.builder()
                    .bucket(bucket)
                    .key(key)
                    .contentType(requiredHeaders.get("Content-Type"))
                    .metadata(Map.of(
                            "job-id", jobId,
                            "file-id", fileId
                    ));

            if (f.md5Base64() != null && !f.md5Base64().isBlank()) {
                putBuilder = putBuilder.contentMD5(f.md5Base64());
            }
            if (kmsKeyId != null && !kmsKeyId.isBlank()) {
                putBuilder = putBuilder.serverSideEncryption("aws:kms")
                        .ssekmsKeyId(kmsKeyId);
            }

            PutObjectRequest put = putBuilder.build();

            PutObjectPresignRequest presign = PutObjectPresignRequest.builder()
                    .signatureDuration(Duration.ofSeconds(expSec))
                    .putObjectRequest(put)
                    .build();

            PresignedPutObjectRequest signed = presigner.presignPutObject(presign);

            items.add(new PresignItem(fileId, key, signed.url().toString(), requiredHeaders));
            log.debug("Presigned: type={}, key='{}'", type, key);
        }

        return new PresignBatchResponse(jobId, expSec, items);
    }

    private Map<String, String> buildRequiredHeaders(PresignBatchRequest.FileItem f,
                                                     String jobId,
                                                     String fileId) {
        Map<String, String> headers = new LinkedHashMap<>();
        headers.put("Content-Type", "application/vnd.openxmlformats-officedocument.wordprocessingml.document");

        if (f.md5Base64() != null && !f.md5Base64().isBlank()) {
            headers.put("Content-MD5", f.md5Base64());
        }

        // 메타(ASCII 안전): 회사명은 헤더/메타에서 제외 (헤더 ASCII 제약 회피)
        headers.put("x-amz-meta-job-id", jobId);
        headers.put("x-amz-meta-file-id", fileId);

        if (kmsKeyId != null && !kmsKeyId.isBlank()) {
            headers.put("x-amz-server-side-encryption", "aws:kms");
            // 필요 시 KMS 키 ID 헤더도 맞춰야 하지만, 보통 정책/역할로 처리
            // headers.put("x-amz-server-side-encryption-aws-kms-key-id", kmsKeyId);
        }
        return headers;
    }

    private String normalizeType(String in) {
        String t = (in == null ? "" : in.trim().toLowerCase());
        if (t.equals("report") || t.equals("news") || t.equals("official")) return t;
        // validator가 이미 걸러주지만, 방어적으로 기본값 지정 or 예외
        return "report";
    }
}
