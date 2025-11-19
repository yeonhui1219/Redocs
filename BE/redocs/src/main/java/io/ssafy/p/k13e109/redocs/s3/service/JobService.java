package io.ssafy.p.k13e109.redocs.s3.service;

import io.ssafy.p.k13e109.redocs.onlyoffice.service.OnlyOfficeNotifier;
import io.ssafy.p.k13e109.redocs.s3.domain.Job;
import io.ssafy.p.k13e109.redocs.s3.dto.NewJobRequest;
import io.ssafy.p.k13e109.redocs.s3.dto.ReadyNotifyRequest;
import io.ssafy.p.k13e109.redocs.s3.model.JobStatus;
import io.ssafy.p.k13e109.redocs.s3.model.ReviewStatus;
import io.ssafy.p.k13e109.redocs.s3.repository.JobRepository;
import io.ssafy.p.k13e109.redocs.s3.support.KeyBuilder;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.Locale;
import java.util.Optional;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class JobService {

    private final JobRepository jobRepository;
    private final KeyBuilder keyBuilder;
    private final OnlyOfficeNotifier onlyOfficeNotifier; // ✅ READY→SSE 푸시

    @Transactional
    public Job createNewJob(NewJobRequest req) {
        String jobId = UUID.randomUUID().toString();
        Job job = Job.builder()
                .id(jobId)
                .jobName(req == null ? null : req.jobName())
                .status(JobStatus.DRAFT)
                .expectedCount(0)
                .uploadedCount(0)
                .build();
        return jobRepository.save(job);
    }

    /** ✅ FastAPI 완료 콜백: company/docType만 받으면 서버가 renderedKey를 생성/저장하고 READY로 전환 */
    @Transactional
    public Job markReady(String jobId, ReadyNotifyRequest body) {
        Job job = jobRepository.findById(jobId)
                .orElseThrow(() -> new IllegalArgumentException("jobId not found"));

        String type = normalizeType(body.docType());
        String companySlug = keyBuilder.toCompanySlug(body.company());
        String s3Key = keyBuilder.renderedKey(type, companySlug, jobId);

        // 멱등 처리: 이미 같은 키로 READY면 그대로 반환(단, SSE는 1회만 보낼 수 있음)
        boolean alreadyReady = s3Key.equals(job.getRenderedS3Key()) && job.getStatus() == JobStatus.READY;

        job.setDocType(type);
        job.setCompanySlug(companySlug);
        job.setRenderedS3Key(s3Key);
        job.setStatus(JobStatus.READY);

        Job saved = jobRepository.save(job);

        // ✅ READY 전환 직후 OnlyOffice 결과를 SSE로 즉시 푸시 (구독자가 없어도 안전)
        if (!alreadyReady) {
            // verifyS3=false: 콜백 직후 presign/JWT 생성 가능
            onlyOfficeNotifier.pushReadyIfPossible(jobId);
        }
        return saved;
    }

    @Transactional(readOnly = true)
    public Optional<Job> findById(String jobId) {
        return jobRepository.findById(jobId);
    }

    private String normalizeType(String in) {
        String t = (in == null ? "" : in.trim().toLowerCase(Locale.ROOT));
        if (t.equals("report") || t.equals("news") || t.equals("official")) return t;
        throw new IllegalArgumentException("docType must be 'report' or 'news' or 'official'");
    }

    // ========= ✅ 보정 경로(SQS) 전용 로직 =========

    /**
     * ✅ [보정 경로] SQS에서 review/* 업로드 이벤트를 받았을 때 호출:
     *  - job 존재/멱등성 확인
     *  - docType/companySlug 비었으면 이벤트 기반으로 채움(정규화)
     *  - reviewS3Key / reviewStatus=READY 저장
     *  - 이미 같은 상태면 no-op
     */
    @Transactional
    public Optional<Job> ensureReviewReadyFromSqs(String jobId, String typeFromKey, String companySlugFromKey) {
        return jobRepository.findById(jobId).map(job -> {
            String normType = normalizeType(typeFromKey);
            String normCompany = keyBuilder.toCompanySlug(companySlugFromKey);
            String expectedKey = buildReviewKey(normType, normCompany, jobId);

            boolean changed = false;

            // 비어 있으면 보정
            if (job.getDocType() == null || job.getDocType().isBlank()) {
                job.setDocType(normType);
                changed = true;
            }
            if (job.getCompanySlug() == null || job.getCompanySlug().isBlank()) {
                job.setCompanySlug(normCompany);
                changed = true;
            }

            // review 상태/키 멱등 갱신
            if (job.getReviewStatus() != ReviewStatus.READY || !expectedKey.equals(job.getReviewS3Key())) {
                job.setReviewS3Key(expectedKey);
                job.setReviewStatus(ReviewStatus.READY);
                changed = true;
            }

            return changed ? jobRepository.save(job) : job;
        });
    }

    /** review/{type}/{companySlug}/{jobId}/review.json */
    private String buildReviewKey(String type, String companySlug, String jobId) {
        return "review/%s/%s/%s/review.json".formatted(type, companySlug, jobId);
    }
}
