package io.ssafy.p.k13e109.redocs.s3.listener;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.ssafy.p.k13e109.redocs.notify.ReviewReadyEvent;
import io.ssafy.p.k13e109.redocs.notify.StreamRegistry;
import io.ssafy.p.k13e109.redocs.s3.service.JobService;
import jakarta.annotation.PostConstruct;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import software.amazon.awssdk.services.s3.model.GetObjectRequest;
import software.amazon.awssdk.services.s3.presigner.S3Presigner;
import software.amazon.awssdk.services.s3.presigner.model.GetObjectPresignRequest;
import software.amazon.awssdk.services.s3.presigner.model.PresignedGetObjectRequest;
import software.amazon.awssdk.services.sqs.SqsClient;
import software.amazon.awssdk.services.sqs.model.DeleteMessageRequest;
import software.amazon.awssdk.services.sqs.model.ReceiveMessageRequest;

import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.concurrent.Executors;

/**
 * S3(review/*) → SQS 이벤트를 폴링.
 * 1) objectKey 파싱(type/companySlug/jobId)
 * 2) ✅ DB 보정(아직 반영 안 됐으면 reviewS3Key/ReviewStatus 갱신)
 * 3) Presigned GET 생성
 * 4) SSE "review_ready" 푸시
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class ReviewEventListener {

    private final SqsClient sqs;
    private final S3Presigner presigner;
    private final StreamRegistry streams;
    private final JobService jobService;

    private final ObjectMapper om = new ObjectMapper();

    @Value("${app.sqs.reviewQueueUrl}")
    private String queueUrl;

    @Value("${app.s3.bucket}")
    private String bucket;

    @Value("${app.s3.presign-exp-seconds:900}")
    private int expSec;

    @PostConstruct
    void start() {
        Executors.newSingleThreadExecutor().submit(() -> {
            log.info("[ReviewEventListener] start polling {}", queueUrl);
            while (true) {
                try {
                    var req = ReceiveMessageRequest.builder()
                            .queueUrl(queueUrl)
                            .waitTimeSeconds(20)
                            .maxNumberOfMessages(10)
                            .build();
                    var resp = sqs.receiveMessage(req);
                    var msgs = resp.messages();
                    if (msgs == null || msgs.isEmpty()) continue;

                    for (var m : msgs) {
                        try {
                            handleMessage(m.body());
                        } catch (Exception e) {
                            log.warn("[review] handleMessage error: {}", e.toString());
                        } finally {
                            sqs.deleteMessage(DeleteMessageRequest.builder()
                                    .queueUrl(queueUrl)
                                    .receiptHandle(m.receiptHandle())
                                    .build());
                        }
                    }
                } catch (Exception e) {
                    log.error("[review] poll error: {}", e.toString());
                    sleep(1500);
                }
            }
        });
    }

    private void handleMessage(String body) throws Exception {
        JsonNode root = om.readTree(body);
        JsonNode records = root.path("Records");
        if (!records.isArray()) return;

        for (JsonNode r : records) {
            String keyEnc = r.path("s3").path("object").path("key").asText();
            String objectKey = URLDecoder.decode(keyEnc, StandardCharsets.UTF_8);

            // 기대 경로: review/{type}/{companySlug}/{jobId}/review.json
            List<String> parts = List.of(objectKey.split("/"));
            if (parts.size() < 5 || !"review".equals(parts.get(0))) continue;

            String type = parts.get(1);
            String companySlug = parts.get(2);
            String jobId = parts.get(3);

            log.info("[review] SQS event: type={}, companySlug={}, jobId={}, key={}",
                    type, companySlug, jobId, objectKey);

            // ✅ 1) DB 보정 (아직 반영 안 됐으면 READY로 갱신)
            jobService.ensureReviewReadyFromSqs(jobId, type, companySlug)
                    .ifPresentOrElse(
                            j -> log.info("[review] job corrected: id={}, reviewStatus={}, reviewKey={}",
                                    j.getId(), j.getReviewStatus(), j.getReviewS3Key()),
                            () -> log.warn("[review] job not found for jobId={}, skip DB correction", jobId)
                    );

            // 2) presigned GET 생성
            String downloadUrl = presignGetUrl(objectKey);

            // 3) SSE 푸시
            streams.pushReviewReady(new io.ssafy.p.k13e109.redocs.notify.ReviewReadyEvent(
                    type, companySlug, jobId, objectKey, downloadUrl, expSec
            ));
        }
    }

    private String presignGetUrl(String objectKey) {
        var get = GetObjectRequest.builder().bucket(bucket).key(objectKey).build();
        var preq = GetObjectPresignRequest.builder()
                .getObjectRequest(get)
                .signatureDuration(Duration.ofSeconds(expSec))
                .build();
        PresignedGetObjectRequest signed = presigner.presignGetObject(preq);
        return signed.url().toString();
    }

    private static void sleep(long ms) {
        try { Thread.sleep(ms); } catch (InterruptedException ignored) { Thread.currentThread().interrupt(); }
    }
}
