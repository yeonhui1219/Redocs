package io.ssafy.p.k13e109.redocs.s3.service;

import io.ssafy.p.k13e109.redocs.s3.domain.Job;
import io.ssafy.p.k13e109.redocs.s3.dto.NewJobRequest;
import io.ssafy.p.k13e109.redocs.s3.dto.ReadyNotifyRequest;
import io.ssafy.p.k13e109.redocs.s3.model.JobStatus;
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

    /** /api/jobs/new : jobId 발급 및 DRAFT 저장 */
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

    /** FastAPI 콜백: READY 표시 + rendered S3 key 저장 */
    @Transactional
    public Job markReady(String jobId, ReadyNotifyRequest body) {
        Job job = jobRepository.findById(jobId)
                .orElseThrow(() -> new IllegalArgumentException("jobId not found"));

        String type = normalizeType(body.docType());
        String companySlug = keyBuilder.toCompanySlug(body.company());

        String s3Key = (body.s3Key() != null && !body.s3Key().isBlank())
                ? body.s3Key()
                : "rendered/%s/%s/%s/rendered.docx".formatted(type, companySlug, jobId);

        job.setDocType(type);
        job.setCompanySlug(companySlug);
        job.setRenderedS3Key(s3Key);
        job.setStatus(JobStatus.READY);

        return jobRepository.save(job);
    }

    /** 롱폴링에서 사용할 수 있도록 조회 용도 */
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
