package io.ssafy.p.k13e109.redocs.company.service;

import io.ssafy.p.k13e109.redocs.company.domain.Company;
import io.ssafy.p.k13e109.redocs.company.repository.CompanyRepository;
import io.ssafy.p.k13e109.redocs.s3.support.KeyBuilder;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Company 정보 관리
 * - 보고서(docType=report)일 경우, finalKey(type, companySlug, jobId)를
 *   report_rule_file_key 컬럼에 저장하고 has_report_rule=true 로 마크합니다.
 *
 *   ※ 더 이상 report-rule-key-format 이나 S3 HEAD 체크를 사용하지 않습니다.
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class CompanyService {

    private final CompanyRepository companyRepository;
    private final KeyBuilder keyBuilder;

    @Transactional
    public Company upsertBySlug(String companySlug, String displayNameIfNew) {
        return companyRepository.findBySlug(companySlug)
                .orElseGet(() -> companyRepository.save(
                        Company.builder()
                                .slug(companySlug)
                                .displayName(displayNameIfNew != null ? displayNameIfNew : companySlug)
                                .hasReportRule(false)
                                .reportRuleFileKey(null)
                                .build()
                ));
    }

    /**
     * docType=report 인 경우:
     * - final/{type}/{companySlug}/{jobId}/final.json 경로를 생성하여
     *   company.report_rule_file_key 에 저장
     * - company.has_report_rule = true 로 갱신
     *
     * docType!=report 인 경우:
     * - 아무 변경 없이 upsert 결과만 반환
     */
    @Transactional
    public Company syncReportRuleFromFinalKey(String docType, String companySlug, String jobId) {
        Company company = upsertBySlug(companySlug, companySlug);

        if (!"report".equalsIgnoreCase(docType)) {
            // news 등은 변경 없이 반환
            return company;
        }

        // ✅ finalKey를 그대로 report_rule_file_key 에 저장
        String finalKey = keyBuilder.finalKey(docType, companySlug, jobId);
        company.setHasReportRule(true);
        company.setReportRuleFileKey(finalKey);

        return companyRepository.save(company);
    }
}
