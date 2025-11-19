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

    /** OnlyOffice가 먼저 보내는 HEAD */
    @RequestMapping(value = "/file/{jobId}", method = RequestMethod.HEAD)
    public void head(@PathVariable String jobId, HttpServletResponse resp) {
        fileService.writeHead(jobId, resp);
    }

    /** GET / RANGE */
    @GetMapping("/file/{jobId}")
    public void download(@PathVariable String jobId,
                         @RequestHeader(value = "Range", required = false) String range,
                         HttpServletResponse resp) {
        try {
            fileService.stream(jobId, range, resp);
        } catch (IllegalArgumentException e) {
            log.warn("download failed: {}", e.getMessage());
            resp.setStatus(HttpStatus.NOT_FOUND.value());
        } catch (Exception e) {
            log.error("download failed", e);
            resp.setStatus(HttpStatus.INTERNAL_SERVER_ERROR.value());
        }
    }
}
