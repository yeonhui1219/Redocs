package io.ssafy.p.k13e109.redocs.company.repository;

import io.ssafy.p.k13e109.redocs.company.domain.Company;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.Optional;

public interface CompanyRepository extends JpaRepository<Company, String> {
    Optional<Company> findBySlug(String slug);
}
