package io.ssafy.p.k13e109.redocs.s3.controller;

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

    @Value("${app.s3.bucket}")
    private String bucket;

    @Value("${app.s3.presign-exp-seconds:900}")
    private int expSec;

    public record FinalizePresignResponse(String key, String putUrl, int expiresInSec) {}

    /**
     * FE: POST /api/final/presign?jobId=...
     *  -> { key, putUrl }를 반환. 프론트가 putUrl로 final.json 업로드.
     */
    @PostMapping("/presign")
    public ResponseEntity<FinalizePresignResponse> presign(@RequestParam String jobId) {
        Job job = jobRepo.findById(jobId).orElseThrow();

        String key = keyBuilder.finalKey(job.getDocType(), job.getCompanySlug(), job.getId());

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

        return ResponseEntity.ok(new FinalizePresignResponse(key, signed.url().toString(), expSec));
    }
}
