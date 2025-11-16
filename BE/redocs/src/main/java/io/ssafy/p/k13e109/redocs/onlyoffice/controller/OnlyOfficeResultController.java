package io.ssafy.p.k13e109.redocs.onlyoffice.controller;

import java.util.Map;
import java.util.Optional;

import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import io.ssafy.p.k13e109.redocs.onlyoffice.dto.OpenDocResponse;
import io.ssafy.p.k13e109.redocs.onlyoffice.dto.PendingResponse;
import io.ssafy.p.k13e109.redocs.onlyoffice.service.OnlyOfficeResultService;
import lombok.RequiredArgsConstructor;

@RestController
@RequestMapping("/onlyoffice")
@RequiredArgsConstructor
public class OnlyOfficeResultController {

    private final OnlyOfficeResultService service;

    /**
     * 결과 조회(롱폴링)
     * 예) GET /api/onlyoffice/result?jobId=...&waitSec=25
     * - DB의 Job.renderedS3Key가 있으면 바로 200 응답 (필요 시 S3 HEAD 검증도 가능)
     * - 없으면 최대 waitSec까지 폴링 후 202(PENDING) 반환
     */
    @GetMapping("/result")
    public ResponseEntity<?> result(@RequestParam String jobId,
                                    @RequestParam(required=false, defaultValue="0") int waitSec,
                                    @RequestParam(required=false, defaultValue="false") boolean verifyS3) {

        int clampWait = Math.max(0, Math.min(60, waitSec)); // 최대 60초
        Optional<OpenDocResponse> res = (clampWait > 0)
                ? service.waitUntilReadyByJobId(jobId, clampWait, 500, verifyS3)
                : service.tryGetByJobId(jobId, verifyS3);

        return res.<ResponseEntity<?>>map(ResponseEntity::ok)
                .orElseGet(() -> ResponseEntity.accepted()
                        .body(PendingResponse.of(2))); // 2초 후 재호출 권장
    }

    /**
     * OnlyOffice 편집기 저장 콜백
     * - 저장 시 OnlyOffice 문서 서버가 이 주소로 POST 요청 (본문은 JSON)
     * - 우리는 이 요청을 무시하고 항상 {"error": 0} 응답
     */
    @PostMapping("/callback")
    public Map<String, Integer> callback() {
        return Map.of("error", 0);
    }
}
