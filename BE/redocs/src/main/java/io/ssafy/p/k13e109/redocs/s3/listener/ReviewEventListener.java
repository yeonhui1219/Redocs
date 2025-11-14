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
import software.amazon.awssdk.services.sqs.SqsClient;
import software.amazon.awssdk.services.sqs.model.DeleteMessageRequest;
import software.amazon.awssdk.services.sqs.model.ReceiveMessageRequest;

import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.Executors;

/**
 * S3 ObjectCreated 이벤트(SQS)를 폴링하여
 * review/{type}/{companySlug}/{jobId}/review.json 업로드 시
 * SSE "review_ready" 이벤트를 푸시한다.
 * -> 이제 payload에 objectKey(디코딩된 S3 키)를 포함한다.
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class ReviewEventListener {

    private final SqsClient sqs;
    private final StreamRegistry streams;
    private final ObjectMapper om = new ObjectMapper();

    @Value("${app.sqs.reviewQueueUrl}") private String queueUrl;

    @PostConstruct
    void start() {
        Executors.newSingleThreadExecutor().submit(() -> {
            log.info("[ReviewEventListener] start polling {}", queueUrl);
            while (true) {
                try {
                    var resp = sqs.receiveMessage(ReceiveMessageRequest.builder()
                            .queueUrl(queueUrl).waitTimeSeconds(20).maxNumberOfMessages(10).build());
                    for (var m : resp.messages()) {
                        try { handleMessage(m.body()); }
                        catch (Exception e) { log.warn("handleMessage error: {}", e.toString()); }
                        finally {
                            sqs.deleteMessage(DeleteMessageRequest.builder()
                                    .queueUrl(queueUrl).receiptHandle(m.receiptHandle()).build());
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
        JsonNode records = om.readTree(body).path("Records");
        if (!records.isArray()) return;

        for (JsonNode r : records) {
            String keyEnc = r.path("s3").path("object").path("key").asText();
            String objectKey = java.net.URLDecoder.decode(keyEnc, java.nio.charset.StandardCharsets.UTF_8);

            var parts = java.util.List.of(objectKey.split("/"));
            if (parts.size() < 5 || !"review".equals(parts.get(0))) continue;

            String type = parts.get(1), companySlug = parts.get(2), jobId = parts.get(3);

            log.info("review ready: type={}, companySlug={}, jobId={}, key={}", type, companySlug, jobId, objectKey);

            // ✅ 캐시 적재 + 즉시 푸시 (레지스트리가 구독자 없으면 캐시에 보관)
            streams.pushReviewReady(new io.ssafy.p.k13e109.redocs.notify.ReviewReadyEvent(
                    type, companySlug, jobId, objectKey
            ));
        }
    }

    private static void sleep(long ms) { try { Thread.sleep(ms); } catch (InterruptedException ignored) { } }
}
