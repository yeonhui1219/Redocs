package io.ssafy.p.k13e109.redocs.notify;

/** OnlyOffice 결과가 준비되었을 때 프론트로 밀어줄 SSE 페이로드 */
public record OnlyOfficeReadyEvent(
        String jobId,
        String docKey,
        String s3Url,
        String token,
        int    expiresInSec,
        int    tokenExpiresInSec,
        String userId,
        String userName,
        String title,
        String fileType
) {}
