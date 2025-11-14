package io.ssafy.p.k13e109.redocs.s3.controller;

import io.ssafy.p.k13e109.redocs.company.domain.Company;
import io.ssafy.p.k13e109.redocs.company.service.CompanyService;
import io.ssafy.p.k13e109.redocs.s3.domain.Job;
import io.ssafy.p.k13e109.redocs.s3.repository.JobRepository;
import io.ssafy.p.k13e109.redocs.s3.support.KeyBuilder;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import software.amazon.awssdk.services.s3.model.PutObjectRequest;
import software.amazon.awssdk.services.s3.presigner.S3Presigner;
import software.amazon.awssdk.services.s3.presigner.model.PutObjectPresignRequest;
import software.amazon.awssdk.services.s3.presigner.model.PresignedPutObjectRequest;

import java.time.Duration;

@RestController
@RequestMapping("/final")
@RequiredArgsConstructor
public class FinalizeController {

    private final JobRepository jobRepo;
    private final KeyBuilder keyBuilder;
    private final S3Presigner presigner;

    private final CompanyService companyService; // ✅ 회사 컬럼 갱신용

    @Value("${app.s3.bucket}")
    private String bucket;

    @Value("${app.s3.presign-exp-seconds:900}")
    private int expSec;

    public record FinalizePresignResponse(
            String key,
            String putUrl,
            int expiresInSec,
            // 회사 규칙(=finalKey) 정보 포함
            String companySlug,
            boolean hasReportRule,
            String reportRuleFileKey
    ) {}

    /**
     * FE: POST /api/final/presign?jobId=...
     *  -> { key, putUrl, expiresInSec, companySlug, hasReportRule, reportRuleFileKey }
     *
     * 변경점:
     * - Company.report_rule_file_key 에 finalKey(type, companySlug, jobId)를 저장
     * - Company.has_report_rule = true (docType=report일 때)
     */
    @PostMapping("/presign")
    public ResponseEntity<FinalizePresignResponse> presign(@RequestParam String jobId) {
        Job job = jobRepo.findById(jobId).orElseThrow();

        // 최종 파일 키(final.json)
        String key = keyBuilder.finalKey(job.getDocType(), job.getCompanySlug(), job.getId());

        // ✅ Company 테이블에 finalKey를 report_rule_file_key 로 저장(보고서일 때만)
        Company company = companyService.syncReportRuleFromFinalKey(
                job.getId(),           // ✅ 회사 PK로 사용
                job.getDocType(),
                job.getCompanySlug()
        );

        // presign 발급
        PutObjectRequest put = PutObjectRequest.builder()
                .bucket(bucket)
                .key(key)
                .contentType("application/json")
                .build();

        PutObjectPresignRequest preq = PutObjectPresignRequest.builder()
                .putObjectRequest(put)
                .signatureDuration(Duration.ofSeconds(expSec))
                .build();

        PresignedPutObjectRequest signed = presigner.presignPutObject(preq);

        return ResponseEntity.ok(new FinalizePresignResponse(
                key,
                signed.url().toString(),
                expSec,
                company.getSlug(),
                company.isHasReportRule(),
                company.getReportRuleFileKey()
        ));
    }
}
