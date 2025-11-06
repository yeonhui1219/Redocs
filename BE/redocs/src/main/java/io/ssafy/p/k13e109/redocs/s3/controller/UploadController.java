package io.ssafy.p.k13e109.redocs.s3.controller;

import io.ssafy.p.k13e109.redocs.s3.dto.PresignBatchRequest;
import io.ssafy.p.k13e109.redocs.s3.dto.PresignBatchResponse;
import io.ssafy.p.k13e109.redocs.s3.service.UploadBatchService;
import io.ssafy.p.k13e109.redocs.s3.support.IdempotencyService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/uploads")
@RequiredArgsConstructor
public class UploadController {

    private final UploadBatchService service;
    private final IdempotencyService idempotencyService;

    /**
     * 배치 Presigned-URL 발급
     * - 요청 헤더에 "Idempotency-Key" 제공 시, 간단 멱등 처리(데모용)
     * - 실제 운영에서는 Redis/DB로 TTL, 락 등을 구현 권장
     */
    @PostMapping("/presign-batch")
    public ResponseEntity<PresignBatchResponse> presignBatch(
            @Valid @RequestBody PresignBatchRequest req,
            @RequestHeader(value = "Idempotency-Key", required = false) String idempotencyKey
    ) {
        // 데모용 OwnerId (인증 연동 시 Principal에서 꺼내세요)
        String ownerId = "demo-user";

        // 멱등키 체크(있으면)
        if (idempotencyKey != null && !idempotencyKey.isBlank()) {
            idempotencyService.checkOrPut(idempotencyKey, "presign-batch:" + ownerId);
        }

        PresignBatchResponse res = service.presignBatch(req, ownerId, idempotencyKey);
        return ResponseEntity.ok(res);
    }

    // (참고) 업로드 완료 신호 엔드포인트는 별도 구현 가능
    // @PostMapping("/jobs/{jobId}/complete") ...
}
