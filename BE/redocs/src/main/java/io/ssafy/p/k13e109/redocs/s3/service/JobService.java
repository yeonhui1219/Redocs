package io.ssafy.p.k13e109.redocs.s3.service;

import io.ssafy.p.k13e109.redocs.s3.domain.Job;
import io.ssafy.p.k13e109.redocs.s3.dto.NewJobRequest;
import io.ssafy.p.k13e109.redocs.s3.dto.ReadyNotifyRequest;
import io.ssafy.p.k13e109.redocs.s3.model.JobStatus;
import io.ssafy.p.k13e109.redocs.s3.repository.JobRepository;
import io.ssafy.p.k13e109.redocs.s3.support.KeyBuilder;
import io.ssafy.p.k13e109.redocs.onlyoffice.service.OnlyOfficeNotifier;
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
    private final OnlyOfficeNotifier onlyOfficeNotifier; // ✅ 추가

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
            // verifyS3=false: S3는 최종일관성(read-after-write)라 콜백 이후 presign 즉시 가능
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
        if (t.equals("report") || t.equals("news")) return t;
        throw new IllegalArgumentException("docType must be 'report' or 'news'");
    }
}
