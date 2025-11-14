package io.ssafy.p.k13e109.redocs.company.service;

import io.ssafy.p.k13e109.redocs.company.domain.Company;
import io.ssafy.p.k13e109.redocs.company.repository.CompanyRepository;
import io.ssafy.p.k13e109.redocs.s3.support.KeyBuilder;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@RequiredArgsConstructor
public class CompanyService {

    private final CompanyRepository companyRepository;
    private final KeyBuilder keyBuilder;

    /**
     * ✅ slug로 조회하고 없으면 jobId를 PK로 사용해 신규 생성
     *  - displayName/slug 모두 한글 허용
     */
    @Transactional
    public Company upsertBySlugWithJobId(String jobId, String companySlugRaw, String displayNameIfNew) {
        String normSlug = keyBuilder.toCompanySlug(companySlugRaw); // 필요 시 정규화, 한글도 그대로 통과 가능하도록 구현돼야 함
        return companyRepository.findBySlug(normSlug)
                .orElseGet(() -> companyRepository.save(
                        Company.builder()
                                .id(jobId) // ✅ PK = jobId
                                .slug(normSlug)
                                .displayName(displayNameIfNew != null ? displayNameIfNew : normSlug)
                                .hasReportRule(false)
                                .reportRuleFileKey(null)
                                .build()
                ));
    }

    /**
     * ✅ docType=report인 경우 finalKey를 report_rule_file_key로 마킹하고 has_report_rule=true
     */
    @Transactional
    public Company syncReportRuleFromFinalKey(String jobId, String docType, String companySlug) {
        Company company = upsertBySlugWithJobId(jobId, companySlug, companySlug);
        if (!"report".equalsIgnoreCase(docType)) return company;

        String finalKey = "final/%s/%s/%s/final.json".formatted(docType.toLowerCase(), company.getSlug(), jobId);
        company.setHasReportRule(true);
        company.setReportRuleFileKey(finalKey);
        return companyRepository.save(company);
    }
}
