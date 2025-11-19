package io.ssafy.p.k13e109.redocs.onlyoffice.service;

import io.ssafy.p.k13e109.redocs.s3.domain.Job;
import io.ssafy.p.k13e109.redocs.s3.repository.JobRepository;
import jakarta.servlet.ServletOutputStream;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import software.amazon.awssdk.core.ResponseInputStream;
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
    @org.springframework.beans.factory.annotation.Value("${app.s3.bucket}")
    private String bucket;

    private Job mustGetJob(String jobId) {
        return jobRepository.findById(jobId)
                .orElseThrow(() -> new IllegalArgumentException("jobId not found: " + jobId));
    }

    /** HEAD 응답 헤더 작성 */
    public void writeHead(String jobId, HttpServletResponse resp) {
        Job job = mustGetJob(jobId);
        String key = job.getRenderedS3Key(); // ex) rendered/report/{company}/{jobId}/rendered.docx
        if (key == null || key.isBlank()) {
            throw new IllegalArgumentException("rendered key not set for jobId=" + jobId);
        }

        HeadObjectResponse h = s3.headObject(HeadObjectRequest.builder()
                .bucket(bucket).key(key).build());

        String contentType = h.contentType() != null ? h.contentType() : "application/octet-stream";
        resp.setHeader("Content-Type", contentType);
        resp.setHeader("Accept-Ranges", "bytes");
        resp.setHeader("Content-Length", String.valueOf(h.contentLength()));
        if (h.eTag() != null) resp.setHeader("ETag", h.eTag());
        if (h.lastModified() != null) {
            String lm = DateTimeFormatter.RFC_1123_DATE_TIME
                    .format(h.lastModified().atOffset(ZoneOffset.UTC));
            resp.setHeader("Last-Modified", lm);
        }
        resp.setStatus(HttpServletResponse.SC_OK);
    }

    /** GET / RANGE 스트리밍 */
    public void stream(String jobId, String range, HttpServletResponse resp) throws IOException {
        Job job = mustGetJob(jobId);
        String key = job.getRenderedS3Key();
        if (key == null || key.isBlank()) {
            throw new IllegalArgumentException("rendered key not set for jobId=" + jobId);
        }

        // 먼저 메타 읽어서 타입/길이 확보
        HeadObjectResponse head = s3.headObject(HeadObjectRequest.builder()
                .bucket(bucket).key(key).build());
        String contentType = head.contentType() != null ? head.contentType() : "application/octet-stream";
        resp.setHeader("Content-Type", contentType);
        resp.setHeader("Accept-Ranges", "bytes");

        GetObjectRequest.Builder getReq = GetObjectRequest.builder()
                .bucket(bucket).key(key);
        boolean ranged = (range != null && !range.isBlank());
        if (ranged) {
            getReq.range(range); // ex) "bytes=0-1023"
        }

        try (ResponseInputStream<GetObjectResponse> in = s3.getObject(getReq.build());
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
    }
}
