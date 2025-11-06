package io.ssafy.p.k13e109.redocs.s3.repository;

import io.ssafy.p.k13e109.redocs.s3.domain.Job;
import org.springframework.data.jpa.repository.JpaRepository;

public interface JobRepository extends JpaRepository<Job, String> {
}
