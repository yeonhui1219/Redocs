package io.ssafy.p.k13e109.redocs.config;

import io.swagger.v3.oas.annotations.OpenAPIDefinition;
import io.swagger.v3.oas.annotations.info.Info;
import io.swagger.v3.oas.annotations.servers.Server;
import io.swagger.v3.oas.models.Components;
import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.info.Contact;
import io.swagger.v3.oas.models.security.SecurityRequirement;
import io.swagger.v3.oas.models.security.SecurityScheme;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@OpenAPIDefinition(
        info = @Info(title = "redocs API", version = "v1", description = "AI 문서 표준 플랫폼 API"),
        servers = {
                @Server(url = "https://redocs.co.kr/api", description = "Prod"),
                @Server(url = "http://localhost:8081/api", description = "Local")
        }
)
@Configuration
public class SwaggerConfig {

    @Bean
    public OpenAPI openAPI() {
        final String schemeName = "BearerAuth";

        return new OpenAPI()
                .components(new Components().addSecuritySchemes(
                        schemeName, new SecurityScheme()
                                .name(schemeName)
                                .type(SecurityScheme.Type.HTTP)
                                .scheme("bearer")
                                .bearerFormat("JWT")
                ))
                .addSecurityItem(new SecurityRequirement().addList(schemeName))
                .info(new io.swagger.v3.oas.models.info.Info()
                        .title("redocs API")
                        .version("v1")
                        .description("AI 문서 표준 플랫폼 API")
                        .contact(new Contact().name("E109").email("support@redocs.co.kr"))
                );
    }
}
