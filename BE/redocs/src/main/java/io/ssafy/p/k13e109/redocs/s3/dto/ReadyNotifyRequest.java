package io.ssafy.p.k13e109.redocs.s3.dto;

import jakarta.validation.constraints.NotBlank;

public record ReadyNotifyRequest(
        /** 원문 회사명 그대로 보내도 됨; 서버에서 슬러그로 정규화 */
        @NotBlank String company,
        /** "report" | "news" */
        @NotBlank String docType,
        /** (선택) FastAPI가 직접 만든 키가 있으면 전달, 없으면 서버가 규칙대로 생성 */
        String s3Key
) {}
