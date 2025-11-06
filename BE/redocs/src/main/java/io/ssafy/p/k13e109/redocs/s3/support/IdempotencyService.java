package io.ssafy.p.k13e109.redocs.s3.support;

import io.ssafy.p.k13e109.redocs.common.ApiException;
import io.ssafy.p.k13e109.redocs.common.ErrorCodes;
import org.springframework.stereotype.Component;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 데모용 인메모리 구현.
 * 운영 시 Redis나 DB를 사용하여 만료/락 등을 구현하세요.
 */
@Component
public class IdempotencyService {

    private final Map<String, String> processed = new ConcurrentHashMap<>();

    public void checkOrPut(String key, String marker) {
        if (key == null || key.isBlank()) return;
        String existed = processed.putIfAbsent(key, marker);
        if (existed != null) throw new ApiException(ErrorCodes.IDEMPOTENT_CONFLICT);
    }
}
