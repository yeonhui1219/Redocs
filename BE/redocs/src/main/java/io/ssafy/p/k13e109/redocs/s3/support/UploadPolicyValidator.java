package io.ssafy.p.k13e109.redocs.s3.support;

import io.ssafy.p.k13e109.redocs.common.ApiException;
import io.ssafy.p.k13e109.redocs.common.ErrorCodes;
import io.ssafy.p.k13e109.redocs.s3.dto.PresignBatchRequest;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Component
public class UploadPolicyValidator {
    @Value("${app.upload.minCount:10}")
    private int minCount;

    @Value("${app.upload.maxPerFileBytes:52428800}") // 50MB
    private long maxPerFileBytes;

    @Value("${app.upload.maxTotalBytes:1073741824}") // 1GB
    private long maxTotalBytes;
    public void validate(PresignBatchRequest req) {
        // 회사명
        if (req.company() == null || req.company().trim().isEmpty()) {
            throw new ApiException(ErrorCodes.COMPANY_REQUIRED);
        }
        // type (report | news | official)
        String t = req.type() == null ? "" : req.type().trim().toLowerCase();
        if (!(t.equals("report") || t.equals("news") || t.equals("official"))) {
            throw new ApiException(ErrorCodes.TYPE_INVALID);
        }
        // 파일 최소 개수
        if (req.files().size() < minCount) {
            throw new ApiException(ErrorCodes.MIN_FILES_10);
        }

        long total = 0;
        for (var f : req.files()) {
            String name = f.filename();
            if (!name.toLowerCase().endsWith(".docx")) {
                throw new ApiException(ErrorCodes.INVALID_EXTENSION, name);
            }
            if (f.size() <= 0 || f.size() > maxPerFileBytes) {
                throw new ApiException(ErrorCodes.FILE_TOO_LARGE, name + " (" + f.size() + ")");
            }
            total += f.size();
        }
        if (total > maxTotalBytes) {
            throw new ApiException(ErrorCodes.TOTAL_SIZE_EXCEEDED);
        }
    }
}
