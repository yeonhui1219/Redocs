package io.ssafy.p.k13e109.redocs.notify;

import org.springframework.stereotype.Component;

import java.time.Instant;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.ConcurrentHashMap;

@Component
public class ReviewEventStore {
    private static final long TTL_MS = 5 * 60 * 1000L; // 5분
    private static final class Entry {
        final ReviewReadyEvent event; final long ts;
        Entry(ReviewReadyEvent e) { this.event = e; this.ts = System.currentTimeMillis(); }
    }
    private final Map<String, Entry> byJob = new ConcurrentHashMap<>();

    public void put(ReviewReadyEvent e) {
        byJob.put(e.jobId(), new Entry(e));
    }
    public Optional<ReviewReadyEvent> getIfFresh(String jobId) {
        Entry ent = byJob.get(jobId);
        if (ent == null) return Optional.empty();
        if (System.currentTimeMillis() - ent.ts > TTL_MS) { byJob.remove(jobId); return Optional.empty(); }
        return Optional.of(ent.event);
    }
    public void purge(String jobId) { byJob.remove(jobId); }
}
