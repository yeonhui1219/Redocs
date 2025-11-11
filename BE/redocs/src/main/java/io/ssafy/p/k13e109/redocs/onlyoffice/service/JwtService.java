package io.ssafy.p.k13e109.redocs.onlyoffice.service;

import io.jsonwebtoken.Jwts;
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

    public JwtService(@Value("${app.jwt.secret}") String secret,
                      @Value("${app.jwt.expires-sec:900}") int expiresSec) {
        this.key = Keys.hmacShaKeyFor(secret.getBytes(StandardCharsets.UTF_8));
        this.expiresSec = expiresSec;
    }

    public String signForViewer(String docKey, String s3Key) {
        Instant now = Instant.now();
        Instant exp = now.plusSeconds(expiresSec);
        Map<String,Object> claims = Map.of("docKey", docKey, "s3Key", s3Key, "role", "viewer");
        return Jwts.builder()
                .subject("anonymous")
                .issuer("redocs-backend")
                .audience().add("onlyoffice-viewer").and()
                .claims(claims)
                .issuedAt(Date.from(now))
                .expiration(Date.from(exp))
                .signWith(key)  // HS256
                .compact();
    }

    public int expiresSec() { return expiresSec; }
}
