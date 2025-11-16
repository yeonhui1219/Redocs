package io.ssafy.p.k13e109.redocs.s3.domain;

import io.ssafy.p.k13e109.redocs.s3.model.JobStatus;
import io.ssafy.p.k13e109.redocs.s3.model.ReviewStatus;
import jakarta.persistence.*;
import lombok.*;

import java.time.Instant;

@Entity
@Table(name = "jobs")
@Getter @Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class Job {
    @Id
    private String id;                 // UUID 문자열

    private String ownerId;            // 인증 연동 시 사용
    private String jobName;

    private String companySlug;
    private String docType;

    @Column(name = "rendered_s3_key", length = 1024)
    private String renderedS3Key;       // rendered/{type}/{companySlug}/{jobId}/rendered.docx

    private Integer expectedCount;
    private Integer uploadedCount;

    @Column(name = "review_s3_key")
    private String reviewS3Key;

    @Enumerated(EnumType.STRING)
    @Column(name = "review_status", length = 16)
    private ReviewStatus reviewStatus;

    @Enumerated(EnumType.STRING)
    private JobStatus status;

    private Instant createdAt;
    private Instant updatedAt;

    @PrePersist
    void onCreate() {
        Instant now = Instant.now();
        createdAt = now;
        updatedAt = now;
        if (status == null) status = JobStatus.DRAFT;
        if (expectedCount == null) expectedCount = 0;
        if (uploadedCount == null) uploadedCount = 0;
    }

    @PreUpdate
    void onUpdate() {
        updatedAt = Instant.now();
    }
}
