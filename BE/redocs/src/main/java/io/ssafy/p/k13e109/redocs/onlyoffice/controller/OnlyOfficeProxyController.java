package io.ssafy.p.k13e109.redocs.onlyoffice.controller;

import io.ssafy.p.k13e109.redocs.s3.domain.Job;
import io.ssafy.p.k13e109.redocs.s3.repository.JobRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.InputStreamResource;
import org.springframework.core.io.Resource;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import software.amazon.awssdk.services.s3.S3Client;
import software.amazon.awssdk.services.s3.model.GetObjectRequest;

 @RestController @RequestMapping("/api/onlyoffice/proxy")
 @RequiredArgsConstructor
public class OnlyOfficeProxyController {

    private final S3Client s3Client;
    private final JobRepository jobRepo;

    @Value("${app.s3.bucket}")
    private String bucket;

    /**
     * OnlyOffice가 이 주소로 요청을 보냅니다.
     * Spring의 @GetMapping은 자동으로 HEAD 요청에 대해 본문(Body)을 제외한 헤더만 응답해줍니다.
     * 즉, 별도의 HEAD 매핑 없이도 GET만 만들면 해결됩니다.
     */
    @GetMapping("/download/{jobId}")
    public ResponseEntity<Resource> downloadFile( @PathVariable String jobId) {
        
        // 1. jobId로 DB에서 S3 Key 조회
        Job job = jobRepo.findById(jobId)
                .orElseThrow(() -> new IllegalArgumentException("Invalid Job ID"));
        
        String key = job.getRenderedS3Key();
        if (key == null) {
            throw new IllegalArgumentException("File not ready yet");
        }

        // 2. S3에서 파일 스트림 가져오기 (IAM 권한 사용 -> 403 문제 없음)
        // ResponseInputStream은 AutoCloseable이므로 InputStreamResource가 닫아줍니다.
        var s3Response = s3Client.getObject(
                GetObjectRequest.builder().bucket(bucket).key(key).build()
        );

        // 3. OnlyOffice에게 전달 (스트리밍 방식)
        return ResponseEntity.ok()
                // 중요: 파일 크기를 알려줘야 OnlyOffice가 진행률을 표시하거나 HEAD 요청 시 정보를 얻음
                .contentLength(s3Response.response().contentLength())
                .contentType(MediaType.parseMediaType("application/vnd.openxmlformats-officedocument.wordprocessingml.document"))
                .header(HttpHeaders.CONTENT_DISPOSITION, "attachment; filename=\"rendered.docx\"")
                .body(new InputStreamResource(s3Response));
    }
}
