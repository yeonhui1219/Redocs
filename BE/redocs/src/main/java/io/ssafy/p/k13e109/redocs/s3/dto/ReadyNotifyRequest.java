package io.ssafy.p.k13e109.redocs.s3.dto;

import jakarta.validation.constraints.NotBlank;

public record ReadyNotifyRequest(
        /** 한글 회사명 그대로 보내세요. 서버가 slug로 정규화합니다. */
        @NotBlank String company,
        /** "report" | "news" | "official" (대소문자 무관) */
        @NotBlank String docType
) {}
