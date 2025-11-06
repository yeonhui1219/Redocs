package io.ssafy.p.k13e109.redocs.s3.dto;

import java.util.List;

public record PresignBatchResponse(
        String jobId,
        int expiresInSec,
        List<PresignItem> items
) {}
