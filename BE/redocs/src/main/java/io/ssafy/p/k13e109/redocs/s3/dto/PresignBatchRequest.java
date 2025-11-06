package io.ssafy.p.k13e109.redocs.s3.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.Positive;

import java.util.List;

public record PresignBatchRequest(
        String jobName,
        @NotEmpty List<FileItem> files
) {
    public record FileItem(
            @NotBlank String filename,
            @Positive long size,
            String md5Base64 // 선택: Content-MD5 검증
    ) {}
}
