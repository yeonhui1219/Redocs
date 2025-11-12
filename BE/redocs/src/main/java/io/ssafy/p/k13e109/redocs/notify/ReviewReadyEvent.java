package io.ssafy.p.k13e109.redocs.notify;

public record ReviewReadyEvent(
        String type,
        String companySlug,
        String jobId
) {}
