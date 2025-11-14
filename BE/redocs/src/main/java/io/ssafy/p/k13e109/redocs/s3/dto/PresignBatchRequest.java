package io.ssafy.p.k13e109.redocs.s3.dto;

import jakarta.validation.constraints.*;
import java.util.List;

public record PresignBatchRequest(
        @NotBlank String company,
        @NotBlank String type,             // 파일유형: "report" | "news" | "official"
        String jobName,
        @NotEmpty List<FileItem> files
) {
    public record FileItem(
            @NotBlank String filename,
            @Positive long size,
            String md5Base64
    ) {}
}
