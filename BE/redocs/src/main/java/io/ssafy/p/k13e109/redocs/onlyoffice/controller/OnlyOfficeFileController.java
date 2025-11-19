package io.ssafy.p.k13e109.redocs.onlyoffice.controller;

import io.ssafy.p.k13e109.redocs.onlyoffice.service.OnlyOfficeFileService;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

@Slf4j
@RestController
@RequiredArgsConstructor
@RequestMapping("/onlyoffice")
public class OnlyOfficeFileController {

    private final OnlyOfficeFileService fileService;

    /**
     * OnlyOffice가 먼저 보내는 HEAD 요청 처리
     * /onlyoffice/file/{jobId}
     */
    @RequestMapping(value = "/file/{jobId}", method = RequestMethod.HEAD)
    public void head(@PathVariable String jobId, HttpServletResponse resp) {
        try {
            fileService.writeHead(jobId, resp);
        } catch (IllegalArgumentException e) {
            log.warn("[OnlyOfficeFileController] HEAD 404: {}", e.getMessage());
            resp.setStatus(HttpStatus.NOT_FOUND.value());
        } catch (Exception e) {
            log.error("[OnlyOfficeFileController] HEAD 500", e);
            resp.setStatus(HttpStatus.INTERNAL_SERVER_ERROR.value());
        }
    }

    /**
     * GET / RANGE 요청 처리
     * /onlyoffice/file/{jobId}
     */
    @GetMapping("/file/{jobId}")
    public void download(@PathVariable String jobId,
                         @RequestHeader(value = "Range", required = false) String range,
                         HttpServletResponse resp) {
        try {
            fileService.stream(jobId, range, resp);
        } catch (IllegalArgumentException e) {
            log.warn("[OnlyOfficeFileController] GET 404: {}", e.getMessage());
            resp.setStatus(HttpStatus.NOT_FOUND.value());
        } catch (Exception e) {
            log.error("[OnlyOfficeFileController] GET 500", e);
            resp.setStatus(HttpStatus.INTERNAL_SERVER_ERROR.value());
        }
    }
}
