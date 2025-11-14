package io.ssafy.p.k13e109.redocs.notify;

import lombok.RequiredArgsConstructor;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

@RestController
@RequestMapping("/stream")
@RequiredArgsConstructor
public class StreamController {

    private final StreamRegistry streams;

    /** 프론트: new EventSource('/api/stream/jobs?jobId=...') */
    @GetMapping(value = "/jobs", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    public SseEmitter subscribe(@RequestParam String jobId) {
        // 10분 타임아웃(필요 시 조정)
        return streams.register(jobId, 10 * 60 * 1000L);
    }
}
