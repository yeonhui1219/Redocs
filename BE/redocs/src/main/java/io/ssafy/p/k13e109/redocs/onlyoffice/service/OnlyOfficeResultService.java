package io.ssafy.p.k13e109.redocs.onlyoffice.service;

import io.ssafy.p.k13e109.redocs.onlyoffice.dto.OpenDocResponse;
import io.ssafy.p.k13e109.redocs.onlyoffice.dto.JwtResult; 
import io.ssafy.p.k13e109.redocs.onlyoffice.support.DocumentKeyGenerator;
import io.ssafy.p.k13e109.redocs.s3.domain.Job;
import io.ssafy.p.k13e109.redocs.s3.repository.JobRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import software.amazon.awssdk.core.exception.SdkException;
import software.amazon.awssdk.services.s3.S3Client;
import software.amazon.awssdk.services.s3.model.GetObjectRequest;
import software.amazon.awssdk.services.s3.model.HeadObjectRequest;
import software.amazon.awssdk.services.s3.model.NoSuchKeyException;
import software.amazon.awssdk.services.s3.presigner.S3Presigner;
import software.amazon.awssdk.services.s3.presigner.model.GetObjectPresignRequest;
import software.amazon.awssdk.services.s3.presigner.model.PresignedGetObjectRequest;

import java.time.Duration;
import java.util.Optional;

@Service
@RequiredArgsConstructor
public class OnlyOfficeResultService {

    private final S3Client s3;                    // 선택 검증용(HEAD)
    private final JobRepository jobRepo;
    private final JwtService jwtService;
    private final DocumentKeyGenerator keyGen;

    @Value("${app.s3.bucket}") private String bucket;
    @Value("${app.s3.presign-exp-seconds:900}") private int s3Exp;
    
    // 내 서버의 도메인 주소 (application.yml 등에서 주입받는 것 권장)
    @Value("${app.server.url:https://redocs.co.kr}") 
    private String serverUrl;


    /** ✅ DB의 renderedS3Key가 세팅되어 있으면 즉시 응답(옵션으로 S3 HEAD 검증 가능) */
    public Optional<OpenDocResponse> tryGetByJobId(String jobId, boolean verifyS3) {
        Job job = jobRepo.findById(jobId).orElse(null);
        if (job == null) return Optional.empty();

        String key = job.getRenderedS3Key();
        if (key == null || key.isBlank()) return Optional.empty(); // 콜백 전

        if (verifyS3 && !exists(key)) return Optional.empty();      // 아주 드물게 콜백 직후 지연 대비

        return Optional.of(buildResponseFor(key, jobId));
    }

    /** 롱폴링: 최대 waitSec 동안 DB 갱신을 재확인(콜백이 오면 바로 응답) */
    public Optional<OpenDocResponse> waitUntilReadyByJobId(String jobId, int waitSec, int intervalMs, boolean verifyS3) {
        int loops = Math.max(0, (waitSec * 1000) / Math.max(200, intervalMs));
        for (int i = 0; i <= loops; i++) {
            Optional<OpenDocResponse> res = tryGetByJobId(jobId, verifyS3);
            if (res.isPresent()) return res;
            sleep(Math.max(200, intervalMs));
        }
        return Optional.empty();
    }

    private boolean exists(String key) {
        try {
            s3.headObject(HeadObjectRequest.builder().bucket(bucket).key(key).build());
            return true;
        } catch (NoSuchKeyException e) {
            return false;
        } catch (SdkException e) {
            // 일시 오류는 존재하지 않는 것으로 간주하고 다음 루프로 재시도
            return false;
        }
    }

<<<<<<< HEAD
    private OpenDocResponse buildResponseFor(String s3Key) {
        // Presigned GET
        GetObjectRequest get = GetObjectRequest.builder()
                .bucket(bucket)
                .key(s3Key)
                .build();
=======
    private OpenDocResponse buildResponseFor(String s3Key, String jobId) { // jobId 파라미터 필요
        
        // ✅ 변경: 백엔드 프록시 URL 생성
        // 예: https://redocs.co.kr/api/onlyoffice/proxy/download/e88d36c7...
        // ⚠️ 주의: serverUrl 끝에 슬래시(/)가 있으면 안 됩니다. 방어 코드 추가
        String finalServerUrl = serverUrl.endsWith("/") ? serverUrl.substring(0, serverUrl.length() - 1) : serverUrl;
        String proxyUrl = String.format("%s/api/onlyoffice/proxy/download/%s", finalServerUrl, jobId);
>>>>>>> origin/develop

        String docKey = keyGen.generate(16);
        String title = "rendered.docx";
        String fileType = "docx";

        // 토큰 생성 시 프록시 URL을 사용
        JwtResult jwtResult = jwtService.signForViewer(docKey, proxyUrl, title);

        // 파일명/타입 결정 (FE 파싱 로직 제거 위함)
        String title = "rendered.docx";
        String fileType = "docx";

        return new OpenDocResponse(
                docKey,
                proxyUrl,       // 여기에 S3 주소 대신 프록시 주소가 들어갑니다.
                jwtResult.getToken(),
                s3Exp,
                jwtService.expiresSec(),
                jwtResult.getUserId(),
                jwtResult.getUserName(),
                title,
                fileType
        );
    }

    private static void sleep(int ms) {
        try { Thread.sleep(ms); } catch (InterruptedException ignored) { Thread.currentThread().interrupt(); }
    }
}
