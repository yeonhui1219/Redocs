package io.ssafy.p.k13e109.redocs.notify;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.io.IOException;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

@Slf4j
@Component
@RequiredArgsConstructor
public class StreamRegistry {

    private final Map<String, SseEmitter> byJob = new ConcurrentHashMap<>();
    private final ReviewEventStore reviewEventStore; // ✅ 주입

    public SseEmitter register(String jobId, long timeoutMs) {
        SseEmitter em = new SseEmitter(timeoutMs);
        em.onCompletion(() -> { byJob.remove(jobId); });
        em.onTimeout(() -> { byJob.remove(jobId); });

        byJob.put(jobId, em);
        try {
            em.send(SseEmitter.event().name("ping").data("ok"));
            // ✅ 최근 review 이벤트가 있으면 즉시 재전송
            reviewEventStore.getIfFresh(jobId).ifPresent(e -> {
                try {
                    log.info("[SSE] replay review_ready for jobId={} key={}", e.jobId(), e.objectKey());
                    em.send(SseEmitter.event().name("review_ready").data(e));
                } catch (IOException io) {
                    log.warn("[SSE] replay failed for jobId={}: {}", jobId, io.toString());
                    byJob.remove(jobId);
                }
            });
        } catch (IOException ignored) {}
        return em;
    }

    public void pushReviewReady(ReviewReadyEvent event) {
        // 캐시에 적재 (늦게 구독해도 재전송 가능)
        reviewEventStore.put(event);

        SseEmitter em = byJob.get(event.jobId());
        if (em == null) {
            log.info("[SSE] no subscriber for jobId={}, queued(objectKey={})", event.jobId(), event.objectKey());
            return;
        }
        try {
            log.info("[SSE] send review_ready to jobId={} key={}", event.jobId(), event.objectKey());
            em.send(SseEmitter.event().name("review_ready").data(event));
        } catch (Exception e) {
            log.warn("[SSE] send failed for jobId={}: {}", event.jobId(), e.toString());
            byJob.remove(event.jobId());
        }
    }
}
