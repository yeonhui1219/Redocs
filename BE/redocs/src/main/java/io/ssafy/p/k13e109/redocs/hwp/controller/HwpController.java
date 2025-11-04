package io.ssafy.p.k13e109.redocs.hwp.controller;

import io.ssafy.p.k13e109.redocs.hwp.dto.HwpDto;
import io.ssafy.p.k13e109.redocs.hwp.service.HwpService;
import org.springframework.http.*;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

import java.nio.charset.StandardCharsets;

@RestController
public class HwpController {

    private final HwpService hwpService;

    public HwpController(HwpService hwpService) {
        this.hwpService = hwpService;
    }

    /**
     * 사용자가 입력한 제목/본문을 받아 한글파일(HWP)을 생성하고 반환
     */
    @PostMapping("/hwp")
    public ResponseEntity<byte[]> generateHwp(@RequestBody HwpDto dto) throws Exception {
        byte[] fileBytes = hwpService.createHwp(dto.getTitle(), dto.getBody());

        HttpHeaders headers = new HttpHeaders();
        // HWP 전용 Content-Type
        headers.setContentType(MediaType.parseMediaType("application/x-hwp"));
        // 한글 파일명 깨짐 방지
        headers.setContentDisposition(ContentDisposition
                .attachment()
                .filename("result.hwp", StandardCharsets.UTF_8)
                .build());
        headers.setContentLength(fileBytes.length);

        return new ResponseEntity<>(fileBytes, headers, HttpStatus.OK);
    }
}
