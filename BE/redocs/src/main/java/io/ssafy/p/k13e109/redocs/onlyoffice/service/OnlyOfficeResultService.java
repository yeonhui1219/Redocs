package io.ssafy.p.k13e109.redocs.onlyoffice.service;

import io.ssafy.p.k13e109.redocs.onlyoffice.dto.OpenDocResponse;
import io.ssafy.p.k13e109.redocs.onlyoffice.support.DocumentKeyGenerator;
import io.ssafy.p.k13e109.redocs.s3.domain.Job;
import io.ssafy.p.k13e109.redocs.s3.repository.JobRepository;
import io.ssafy.p.k13e109.redocs.s3.support.KeyBuilder;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import software.amazon.awssdk.core.exception.SdkException;
import software.amazon.awssdk.services.s3.S3Client;
import software.amazon.awssdk.services.s3.model.HeadObjectRequest;
import software.amazon.awssdk.services.s3.model.NoSuchKeyException;
import software.amazon.awssdk.services.s3.presigner.S3Presigner;
import software.amazon.awssdk.services.s3.model.GetObjectRequest;
import software.amazon.awssdk.services.s3.presigner.model.GetObjectPresignRequest;
import software.amazon.awssdk.services.s3.presigner.model.PresignedGetObjectRequest;

import java.time.Duration;
import java.util.Optional;

@Service
@RequiredArgsConstructor
public class OnlyOfficeResultService {

    private final S3Client s3;
    private final S3Presigner presigner;
    private final JobRepository jobRepo;
    private final KeyBuilder keyBuilder;
    private final JwtService jwtService;
    private final DocumentKeyGenerator keyGen;

    @Value("${app.s3.bucket}") private String bucket;
    @Value("${app.s3.presign-exp-seconds:900}") private int s3Exp;

    /** 즉시 확인(있으면 READY 반환, 없으면 empty) */
    public Optional<OpenDocResponse> tryGet(String jobId) {
        Job job = jobRepo.findById(jobId).orElse(null);
        if (job == null) return Optional.empty();

        String company = job.getCompanySlug();
        // type을 DB에 저장하지 않았다면 report/news 둘 다 검사
        String[] types = new String[]{"report", "news"};
        for (String t : types) {
            String key = keyBuilder.renderedKey(t, company, jobId);
            if (exists(key)) {
                return Optional.of(buildResponseFor(key));
            }
        }
        return Optional.empty();
    }

    /** 최대 waitSec 동안 대기(롱폴링) */
    public Optional<OpenDocResponse> waitUntilReady(String jobId, int waitSec, int intervalMs) {
        int loops = Math.max(0, (waitSec * 1000) / Math.max(200, intervalMs));
        for (int i = 0; i <= loops; i++) {
            Optional<OpenDocResponse> res = tryGet(jobId);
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
            // 일시 오류는 존재하지 않는 것으로 취급하고 재시도
            return false;
        }
    }

    private OpenDocResponse buildResponseFor(String s3Key) {
        // presigned GET
        GetObjectRequest get = GetObjectRequest.builder()
                .bucket(bucket).key(s3Key)
                .responseContentDisposition("inline; filename=\"rendered.docx\"")
                .build();
        GetObjectPresignRequest preq = GetObjectPresignRequest.builder()
                .signatureDuration(Duration.ofSeconds(s3Exp))
                .getObjectRequest(get).build();
        PresignedGetObjectRequest signed = presigner.presignGetObject(preq);

        // docKey + JWT
        String docKey = keyGen.generate(16);
        String token  = jwtService.signForViewer(docKey, s3Key);

        return new OpenDocResponse(docKey, signed.url().toString(), token, s3Exp, jwtService.expiresSec());
    }

    private static void sleep(int ms) {
        try { Thread.sleep(ms); } catch (InterruptedException ignored) { Thread.currentThread().interrupt(); }
    }
}
