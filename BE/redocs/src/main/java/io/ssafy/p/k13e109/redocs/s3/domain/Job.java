package io.ssafy.p.k13e109.redocs.s3.domain;

import io.ssafy.p.k13e109.redocs.s3.model.JobStatus;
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

    private int expectedCount;
    private int uploadedCount;

    @Enumerated(EnumType.STRING)
    private JobStatus status;

    private Instant createdAt;
    private Instant updatedAt;

    @PrePersist
    void onCreate() {
        Instant now = Instant.now();
        createdAt = now;
        updatedAt = now;
    }

    @PreUpdate
    void onUpdate() {
        updatedAt = Instant.now();
    }
}
