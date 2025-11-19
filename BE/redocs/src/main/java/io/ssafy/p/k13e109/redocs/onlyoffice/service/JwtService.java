package io.ssafy.p.k13e109.redocs.onlyoffice.service;

import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Date;
import java.util.Map; // ◀◀◀ [추가] DTO 패키지의 JwtResult를 임포트
import java.util.UUID;

import javax.crypto.SecretKey;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.io.Decoders;
import io.jsonwebtoken.security.Keys;
import io.ssafy.p.k13e109.redocs.onlyoffice.dto.JwtResult;

@Service
public class JwtService {

    private final SecretKey key;
    private final int expiresSec;

    public JwtService(
            @Value("${app.jwt.secret}") String secret,                  // 예: base64:xxx 또는 긴 평문
            @Value("${app.jwt.expires-sec:900}") int expiresSec
    ) {
        this.key = resolveKey(secret);
        this.expiresSec = expiresSec;
    }

    private SecretKey resolveKey(String secret) {
        if (secret == null || secret.isBlank()) {
            throw new IllegalStateException("app.jwt.secret is empty. Provide a 256-bit key.");
        }
        byte[] bytes;
        if (secret.startsWith("base64:")) {
            bytes = Decoders.BASE64.decode(secret.substring("base64:".length()).trim());
        } else {
            bytes = secret.getBytes(StandardCharsets.UTF_8);
        }
        if (bytes.length < 32) { // 256-bit 미만
            throw new IllegalStateException(
                    "JWT secret must be at least 256 bits (32 bytes). " +
                            "Use a base64 key like 'base64:<44-char>' or a long plain text (>=32 ASCII chars)."
            );
        }
        return Keys.hmacShaKeyFor(bytes);
    }

    public JwtResult signForViewer(String docKey, String s3Url, String title) {
        var now = Instant.now();
        var exp = now.plusSeconds(expiresSec);

        // 랜덤 사용자 정보 생성
        String userId = UUID.randomUUID().toString();
        String userName = "User-" + userId.substring(0, 8);

        // OnlyOffice가 기대하는 중첩된 'document' 클레임 구조 생성
        Map<String, Object> documentClaims = Map.of(
                "key", docKey,
                "url", s3Url,
                "title", title // Add this line
        );

        // 프론트가 전달하는 config와 동일한 구조를 만들어줍니다.
        Map<String, Object> editorConfigClaims = Map.of(
                "mode", "edit", // "edit" 또는 "view"
                "user", Map.of("id", userId, "name", userName), // 생성된 랜덤 유저 정보 사용
                "callbackUrl", "https://redocs.co.kr/api/onlyoffice/callback"
        );

        Map<String,Object> claims = Map.of(
                "document", documentClaims,
                "editorConfig", editorConfigClaims, // <--- editorConfig를 토큰 페이로드에 추가
                "role", "viewer"
        );

        String token = Jwts.builder()
                .subject("anonymous")
                .issuer("redocs-backend")
                .audience().add("onlyoffice-viewer").and()
                .claims(claims)
                .issuedAt(Date.from(now))
                .expiration(Date.from(exp))
                .signWith(key, Jwts.SIG.HS256)   // ✅ JJWT 0.12.x 스타일
                .compact();

        return new JwtResult(token, userId, userName);
    }

    public int expiresSec() { return expiresSec; }
}