package io.ssafy.p.k13e109.redocs.s3.repository;

import io.ssafy.p.k13e109.redocs.s3.domain.JobFile;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface JobFileRepository extends JpaRepository<JobFile, String> {
    List<JobFile> findByJobId(String jobId);
}
