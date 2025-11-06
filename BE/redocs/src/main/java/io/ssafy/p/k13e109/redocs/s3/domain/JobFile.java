package io.ssafy.p.k13e109.redocs.s3.domain;

import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.Table;
import lombok.*;

@Entity
@Table(name = "job_files", indexes = {
        @Index(name = "idx_job_files_job", columnList = "jobId")
})
@Getter @Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class JobFile {

    @Id
    private String id;             // fileId (UUID 문자열)

    private String jobId;

    private String originalName;
    private String s3Key;

    private long size;
    private String md5Base64;

    private String status;         // 필요 시(예: UPLOADED 등)
}
