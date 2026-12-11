package br.edu.ifrn.chamados.security;

import br.edu.ifrn.chamados.model.Usuario;
import io.jsonwebtoken.Claims;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.security.core.userdetails.UserDetails;
import org.springframework.stereotype.Service;

import javax.crypto.SecretKey;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Date;

/**
 * Emissao e validacao dos tokens JWT da API.
 *
 * <p>O token leva o e-mail do usuario no {@code subject}, o perfil em {@code perfil},
 * a data de emissao e a data de expiracao. A chave de assinatura e o tempo de validade
 * vem exclusivamente de variaveis de ambiente ({@code JWT_SECRET} e
 * {@code JWT_EXPIRATION}); nenhum segredo fica no codigo.</p>
 */
@Service
public class JwtService {

    private static final int TAMANHO_MINIMO_CHAVE = 32;

    private final SecretKey chave;
    private final long expiracaoMs;

    public JwtService(@Value("${api.jwt.secret}") String segredo,
                      @Value("${api.jwt.expiracao-ms}") long expiracaoMs) {
        if (segredo == null || segredo.getBytes(StandardCharsets.UTF_8).length < TAMANHO_MINIMO_CHAVE) {
            throw new IllegalStateException(
                    "JWT_SECRET deve ter pelo menos %d bytes (256 bits) para assinar tokens HS256."
                            .formatted(TAMANHO_MINIMO_CHAVE));
        }
        if (expiracaoMs <= 0) {
            throw new IllegalStateException("JWT_EXPIRATION deve ser um numero positivo de milissegundos.");
        }
        this.chave = Keys.hmacShaKeyFor(segredo.getBytes(StandardCharsets.UTF_8));
        this.expiracaoMs = expiracaoMs;
    }

    /** Gera o token com subject = e-mail, perfil, emissao e expiracao. */
    public String gerarToken(Usuario usuario) {
        Instant agora = Instant.now();
        return Jwts.builder()
                .subject(usuario.getEmail())
                .claim("perfil", usuario.getTipo().name())
                .claim("nome", usuario.getNome())
                .issuedAt(Date.from(agora))
                .expiration(Date.from(agora.plusMillis(expiracaoMs)))
                .signWith(chave)
                .compact();
    }

    public String extrairEmail(String token) {
        return lerClaims(token).getSubject();
    }

    /** Valida assinatura, expiracao e se o token pertence ao usuario carregado. */
    public boolean tokenValido(String token, UserDetails usuario) {
        try {
            Claims claims = lerClaims(token);
            return claims.getSubject().equalsIgnoreCase(usuario.getUsername())
                    && claims.getExpiration().after(new Date());
        } catch (RuntimeException ex) {
            return false;
        }
    }

    public long getExpiracaoEmSegundos() {
        return expiracaoMs / 1000;
    }

    private Claims lerClaims(String token) {
        return Jwts.parser()
                .verifyWith(chave)
                .build()
                .parseSignedClaims(token)
                .getPayload();
    }
}
