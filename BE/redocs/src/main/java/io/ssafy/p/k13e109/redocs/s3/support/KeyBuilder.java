package io.ssafy.p.k13e109.redocs.s3.support;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.text.Normalizer;

@Component
public class KeyBuilder {

    @Value("${app.s3.prefix.raw:raw}")
    private String rawPrefix;

    /** 회사명 → slug (한글 허용, / \ 공백 등만 안전 치환) */
    public String toCompanySlug(String raw) {
        if (raw == null) return "company";
        String s = raw.trim();
        if (s.isEmpty()) return "company";

        s = Normalizer.normalize(s, Normalizer.Form.NFC);
        s = s.replaceAll("[/\\\\]+", "-");  // 폴더 구분자 방지
        s = s.replaceAll("[\\?#%&+]+", "-");
        s = s.replaceAll("\\s+", "-");
        s = s.replaceAll("-{2,}", "-").replaceAll("(^-|-$)", "");
        if (s.isBlank()) s = "company";
        if (s.length() > 64) s = s.substring(0, 64);
        return s;
    }

    //키 규칙: 'raw/{type(report|news|official)}/{companySlug}/{jobId}/{fileId}'
    public String rawKey(String type, String companySlug, String jobId, String fileId) {
        String t = (type == null ? "report" : type.trim().toLowerCase());
        String c = toCompanySlug(companySlug);
        return String.format("%s/%s/%s/%s/%s", rawPrefix, t, c, jobId, fileId);
    }

    /** rendered/{type}/{companySlug}/{jobId}/rendered.docx */
    public String renderedKey(String type, String companySlug, String jobId) {
        String t = type == null ? "report" : type.trim().toLowerCase();
        String c = toCompanySlug(companySlug);
        return "rendered/%s/%s/%s/rendered.docx".formatted(t, c, jobId);
    }

    /** ✅ review/{type}/{companySlug}/{jobId}/review.json */
    public String reviewKey(String type, String companySlug, String jobId) {
        String t = normType(type);
        String c = toCompanySlug(companySlug);
        return "review/%s/%s/%s/review.json".formatted(t, c, jobId);
    }

    /** ✅ final/{type}/{companySlug}/{jobId}/final.json */
    public String finalKey(String type, String companySlug, String jobId) {
        String t = normType(type);
        String c = toCompanySlug(companySlug);
        return "final/%s/%s/%s/final.json".formatted(t, c, jobId);
    }

    private String normType(String in) {
        String t = in == null ? "" : in.trim().toLowerCase();
        if (t.equals("report") || t.equals("news") || t.equals("official")) return t;
        return "report";
    }
}
