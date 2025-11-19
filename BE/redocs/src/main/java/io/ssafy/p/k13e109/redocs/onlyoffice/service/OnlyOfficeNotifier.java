package io.ssafy.p.k13e109.redocs.onlyoffice.service;

import org.springframework.stereotype.Service;

import io.ssafy.p.k13e109.redocs.notify.OnlyOfficeReadyEvent;
import io.ssafy.p.k13e109.redocs.notify.OnlyOfficeStreamRegistry;
import io.ssafy.p.k13e109.redocs.onlyoffice.dto.OpenDocResponse;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;

/** Job READY 시점에 즉시 presign/JWT를 만들고 SSE로 푸시하는 어댑터 */
@Slf4j
@Service
@RequiredArgsConstructor
public class OnlyOfficeNotifier {

    private final OnlyOfficeResultService resultService;
    private final OnlyOfficeStreamRegistry streamRegistry;

    /**
     * jobId 기준으로 즉시 OpenDocResponse를 만들고, SSE로 푸시한다.
     * verifyS3=false 이므로, 콜백이 왔다면 곧바로 presign을 시도한다.
     */
    public void pushReadyIfPossible(String jobId) {
        try {
            resultService.tryGetByJobId(jobId, /*verifyS3*/ false).ifPresent(resp -> {
                streamRegistry.pushReady(toEvent(jobId, resp));
                log.info("[OnlyOfficeNotifier] pushed onlyoffice_ready for jobId={}", jobId);
            });
        } catch (Exception e) {
            log.warn("[OnlyOfficeNotifier] push skipped. jobId={}, reason={}", jobId, e.toString());
        }
    }

    private OnlyOfficeReadyEvent toEvent(String jobId, OpenDocResponse r) {
        return new OnlyOfficeReadyEvent(
                jobId,
                r.docKey(),
                r.s3Url(),
                r.token(),
                r.expiresInSec(),
                r.tokenExpiresInSec(),
                r.userId(),
                r.userName(),
                r.title(),
                r.fileType()
        );
    }
}
