package io.ssafy.p.k13e109.redocs.onlyoffice.service;

import io.ssafy.p.k13e109.redocs.s3.domain.Job;
import io.ssafy.p.k13e109.redocs.s3.repository.JobRepository;
import jakarta.servlet.ServletOutputStream;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import software.amazon.awssdk.core.ResponseInputStream;
import software.amazon.awssdk.core.exception.SdkException;
import software.amazon.awssdk.services.s3.S3Client;
import software.amazon.awssdk.services.s3.model.*;

import java.io.IOException;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;

@Slf4j
@Service
@RequiredArgsConstructor
public class OnlyOfficeFileService {

    private final S3Client s3;
    private final JobRepository jobRepository;

    // application.yml: app.s3.bucket: e109-redocs
    @Value("${app.s3.bucket}")
    private String bucket;

    // 최대 재시도 횟수 / 딜레이
    private static final int MAX_RETRY = 10;         // 최대 10번
    private static final long RETRY_DELAY_MS = 1000; // 1초 간격 → 최대 10초

    private Job mustGetJob(String jobId) {
        return jobRepository.findById(jobId)
                .orElseThrow(() -> new IllegalArgumentException("jobId not found: " + jobId));
    }

    /* =========================
     * 공통: S3 HEAD / GET 재시도 래퍼
     * ========================= */

    private HeadObjectResponse safeHeadObject(String key) {
        int attempt = 0;
        while (true) {
            attempt++;
            try {
                return s3.headObject(HeadObjectRequest.builder()
                        .bucket(bucket)
                        .key(key)
                        .build());
            } catch (NoSuchKeyException e) {
                log.warn("[OnlyOfficeFileService] headObject NoSuchKey (try {}/{}): key={}",
                        attempt, MAX_RETRY, key);
                if (attempt >= MAX_RETRY) throw e;
                sleepQuiet(RETRY_DELAY_MS);
            } catch (S3Exception e) {
                if (e.statusCode() == 404) {
                    log.warn("[OnlyOfficeFileService] headObject 404 (try {}/{}): key={}",
                            attempt, MAX_RETRY, key);
                    if (attempt >= MAX_RETRY) throw e;
                    sleepQuiet(RETRY_DELAY_MS);
                } else {
                    throw e;
                }
            }
        }
    }

    private ResponseInputStream<GetObjectResponse> safeGetObject(GetObjectRequest request) {
        int attempt = 0;
        while (true) {
            attempt++;
            try {
                return s3.getObject(request);
            } catch (NoSuchKeyException e) {
                log.warn("[OnlyOfficeFileService] getObject NoSuchKey (try {}/{}): key={}",
                        attempt, MAX_RETRY, request.key());
                if (attempt >= MAX_RETRY) throw e;
                sleepQuiet(RETRY_DELAY_MS);
            } catch (S3Exception e) {
                if (e.statusCode() == 404) {
                    log.warn("[OnlyOfficeFileService] getObject 404 (try {}/{}): key={}",
                            attempt, MAX_RETRY, request.key());
                    if (attempt >= MAX_RETRY) throw e;
                    sleepQuiet(RETRY_DELAY_MS);
                } else {
                    throw e;
                }
            }
        }
    }

    private void sleepQuiet(long ms) {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException ie) {
            Thread.currentThread().interrupt();
        }
    }

    /* =========================
     * HEAD: OnlyOffice 사전 체크
     * ========================= */

    public void writeHead(String jobId, HttpServletResponse resp) {
        Job job = mustGetJob(jobId);
        String key = job.getRenderedS3Key(); // ex) rendered/report/{company}/{jobId}/rendered.docx
        if (key == null || key.isBlank()) {
            log.warn("[OnlyOfficeFileService] HEAD 404: rendered key not set for jobId={}", jobId);
            resp.setStatus(HttpServletResponse.SC_NOT_FOUND);
            return;
        }

        try {
            HeadObjectResponse h = safeHeadObject(key);

            String contentType = h.contentType() != null
                    ? h.contentType()
                    : "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

            resp.setHeader("Content-Type", contentType);
            resp.setHeader("Accept-Ranges", "bytes");
            resp.setHeader("Content-Length", String.valueOf(h.contentLength()));
            if (h.eTag() != null) {
                resp.setHeader("ETag", h.eTag());
            }
            if (h.lastModified() != null) {
                String lm = DateTimeFormatter.RFC_1123_DATE_TIME
                        .format(h.lastModified().atOffset(ZoneOffset.UTC));
                resp.setHeader("Last-Modified", lm);
            }
            resp.setStatus(HttpServletResponse.SC_OK);

        // 🔽🔽🔽 여기만 수정
        } catch (S3Exception e) {
            log.warn("[OnlyOfficeFileService] HEAD 404 after retry: jobId={}, key={}, error={}",
                    jobId, key, e.toString());
            resp.setStatus(HttpServletResponse.SC_NOT_FOUND);
        } catch (SdkException e) {
            log.error("[OnlyOfficeFileService] HEAD 500: jobId={}, key={}, error={}",
                    jobId, key, e.toString());
            resp.setStatus(HttpServletResponse.SC_INTERNAL_SERVER_ERROR);
        }
    }


    /* =========================
     * GET / RANGE: 실제 다운로드
     * ========================= */

    public void stream(String jobId, String range, HttpServletResponse resp) throws IOException {
        Job job = mustGetJob(jobId);
        String key = job.getRenderedS3Key();
        if (key == null || key.isBlank()) {
            throw new IllegalArgumentException("rendered key not set for jobId=" + jobId);
        }

        try {
            // 메타 먼저 (재시도 포함)
            HeadObjectResponse head = safeHeadObject(key);

            String contentType = head.contentType() != null
                    ? head.contentType()
                    : "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

            resp.setHeader("Content-Type", contentType);
            resp.setHeader("Accept-Ranges", "bytes");

            GetObjectRequest.Builder getReq = GetObjectRequest.builder()
                    .bucket(bucket)
                    .key(key);

            boolean ranged = (range != null && !range.isBlank());
            if (ranged) {
                // ex) "bytes=0-1023"
                getReq.range(range);
            }

            try (ResponseInputStream<GetObjectResponse> in = safeGetObject(getReq.build());
                 ServletOutputStream out = resp.getOutputStream()) {

                GetObjectResponse meta = in.response();

                if (ranged) {
                    // 부분 응답
                    resp.setStatus(HttpServletResponse.SC_PARTIAL_CONTENT); // 206
                    if (meta.contentRange() != null) {
                        resp.setHeader("Content-Range", meta.contentRange());
                    }
                    if (meta.contentLength() != null) {
                        resp.setHeader("Content-Length", String.valueOf(meta.contentLength()));
                    }
                } else {
                    // 전체 응답
                    resp.setStatus(HttpServletResponse.SC_OK);
                    resp.setHeader("Content-Length", String.valueOf(head.contentLength()));
                }

                in.transferTo(out);
                out.flush();
            }

        // 🔽🔽🔽 여기만 수정
        } catch (S3Exception e) {
            log.warn("[OnlyOfficeFileService] GET 404 after retry: jobId={}, key={}, error={}",
                    jobId, key, e.toString());
            resp.setStatus(HttpServletResponse.SC_NOT_FOUND);
        } catch (SdkException e) {
            log.error("[OnlyOfficeFileService] GET 500: jobId={}, key={}, error={}",
                    jobId, key, e.toString());
            resp.setStatus(HttpServletResponse.SC_INTERNAL_SERVER_ERROR);
        }
    }
}
