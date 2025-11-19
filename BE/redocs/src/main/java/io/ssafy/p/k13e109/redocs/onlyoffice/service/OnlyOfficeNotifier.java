package io.ssafy.p.k13e109.redocs.onlyoffice.service;

import io.ssafy.p.k13e109.redocs.notify.OnlyOfficeReadyEvent;
import io.ssafy.p.k13e109.redocs.notify.OnlyOfficeStreamRegistry;
import io.ssafy.p.k13e109.redocs.onlyoffice.dto.OpenDocResponse;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

/** Job READY 시점에 즉시 presign/JWT를 만들고 SSE로 푸시하는 어댑터 */
@Slf4j
@Service
@RequiredArgsConstructor
public class OnlyOfficeNotifier {

    private final OnlyOfficeResultService resultService;
    private final OnlyOfficeStreamRegistry streamRegistry;

    /**
     * 공개 베이스 URL (예: https://redocs.co.kr/api)
     * 비워두면 상대경로(/onlyoffice/file/{jobId})로 내려갑니다.
     */
    @Value("${app.server.base-url:}")
    private String serverBaseUrl;

    /** 프록시 URL 생성: {base}/onlyoffice/file/{jobId} */
    private String proxyUrlFor(String jobId) {
        String base = serverBaseUrl == null ? "" : serverBaseUrl.trim();
        if (base.endsWith("/")) base = base.substring(0, base.length() - 1);
        return base + "/onlyoffice/file/" + jobId;
    }

    /**
     * jobId 기준으로 즉시 OpenDocResponse를 만들고, SSE로 푸시한다.
     * verifyS3=false 이므로, 콜백이 왔다면 곧바로 presign을 시도한다.
     * ✅ 여기서 S3 presigned URL 대신 프록시 URL을 내려보낸다.
     */
    public void pushReadyIfPossible(String jobId) {
        try {
            resultService.tryGetByJobId(jobId, /*verifyS3*/ false).ifPresent(r -> {
                // 프록시 URL로 치환해서 이벤트 구성 (필드명은 그대로 s3Url에 담아 보냄)
                String proxyUrl = proxyUrlFor(jobId);
                OnlyOfficeReadyEvent evt = new OnlyOfficeReadyEvent(
                        jobId,
                        r.docKey(),
                        proxyUrl,                  // <-- 기존 r.s3Url() 대신 프록시 URL
                        r.token(),
                        r.expiresInSec(),
                        r.tokenExpiresInSec(),
                        r.userId(),
                        r.userName(),
                        r.title(),
                        r.fileType()
                );

                streamRegistry.pushReady(evt);
                log.info("[OnlyOfficeNotifier] pushed onlyoffice_ready (proxy) jobId={}, url={}", jobId, proxyUrl);
            });
        } catch (Exception e) {
            log.warn("[OnlyOfficeNotifier] push skipped. jobId={}, reason={}", jobId, e.toString());
        }
    }
}
