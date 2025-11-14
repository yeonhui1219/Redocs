package io.ssafy.p.k13e109.redocs.company.domain;

import jakarta.persistence.*;
import lombok.*;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.UpdateTimestamp;

import java.time.Instant;

@Getter @Setter
@Builder
@NoArgsConstructor @AllArgsConstructor
@Entity
@Table(name = "company", indexes = {
        @Index(name = "ux_company_slug", columnList = "slug", unique = true)
})
public class Company {

    /** ✅ 이제 PK는 외부에서 전달되는 jobId를 그대로 사용 */
    @Id
    @Column(length = 36, nullable = false, updatable = false)
    private String id;  // = jobId

    /** 화면 표시용 (한글 허용) */
    @Column(name = "display_name", length = 128, nullable = false)
    private String displayName;

    /** 회사 식별 슬러그(한글 허용, 고유) */
    @Column(name = "slug", length = 128, nullable = false, unique = true)
    private String slug;

    @Column(name = "has_report_rule", nullable = false)
    private boolean hasReportRule;

    @Column(name = "report_rule_file_key", length = 255)
    private String reportRuleFileKey;

    @CreationTimestamp
    @Column(name = "created_at", updatable = false)
    private Instant createdAt;

    @UpdateTimestamp
    @Column(name = "updated_at")
    private Instant updatedAt;
}
