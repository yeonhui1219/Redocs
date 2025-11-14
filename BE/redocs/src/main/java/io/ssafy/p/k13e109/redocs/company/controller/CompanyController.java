package io.ssafy.p.k13e109.redocs.company.controller;

import io.ssafy.p.k13e109.redocs.company.dto.CompanyListItem;
import io.ssafy.p.k13e109.redocs.company.service.CompanyQueryService;
import io.swagger.v3.oas.annotations.Operation;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/company")
@RequiredArgsConstructor
public class CompanyController {

    private final CompanyQueryService companyQueryService;

    @Operation(summary = "규칙 보유 회사 목록",
            description = "has_report_rule=true 이면서 display_name 중복을 최신(updated_at DESC, id DESC) 1건으로 압축한 리스트")
    @GetMapping("/list")
    public List<CompanyListItem> list() {
        return companyQueryService.listDistinctLatestWithRule();
    }
}
