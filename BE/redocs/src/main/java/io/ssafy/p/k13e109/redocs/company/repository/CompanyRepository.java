package io.ssafy.p.k13e109.redocs.company.repository;

import io.ssafy.p.k13e109.redocs.company.domain.Company;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;

import java.util.List;
import java.util.Optional;

public interface CompanyRepository extends JpaRepository<Company, String> {

    Optional<Company> findBySlug(String slug);

    /**
     * MySQL 8+/H2: 윈도우 함수로 display_name별 최신 1건만 선택
     * has_report_rule = 1 (true) 조건 포함
     */
    @Query(value = """
        SELECT id, display_name AS displayName
        FROM (
            SELECT
                id,
                display_name,
                ROW_NUMBER() OVER (
                    PARTITION BY display_name
                    ORDER BY updated_at DESC, id DESC
                ) AS rn
            FROM company
            WHERE has_report_rule = 1
        ) t
        WHERE t.rn = 1
        ORDER BY display_name ASC
        """, nativeQuery = true)
    List<CompanyListView> findLatestPerDisplayNameWithRule();

    /** 네이티브 프로젝션 매핑용 인터페이스 */
    interface CompanyListView {
        String getId();
        String getDisplayName();
    }
}
