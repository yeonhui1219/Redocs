package io.ssafy.p.k13e109.redocs.common;

public enum ErrorCodes {
    COMPANY_REQUIRED("회사명이 비어 있습니다."),
    TYPE_INVALID("파일유형(type)은 report 또는 news 또는 official만 허용합니다."),
    MIN_FILES_10("파일은 최소 10개 이상이어야 합니다."),
    INVALID_EXTENSION("허용되지 않는 확장자입니다(.docx만 허용)."),
    FILE_TOO_LARGE("파일 크기 제한을 초과했습니다."),
    TOTAL_SIZE_EXCEEDED("총 업로드 용량 제한을 초과했습니다."),
    IDEMPOTENT_CONFLICT("동일한 요청이 이미 처리되었습니다."),
    JOB_NOT_FOUND("존재하지 않는 Job 입니다.");

    private final String message;

    ErrorCodes(String message) { this.message = message; }
    public String getMessage() { return message; }
}
