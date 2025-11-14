package io.ssafy.p.k13e109.redocs.notify;

import org.springframework.stereotype.Component;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.io.IOException;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/** jobId별 SSE 연결을 보관하고, OnlyOffice 결과를 즉시 푸시 */
@Component
public class OnlyOfficeStreamRegistry {

    private final Map<String, SseEmitter> byJob = new ConcurrentHashMap<>();

    public SseEmitter register(String jobId, long timeoutMs) {
        SseEmitter em = new SseEmitter(timeoutMs);
        em.onCompletion(() -> byJob.remove(jobId));
        em.onTimeout(() -> byJob.remove(jobId));
        byJob.put(jobId, em);
        // 초기 ping
        try { em.send(SseEmitter.event().name("ping").data("ok")); } catch (IOException ignored) {}
        return em;
    }

    public void pushReady(OnlyOfficeReadyEvent event) {
        SseEmitter em = byJob.get(event.jobId());
        if (em == null) return; // 구독자가 아직 없으면 무시
        try {
            em.send(SseEmitter.event().name("onlyoffice_ready").data(event));
            // 한 번 보냈으면 연결 정리(원하면 유지해도 됨)
            em.complete();
            byJob.remove(event.jobId());
        } catch (Exception e) {
            byJob.remove(event.jobId());
        }
    }
}
