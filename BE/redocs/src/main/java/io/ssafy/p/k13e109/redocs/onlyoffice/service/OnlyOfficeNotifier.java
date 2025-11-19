package io.ssafy.p.k13e109.redocs.onlyoffice.service;

import io.ssafy.p.k13e109.redocs.notify.OnlyOfficeReadyEvent;
import io.ssafy.p.k13e109.redocs.notify.OnlyOfficeStreamRegistry;
import io.ssafy.p.k13e109.redocs.onlyoffice.dto.JwtResult;
import io.ssafy.p.k13e109.redocs.onlyoffice.dto.OpenDocResponse;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

/**
 * Job READY 시점에 즉시 JWT + 프록시 URL을 만들고,
 * SSE(onlyoffice_ready) 이벤트로 프론트에 푸시하는 어댑터.
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class OnlyOfficeNotifier {

    private final OnlyOfficeResultService resultService;
    private final OnlyOfficeStreamRegistry streamRegistry;
    private final JwtService jwtService;

    /**
     * 공개 베이스 URL (예: https://redocs.co.kr/api)
     * 비워두면 상대경로(/onlyoffice/file/{jobId})로 내려감.
     */
    @Value("${app.server.base-url:}")
    private String serverBaseUrl;

    /** 프록시 URL 생성: {base}/onlyoffice/file/{jobId} */
    private String proxyUrlFor(String jobId) {
        String base = serverBaseUrl == null ? "" : serverBaseUrl.trim();
        if (base.endsWith("/")) {
            base = base.substring(0, base.length() - 1);
        }
        return base + "/onlyoffice/file/" + jobId;
    }

    /**
     * jobId 기준으로 OpenDocResponse를 조회하고,
     * 프록시 URL 기준으로 새 JWT 를 생성한 뒤,
     * SSE 이벤트(onlyoffice_ready)를 푸시한다.
     */
    public void pushReadyIfPossible(String jobId) {
        try {
            resultService.tryGetByJobId(jobId, /* verifyS3 */ false)
                    .ifPresent(r -> pushEvent(jobId, r));
        } catch (Exception e) {
            log.warn("[OnlyOfficeNotifier] push skipped. jobId={}, reason={}", jobId, e.toString());
        }
    }

    private void pushEvent(String jobId, OpenDocResponse r) {
        // 1) 프록시 URL 생성 (S3 프리사인드 URL 대신 이걸 사용)
        String fileUrl = proxyUrlFor(jobId);

        // 2) 프록시 URL 기준으로 JWT 새로 생성
        JwtResult jwt = jwtService.signForViewer(r.docKey(), fileUrl, r.title());

        // 3) SSE 이벤트 Payload 구성
        OnlyOfficeReadyEvent evt = new OnlyOfficeReadyEvent(
                jobId,
                r.docKey(),
                fileUrl,                      // ✅ 이제 항상 프록시 URL
                jwt.token(),                  // ✅ 새로 만든 토큰
                r.expiresInSec(),             // 문서 링크 만료 (필요 없으면 jwtService.expiresSec() 로 통일 가능)
                jwtService.expiresSec(),      // 토큰 만료 초
                jwt.userId(),
                jwt.userName(),
                r.title(),
                r.fileType()
        );

        // 4) SSE 푸시
        streamRegistry.pushReady(evt);
        log.info("[OnlyOfficeNotifier] pushed onlyoffice_ready (proxy) jobId={}, url={}", jobId, fileUrl);
    }
}
