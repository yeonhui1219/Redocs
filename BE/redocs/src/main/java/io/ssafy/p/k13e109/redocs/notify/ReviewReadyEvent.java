package io.ssafy.p.k13e109.redocs.notify;

/**
 * review.json 업로드 이벤트 SSE 페이로드
 * - type: "report" | "news" | "official"
 * - companySlug: 정규화된 회사 슬러그
 * - jobId: 작업 ID
 * - objectKey: 디코딩된 S3 키 (예: review/report/삼성전자/{jobId}/review.json)
 * - downloadUrl: 해당 objectKey에 대한 S3 Presigned GET URL
 * - expiresInSec: downloadUrl 유효시간(초)
 */
public record ReviewReadyEvent(
        String type,
        String companySlug,
        String jobId,
        String objectKey,
        String downloadUrl,
        int expiresInSec
) {}
