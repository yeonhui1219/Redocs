package io.ssafy.p.k13e109.redocs.notify;

import org.springframework.stereotype.Component;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.io.IOException;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

@Component
public class StreamRegistry {

    private final Map<String, SseEmitter> byJob = new ConcurrentHashMap<>();

    public SseEmitter register(String jobId, long timeoutMs) {
        SseEmitter em = new SseEmitter(timeoutMs);
        em.onCompletion(() -> byJob.remove(jobId));
        em.onTimeout(() -> byJob.remove(jobId));
        byJob.put(jobId, em);
        // 초기 핑
        try {
            em.send(SseEmitter.event().name("ping").data("ok"));
        } catch (IOException ignored) {}
        return em;
    }

    public void pushReviewReady(ReviewReadyEvent event) {
        SseEmitter em = byJob.get(event.jobId());
        if (em == null) return;
        try {
            em.send(SseEmitter.event().name("review_ready").data(event));
        } catch (Exception e) {
            byJob.remove(event.jobId());
        }
    }
}
