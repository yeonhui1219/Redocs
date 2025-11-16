package io.ssafy.p.k13e109.redocs.onlyoffice.service;

import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.io.Decoders;
import io.jsonwebtoken.security.Keys;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import javax.crypto.SecretKey;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Date;
import java.util.Map;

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

    public String signForViewer(String docKey, String s3Key) {
        var now = Instant.now();
        var exp = now.plusSeconds(expiresSec);

        // OnlyOffice가 기대하는 중첩된 'document' 클레임 구조 생성
        Map<String, Object> documentClaims = Map.of(
                "key", docKey,
                "url", s3Key // s3Key를 document URL로 사용하거나, 필요에 따라 다른 필드명 사용
        );

        Map<String,Object> claims = Map.of(
                "document", documentClaims, // 'document' 객체 아래에 중첩
                "role", "viewer"
        );

        return Jwts.builder()
                .subject("anonymous")
                .issuer("redocs-backend")
                .audience().add("onlyoffice-viewer").and()
                .claims(claims)
                .issuedAt(Date.from(now))
                .expiration(Date.from(exp))
                .signWith(key, Jwts.SIG.HS256)   // ✅ JJWT 0.12.x 스타일
                .compact();
    }

    public int expiresSec() { return expiresSec; }
}
