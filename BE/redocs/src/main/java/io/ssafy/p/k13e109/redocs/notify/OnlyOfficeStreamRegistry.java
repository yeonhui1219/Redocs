package io.ssafy.p.k13e109.redocs.notify;

import org.springframework.stereotype.Component;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.io.IOException;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/** jobId별 SSE 연결을 보관하고, OnlyOffice 결과를 즉시 푸시 */
@Component
public class OnlyOfficeStreamRegistry {

    // 현재 연결된 SSE
    private final Map<String, SseEmitter> byJob = new ConcurrentHashMap<>();
    // 구독자가 없을 때 먼저 도착한 READY 이벤트를 임시 보관
    private final Map<String, OnlyOfficeReadyEvent> pendingReady = new ConcurrentHashMap<>();

    public SseEmitter register(String jobId, long timeoutMs) {
        SseEmitter em = new SseEmitter(timeoutMs);

        em.onCompletion(() -> {
            byJob.remove(jobId);
        });
        em.onTimeout(() -> {
            byJob.remove(jobId);
        });

        byJob.put(jobId, em);

        try {
            // 1) 초기 ping
            em.send(SseEmitter.event().name("ping").data("ok"));

            // 2) 이미 READY 이벤트가 도착해 있었다면 즉시 전송
            OnlyOfficeReadyEvent ready = pendingReady.remove(jobId);
            if (ready != null) {
                em.send(SseEmitter.event()
                        .name("onlyoffice_ready")
                        .data(ready));
                em.complete();
                byJob.remove(jobId);
            }
        } catch (IOException e) {
            byJob.remove(jobId);
            em.completeWithError(e);
        }

        return em;
    }

    public void pushReady(OnlyOfficeReadyEvent event) {
        String jobId = event.jobId();
        SseEmitter em = byJob.get(jobId);

        // 아직 구독자가 없으면 -> 나중에 구독할 때 보내줄 수 있게 보관
        if (em == null) {
            pendingReady.put(jobId, event);
            return;
        }

        try {
            em.send(SseEmitter.event()
                    .name("onlyoffice_ready")
                    .data(event));
            em.complete();
            byJob.remove(jobId);
            pendingReady.remove(jobId);
        } catch (Exception e) {
            byJob.remove(jobId);
            pendingReady.remove(jobId);
        }
    }
}
