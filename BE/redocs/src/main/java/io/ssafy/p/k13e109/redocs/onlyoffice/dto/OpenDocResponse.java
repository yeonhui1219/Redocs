package io.ssafy.p.k13e109.redocs.onlyoffice.dto;

public record OpenDocResponse(
        String docKey,
        String s3Url,
        String token,
        int    expiresInSec,
        int    tokenExpiresInSec,
        String userId,      // ✅ 추가
        String userName,     // ✅ 추가
        String title,
        String fileType
) {}
