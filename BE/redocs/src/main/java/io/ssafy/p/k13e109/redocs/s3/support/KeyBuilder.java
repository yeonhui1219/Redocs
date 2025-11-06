package io.ssafy.p.k13e109.redocs.s3.support;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Component
public class KeyBuilder {

    @Value("${app.s3.prefix.raw:raw}")
    private String rawPrefix;

    public String rawKey(String jobId, String fileId, String filename) {
        String slug = toSlug(filename);
        return String.format("%s/%s/%s-%s", rawPrefix, jobId, fileId, slug);
    }

    private String toSlug(String name) {
        // 공백/특수문자 치환 및 과도한 길이 컷
        String sanitized = name.replaceAll("[^a-zA-Z0-9._-]", "_");
        if (sanitized.length() > 200) {
            String ext = "";
            int dot = sanitized.lastIndexOf('.');
            if (dot > 0) { ext = sanitized.substring(dot); }
            sanitized = sanitized.substring(0, 200 - ext.length()) + ext;
        }
        return sanitized;
    }
}
