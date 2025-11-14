package io.ssafy.p.k13e109.redocs.s3.listener;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.ssafy.p.k13e109.redocs.notify.ReviewReadyEvent;
import io.ssafy.p.k13e109.redocs.notify.StreamRegistry;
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
 * S3 ObjectCreated 이벤트(SQS)를 폴링하여
 * review/{type}/{companySlug}/{jobId}/review.json 업로드 시
 * SSE "review_ready" 이벤트를 푸시한다.
 *   - payload에 objectKey + downloadUrl + expiresInSec 포함
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class ReviewEventListener {

    private final SqsClient sqs;
    private final StreamRegistry streams;
    private final ObjectMapper om = new ObjectMapper();

    // ✅ Presigned GET을 위해 필요
    private final S3Presigner presigner;

    @Value("${app.s3.bucket}")
    private String bucket;

    @Value("${app.s3.presign-exp-seconds:900}")
    private int expSec;

    @Value("${app.sqs.reviewQueueUrl}")
    private String queueUrl;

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
                            log.warn("handleMessage error: {}", e.getMessage());
                        } finally {
                            sqs.deleteMessage(DeleteMessageRequest.builder()
                                    .queueUrl(queueUrl)
                                    .receiptHandle(m.receiptHandle())
                                    .build());
                        }
                    }
                } catch (Exception e) {
                    log.error("poll error: {}", e.toString());
                    sleep(1500);
                }
            }
        });
    }

    private void handleMessage(String body) throws Exception {
        JsonNode root = om.readTree(body);
        JsonNode records = root.path("Records");
        if (records.isMissingNode() || !records.isArray()) return;

        for (JsonNode r : records) {
            // URL 인코딩으로 오는 키를 디코딩
            String keyEnc = r.path("s3").path("object").path("key").asText();
            String objectKey = URLDecoder.decode(keyEnc, StandardCharsets.UTF_8);

            // 기대 경로: review/{type}/{companySlug}/{jobId}/review.json
            List<String> parts = List.of(objectKey.split("/"));
            if (parts.size() < 5) continue;
            if (!"review".equals(parts.get(0))) continue;

            String type = parts.get(1);
            String companySlug = parts.get(2);
            String jobId = parts.get(3);

            // ✅ Presigned GET URL 생성
            String downloadUrl = presignGetUrl(objectKey);

            log.info("review ready: type={}, companySlug={}, jobId={}, key={}, url(exp={}s)={}",
                    type, companySlug, jobId, objectKey, expSec, redact(downloadUrl));

            // ✅ SSE로 푸시 (downloadUrl 포함)
            streams.pushReviewReady(new ReviewReadyEvent(
                    type,
                    companySlug,
                    jobId,
                    objectKey,
                    downloadUrl,
                    expSec
            ));
        }
    }

    private String presignGetUrl(String objectKey) {
        GetObjectRequest get = GetObjectRequest.builder()
                .bucket(bucket)
                .key(objectKey)
                .build();

        GetObjectPresignRequest preq = GetObjectPresignRequest.builder()
                .getObjectRequest(get)
                .signatureDuration(Duration.ofSeconds(expSec))
                .build();

        PresignedGetObjectRequest signed = presigner.presignGetObject(preq);
        return signed.url().toString();
    }

    private static void sleep(long ms) {
        try { Thread.sleep(ms); } catch (InterruptedException ignored) { Thread.currentThread().interrupt(); }
    }

    /** URL 전체 로그 노출 방지(필요시 일부만 출력) */
    private static String redact(String url) {
        int q = url.indexOf('?');
        return (q > 0) ? url.substring(0, q) + "?..." : url;
    }
}
