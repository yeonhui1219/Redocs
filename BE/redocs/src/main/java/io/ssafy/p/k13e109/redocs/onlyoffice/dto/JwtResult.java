package io.ssafy.p.k13e109.redocs.onlyoffice.dto;

import lombok.Getter;
import lombok.RequiredArgsConstructor;

/**
 * JwtService가 생성한 토큰과 사용자 정보를 담는 DTO
 */
 @Getter @RequiredArgsConstructor
public class JwtResult {
    private final String token;
    private final String userId;
    private final String userName;
}
