package io.ssafy.p.k13e109.redocs.onlyoffice.controller;

import io.ssafy.p.k13e109.redocs.notify.OnlyOfficeStreamRegistry;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

@Tag(name = "OnlyOffice Stream")
@RestController
@RequestMapping("/onlyoffice/stream")
@RequiredArgsConstructor
public class OnlyOfficeStreamController {

    private final OnlyOfficeStreamRegistry streams;

    /**
     * 프론트: new EventSource('/api/onlyoffice/stream?jobId=...')
     * event: "ping" → keepalive
     * event: "onlyoffice_ready" → {jobId, docKey, s3Url, token, ...}
     */
    @Operation(summary = "OnlyOffice 결과 SSE 구독", description = "jobId 단위로 결과를 즉시 푸시 받습니다.")
    @GetMapping(produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    public SseEmitter subscribe(@RequestParam String jobId,
                                @RequestParam(name = "timeoutMs", defaultValue = "600000") long timeoutMs) {
        return streams.register(jobId, timeoutMs); // 기본 10분
    }
}
