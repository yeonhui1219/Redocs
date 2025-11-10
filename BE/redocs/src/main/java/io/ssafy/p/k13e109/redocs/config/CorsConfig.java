package io.ssafy.p.k13e109.redocs.config;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.CorsConfigurationSource;
import org.springframework.web.cors.UrlBasedCorsConfigurationSource;

import java.util.List;

@Configuration
public class CorsConfig {

    @Bean
    public CorsConfigurationSource corsConfigurationSource() {
        CorsConfiguration config = new CorsConfiguration();

        // FE Origin
        config.setAllowedOrigins(List.of("http://localhost:3000"));

        // 허용 메서드
        config.setAllowedMethods(List.of("GET", "POST", "PUT", "OPTIONS"));

        // 허용 헤더 (preflight 의 Access-Control-Request-Headers 와 일치)
        config.setAllowedHeaders(List.of("Content-Type", "Idempotency-Key"));

        // 필요시 노출 헤더
        // config.setExposedHeaders(List.of("ETag"));

        // preflight 캐시 시간
        config.setMaxAge(86400L);

        UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
        // /api/** 만 열고 싶으면 "/api/**" 로 바꿔도 됨
        source.registerCorsConfiguration("/**", config);
        return source;
    }
}
