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

@Slf4j
@Service
@RequiredArgsConstructor
public class ReviewEventListener {

    private final SqsClient sqs;
    private final StreamRegistry streams;
    private final ObjectMapper om = new ObjectMapper();

    @Value("${app.sqs.reviewQueueUrl}")
    private String queueUrl;

    @PostConstruct
    void start() {
        // 간단 폴링 루프 (운영에선 @Scheduled/워크 큐/백오프 등 확장 가능)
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
                    sleep(2000);
                }
            }
        });
    }

    private void handleMessage(String body) throws Exception {
        JsonNode root = om.readTree(body);
        JsonNode records = root.path("Records");
        if (records.isMissingNode() || !records.isArray()) return;

        for (JsonNode r : records) {
            String keyEnc = r.path("s3").path("object").path("key").asText();
            String key = URLDecoder.decode(keyEnc, StandardCharsets.UTF_8);
            // 기대 키: review/{type}/{companySlug}/{jobId}/review.json
            List<String> parts = List.of(key.split("/"));
            if (parts.size() < 5) continue;
            if (!"review".equals(parts.get(0))) continue;
            String type = parts.get(1);
            String companySlug = parts.get(2);
            String jobId = parts.get(3);

            log.info("review ready: type={}, companySlug={}, jobId={}, key={}", type, companySlug, jobId, key);
            streams.pushReviewReady(new ReviewReadyEvent(type, companySlug, jobId));
        }
    }

    private static void sleep(long ms) {
        try { Thread.sleep(ms); } catch (InterruptedException ignored) { Thread.currentThread().interrupt(); }
    }
}
