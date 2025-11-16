package io.ssafy.p.k13e109.redocs.onlyoffice.support;

import java.security.SecureRandom;

import org.springframework.stereotype.Component;

@Component
public class DocumentKeyGenerator {
    private static final char[] BASE62 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz".toCharArray();
    private static final SecureRandom RND = new SecureRandom();
    public String generate(int len) {
        int n = Math.max(8, Math.min(20, len));
        char[] b = new char[n];
        for (int i = 0; i < n; i++) b[i] = BASE62[RND.nextInt(BASE62.length)];
        return new String(b);
    }
    public String generate() { return generate(16); }
}
