package io.ssafy.p.k13e109.redocs.s3.model;

public enum JobStatus {
    CREATED, UPLOADING, READY_FOR_AI, PROCESSING, JSON_READY, NOTIFIED,
    DRAFT,          // /api/jobs/new 직후
    RENDERING,      // FastAPI 렌더 실행 중(선택)
    READY           // rendered S3 업로드 완료(콜백 수신)
}
