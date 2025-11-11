package io.ssafy.p.k13e109.redocs.s3.controller;

import io.ssafy.p.k13e109.redocs.s3.domain.Job;
import io.ssafy.p.k13e109.redocs.s3.dto.NewJobRequest;
import io.ssafy.p.k13e109.redocs.s3.dto.NewJobResponse;
import io.ssafy.p.k13e109.redocs.s3.dto.ReadyNotifyRequest;
import io.ssafy.p.k13e109.redocs.s3.service.JobService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

/**
 * 초안 플로우용 Job 발급 + FastAPI 콜백 엔드포인트
 */
@RestController
@RequestMapping("/jobs")
@RequiredArgsConstructor
public class JobController {

    private final JobService jobService;

    /**
     * 페이지 진입 시 jobId 발급
     * 요청 바디는 선택(없어도 OK). jobName만 받도록 설계.
     *
     * POST /api/jobs/new
     * {}
     * -> { "jobId": "uuid-..." }
     */
    @PostMapping("/new")
    public ResponseEntity<NewJobResponse> newJob(@RequestBody(required = false) NewJobRequest req) {
        Job job = jobService.createNewJob(req);
        return ResponseEntity.ok(new NewJobResponse(job.getId()));
    }

    /**
     * FastAPI 완료 콜백
     * POST /api/jobs/{jobId}/ready
     * { "company": "삼성전자", "docType": "report", "s3Key": "옵션" }
     */
    @PostMapping("/{jobId}/ready")
    public ResponseEntity<Void> ready(@PathVariable String jobId,
                                      @Valid @RequestBody ReadyNotifyRequest body) {
        jobService.markReady(jobId, body);
        return ResponseEntity.ok().build();
    }
}
