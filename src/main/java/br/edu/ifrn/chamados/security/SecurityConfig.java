package br.edu.ifrn.chamados.security;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.boot.web.servlet.FilterRegistrationBean;
import org.springframework.http.HttpMethod;
import org.springframework.security.authentication.AuthenticationManager;
import org.springframework.security.authentication.ProviderManager;
import org.springframework.security.authentication.dao.DaoAuthenticationProvider;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configuration.EnableWebSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter;

/**
 * Configuracao de autenticacao e autorizacao.
 *
 * <p>A API e <b>stateless</b>: nenhuma sessao HTTP e criada, CSRF fica desabilitado
 * (nao ha cookies) e cada requisicao e autenticada pelo filtro JWT. As regras por URL
 * definem o perfil minimo de cada recurso; as regras de negocio e de posse continuam
 * nos services. {@code @EnableMethodSecurity} habilita o {@code @PreAuthorize} usado
 * em alguns controllers.</p>
 */
@Configuration
@EnableWebSecurity
@EnableMethodSecurity
public class SecurityConfig {

    @Bean
    public PasswordEncoder passwordEncoder() {
        return new BCryptPasswordEncoder();
    }

    @Bean
    public AuthenticationManager authenticationManager(UsuarioDetailsService usuarioDetailsService,
                                                       PasswordEncoder passwordEncoder) {
        DaoAuthenticationProvider provider = new DaoAuthenticationProvider(usuarioDetailsService);
        provider.setPasswordEncoder(passwordEncoder);
        return new ProviderManager(provider);
    }

    /**
     * Impede o Spring Boot de registrar o filtro JWT também como filtro de servlet
     * fora da cadeia do Spring Security. Ele deve rodar somente no lugar definido em
     * {@code addFilterBefore}, uma única vez por requisição.
     */
    @Bean
    public FilterRegistrationBean<JwtAuthenticationFilter> jwtFilterRegistration(
            JwtAuthenticationFilter jwtAuthenticationFilter) {
        FilterRegistrationBean<JwtAuthenticationFilter> registration =
                new FilterRegistrationBean<>(jwtAuthenticationFilter);
        registration.setEnabled(false);
        return registration;
    }

    @Bean
    public SecurityFilterChain securityFilterChain(HttpSecurity http,
                                                   JwtAuthenticationFilter jwtAuthenticationFilter,
                                                   RestAuthenticationEntryPoint authenticationEntryPoint,
                                                   RestAccessDeniedHandler accessDeniedHandler) throws Exception {
        http
                .csrf(csrf -> csrf.disable())
                .sessionManagement(session -> session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
                .exceptionHandling(handling -> handling
                        .authenticationEntryPoint(authenticationEntryPoint)
                        .accessDeniedHandler(accessDeniedHandler))
                .authorizeHttpRequests(auth -> auth
                        // Publicos: somente cadastro e login (POST). O /error precisa ser liberado para o dispatch de erros.
                        .requestMatchers(HttpMethod.POST, "/auth/registrar", "/auth/login").permitAll()
                        .requestMatchers("/error").permitAll()

                        // Cadastros basicos: escrita somente ADMIN; leitura para qualquer usuario autenticado.
                        .requestMatchers(HttpMethod.POST, "/setores/**", "/categorias/**").hasRole("ADMIN")
                        .requestMatchers(HttpMethod.PUT, "/setores/**", "/categorias/**").hasRole("ADMIN")
                        .requestMatchers(HttpMethod.DELETE, "/setores/**", "/categorias/**").hasRole("ADMIN")

                        // O dono (ou ADMIN) consulta os chamados de um usuario; o service valida a posse.
                        .requestMatchers(HttpMethod.GET, "/usuarios/*/chamados").authenticated()
                        // Demais operacoes de usuarios sao administrativas.
                        .requestMatchers("/usuarios/**").hasRole("ADMIN")

                        // Chamados: autenticado; o perfil e a posse sao validados no service/@PreAuthorize.
                        .anyRequest().authenticated())
                .addFilterBefore(jwtAuthenticationFilter, UsernamePasswordAuthenticationFilter.class);

        return http.build();
    }
}
