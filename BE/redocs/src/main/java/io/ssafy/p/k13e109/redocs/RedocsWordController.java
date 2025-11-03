package io.ssafy.p.k13e109.redocs;

import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.nio.charset.StandardCharsets;

@RestController
// /api(컨텍스트 경로)가 있어도, 둘 다 허용하도록 매핑
@RequestMapping({"/word", "/api/word"})
public class RedocsWordController {

    private final RedocsWordService service;
    public RedocsWordController(RedocsWordService service) { this.service = service; }

    // 간단 핑
    @GetMapping({"/ping", "/ping/"})
    public String ping() { return "ok"; }

    // JSON → DOCX 파일 반환
    @PostMapping(value = {"/render", "/render/"},
            consumes = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<byte[]> render(@RequestBody byte[] body) throws Exception {
        byte[] docx = service.renderDocx(body);

        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.parseMediaType(
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document"));
        headers.setContentDisposition(ContentDisposition.attachment()
                .filename("report.docx", StandardCharsets.UTF_8).build());

        return ResponseEntity.ok().headers(headers).body(docx);
    }

    // 디버그: 렌더만 시도하고, 실패해도 200 OK + 에러문자열 반환
    @PostMapping(value = {"/render-debug", "/render-debug/"},
            consumes = MediaType.APPLICATION_JSON_VALUE,
            produces = MediaType.TEXT_PLAIN_VALUE)
    public ResponseEntity<String> renderDebug(@RequestBody byte[] body) {
        try {
            service.renderDocx(body); // 파일은 내리지 않고 성공 여부만 체크
            return ResponseEntity.ok("OK: render passed");
        } catch (Exception e) {
            e.printStackTrace();
            return ResponseEntity.ok("ERROR: " + e.getClass().getName()
                    + " - " + String.valueOf(e.getMessage()));
        }
    }
}
