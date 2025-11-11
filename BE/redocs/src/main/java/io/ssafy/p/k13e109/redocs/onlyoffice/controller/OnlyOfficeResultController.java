package io.ssafy.p.k13e109.redocs.onlyoffice.controller;

import io.ssafy.p.k13e109.redocs.onlyoffice.dto.OpenDocResponse;
import io.ssafy.p.k13e109.redocs.onlyoffice.dto.PendingResponse;
import io.ssafy.p.k13e109.redocs.onlyoffice.service.OnlyOfficeResultService;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.Optional;

@RestController
@RequestMapping("/api/onlyoffice")
@RequiredArgsConstructor
public class OnlyOfficeResultController {

    private final OnlyOfficeResultService service;

    /**
     * 결과 조회(롱폴링)
     * 예) GET /api/onlyoffice/result?jobId=...&waitSec=25
     * - 파일 완성되면 200과 함께 (docKey, s3Url, token) 반환
     * - 제한 시간 동안 완료 안되면 202(PENDING) 반환
     */
    @GetMapping("/result")
    public ResponseEntity<?> result(@RequestParam String jobId,
                                    @RequestParam(required=false, defaultValue="0") int waitSec) {

        int clampWait = Math.max(0, Math.min(60, waitSec)); // 최대 60s
        Optional<OpenDocResponse> res = (clampWait > 0)
                ? service.waitUntilReady(jobId, clampWait, 500)
                : service.tryGet(jobId);

        return res.<ResponseEntity<?>>map(ResponseEntity::ok)
                .orElseGet(() -> ResponseEntity.accepted()
                        .body(PendingResponse.of(2))); // 2초 후 재호출 권장
    }
}
