package io.ssafy.p.k13e109.redocs.company.service;

import io.ssafy.p.k13e109.redocs.company.dto.CompanyListItem;
import io.ssafy.p.k13e109.redocs.company.repository.CompanyRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

@Service
@RequiredArgsConstructor
public class CompanyQueryService {

    private final CompanyRepository companyRepository;

    @Transactional(readOnly = true)
    public List<CompanyListItem> listDistinctLatestWithRule() {
        return companyRepository.findLatestPerDisplayNameWithRule()
                .stream()
                .map(v -> new CompanyListItem(v.getId(), v.getDisplayName()))
                .toList();
    }
}
