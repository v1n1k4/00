package com.claex.crud.config;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.security.config.Customizer;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter;
import org.springframework.security.web.header.writers.ReferrerPolicyHeaderWriter;
import org.springframework.security.web.header.writers.StaticHeadersWriter;

import com.claex.crud.security.ClaexAuthFilter;

import jakarta.servlet.http.HttpServletResponse;

/**
 * RBAC Server-Side por endpoint + Cabeçalhos HTTP de segurança (CSP, HSTS, nosniff, DENY, COOP/CORP).
 */
@Configuration
@EnableMethodSecurity
public class SecurityConfig {

    public static final String CSP =
            "default-src 'self'; "
            + "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            + "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.jsdelivr.net; "
            + "font-src 'self' data: https://fonts.gstatic.com https://cdn.jsdelivr.net; "
            + "img-src 'self' data: blob: https:; "
            + "media-src 'self' blob:; "
            + "connect-src 'self' https://v1n1k4.github.io; "
            + "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'";

    private final ClaexAuthFilter claexAuthFilter;

    public SecurityConfig(ClaexAuthFilter claexAuthFilter) {
        this.claexAuthFilter = claexAuthFilter;
    }

    @Bean
    public SecurityFilterChain filterChain(HttpSecurity http) throws Exception {
        http
            .csrf(csrf -> csrf.disable())
            .cors(Customizer.withDefaults())
            .addFilterBefore(claexAuthFilter, UsernamePasswordAuthenticationFilter.class)
            .exceptionHandling(ex -> ex
                .authenticationEntryPoint((req, res, authEx) -> {
                    res.setStatus(HttpServletResponse.SC_UNAUTHORIZED);
                    res.setContentType("application/json;charset=UTF-8");
                    res.getWriter().write("{\"erro\":\"Autenticação obrigatória.\"}");
                })
                .accessDeniedHandler((req, res, deniedEx) -> {
                    res.setStatus(HttpServletResponse.SC_FORBIDDEN);
                    res.setContentType("application/json;charset=UTF-8");
                    res.getWriter().write("{\"erro\":\"Acesso negado para o seu perfil.\"}");
                })
            )
            .authorizeHttpRequests(auth -> auth
                // 1) Bloqueia consoles internos / debug / artefatos binários
                .requestMatchers(
                    "/actuator/**", "/swagger-ui/**", "/swagger-ui.html",
                    "/v3/api-docs/**", "/h2-console/**"
                ).denyAll()

                // 2) Rotas exclusivas de ADMINISTRADOR
                .requestMatchers(HttpMethod.GET, "/form_cadastro-html/listar").hasRole("ADMINISTRADOR")
                .requestMatchers(HttpMethod.DELETE, "/form_cadastro-html/deletar/**").hasRole("ADMINISTRADOR")
                .requestMatchers(HttpMethod.POST, "/salas/salvar").hasRole("ADMINISTRADOR")
                .requestMatchers(HttpMethod.PUT, "/salas/**").hasRole("ADMINISTRADOR")
                .requestMatchers(HttpMethod.DELETE, "/salas/**").hasRole("ADMINISTRADOR")
                .requestMatchers(HttpMethod.POST, "/grade/gerargrade/**").hasRole("ADMINISTRADOR")
                .requestMatchers(HttpMethod.POST, "/grade/ia/aprender/**").hasRole("ADMINISTRADOR")
                .requestMatchers(HttpMethod.DELETE, "/grade/ia/regras/**").hasRole("ADMINISTRADOR")
                .requestMatchers(HttpMethod.GET, "/auditoria/listar").hasRole("ADMINISTRADOR")

                // 3) Rotas exclusivas de PROFESSOR ou ADMINISTRADOR
                .requestMatchers("/professor/**").hasAnyRole("PROFESSOR", "ADMINISTRADOR")

                // 4) Rotas que exigem qualquer usuário autenticado (com verificação anti-IDOR no controller)
                .requestMatchers(HttpMethod.PUT, "/form_cadastro-html/atualizar/**").authenticated()
                .requestMatchers(HttpMethod.DELETE, "/login/minha-conta").authenticated()

                // 5) Rotas públicas (login, cadastro forçado para ALUNO, consulta de grades, assets estáticos)
                .anyRequest().permitAll()
            )
            .headers(h -> h
                .contentSecurityPolicy(csp -> csp.policyDirectives(CSP))
                .frameOptions(f -> f.deny())
                .httpStrictTransportSecurity(hsts -> hsts.includeSubDomains(true).maxAgeInSeconds(31536000))
                .referrerPolicy(r -> r.policy(ReferrerPolicyHeaderWriter.ReferrerPolicy.STRICT_ORIGIN_WHEN_CROSS_ORIGIN))
                .addHeaderWriter(new StaticHeadersWriter("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()"))
                .addHeaderWriter(new StaticHeadersWriter("X-Permitted-Cross-Domain-Policies", "none"))
                .addHeaderWriter(new StaticHeadersWriter("Cross-Origin-Opener-Policy", "same-origin"))
                .addHeaderWriter(new StaticHeadersWriter("Cross-Origin-Resource-Policy", "same-origin"))
            )
            .formLogin(form -> form.disable())
            .httpBasic(basic -> basic.disable());

        return http.build();
    }

    @Bean
    public org.springframework.security.core.userdetails.UserDetailsService userDetailsService() {
        return username -> {
            throw new org.springframework.security.core.userdetails.UsernameNotFoundException("Autenticação gerenciada por ClaexAuthFilter.");
        };
    }
}
