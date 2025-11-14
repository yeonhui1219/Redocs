package io.ssafy.p.k13e109.redocs.company.domain;

import jakarta.persistence.*;
import lombok.*;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.UpdateTimestamp;

import java.time.Instant;
import java.util.UUID;

@Getter @Setter
@Builder
@NoArgsConstructor @AllArgsConstructor
@Entity
@Table(name = "company", indexes = {
        @Index(name = "ux_company_slug", columnList = "slug", unique = true)
})
public class Company {

    @Id
    @Column(length = 36, nullable = false, updatable = false)
    private String id;

    /** 화면 표시용(Optional). 미지정 시 slug와 동일하게 둘 수 있음 */
    @Column(name = "display_name", length = 128)
    private String displayName;

    /** 회사 식별 슬러그(고유) */
    @Column(name = "slug", length = 128, nullable = false, unique = true)
    private String slug;

    /** 보고서 규칙 파일 존재 여부 */
    @Column(name = "has_report_rule", nullable = false)
    private boolean hasReportRule;

    /** 규칙 파일 경로(S3 key) */
    @Column(name = "report_rule_file_key", length = 255)
    private String reportRuleFileKey;

    @CreationTimestamp
    @Column(name = "created_at", updatable = false)
    private Instant createdAt;

    @UpdateTimestamp
    @Column(name = "updated_at")
    private Instant updatedAt;

    @PrePersist
    void onCreate() {
        if (id == null) id = UUID.randomUUID().toString();
    }
}
