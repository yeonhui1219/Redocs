package io.ssafy.p.k13e109.redocs.s3.dto;

import java.util.Map;

public record PresignItem(
        String fileId,
        String key,
        String putUrl,
        Map<String, String> requiredHeaders
) {}
