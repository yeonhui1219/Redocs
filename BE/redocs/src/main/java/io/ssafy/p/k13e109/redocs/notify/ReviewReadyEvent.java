package io.ssafy.p.k13e109.redocs.notify;

/**
 * review.json 업로드 이벤트 SSE 페이로드
 * - type: "report" | "news"
 * - companySlug: 정규화된 회사 슬러그
 * - jobId: 해당 작업 ID
 * - objectKey: S3 이벤트에서 넘어온 객체 키(디코딩 완료된 경로)
 *              예) review/report/삼성전자/<jobId>/review.json
 */
public record ReviewReadyEvent(
        String type,
        String companySlug,
        String jobId,
        String objectKey
) {}
