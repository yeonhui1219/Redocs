package io.ssafy.p.k13e109.redocs.onlyoffice.dto;

public record PendingResponse(
        String status,        // "PENDING"
        int    pollAfterSec   // 프론트 재호출 권장 대기 초
) {
    public static PendingResponse of(int sec) { return new PendingResponse("PENDING", sec); }
}
