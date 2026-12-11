package br.edu.ifrn.chamados.security;

import br.edu.ifrn.chamados.model.Setor;
import br.edu.ifrn.chamados.model.TipoUsuario;
import br.edu.ifrn.chamados.model.Usuario;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * Testes da emissao e validacao do JWT: subject, perfil, assinatura e validade.
 */
class JwtServiceTest {

    private static final String SEGREDO = "segredo-de-teste-com-mais-de-32-bytes-0123456789";

    @Test
    @DisplayName("token leva e-mail no subject e perfil, e valida para o mesmo usuario")
    void geraEValidaToken() {
        JwtService jwtService = new JwtService(SEGREDO, 3_600_000);
        Usuario usuario = new Usuario("Carlos", "carlos@ifrn.edu.br", "123", TipoUsuario.TECNICO,
                new Setor("COTIC", "COTIC"));

        String token = jwtService.gerarToken(usuario);

        assertThat(jwtService.extrairEmail(token)).isEqualTo("carlos@ifrn.edu.br");
        assertThat(jwtService.tokenValido(token, usuario)).isTrue();
        assertThat(jwtService.getExpiracaoEmSegundos()).isEqualTo(3600);
    }

    @Test
    @DisplayName("token nao vale para outro usuario")
    void tokenNaoValeParaOutroUsuario() {
        JwtService jwtService = new JwtService(SEGREDO, 3_600_000);
        Usuario carlos = new Usuario("Carlos", "carlos@ifrn.edu.br", "123", TipoUsuario.TECNICO, null);
        Usuario maria = new Usuario("Maria", "maria@ifrn.edu.br", "456", TipoUsuario.SOLICITANTE, null);

        String token = jwtService.gerarToken(carlos);

        assertThat(jwtService.tokenValido(token, maria)).isFalse();
    }

    @Test
    @DisplayName("segredo com menos de 256 bits e rejeitado na inicializacao")
    void segredoCurtoERejeitado() {
        assertThatThrownBy(() -> new JwtService("curto", 3_600_000))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("JWT_SECRET");
    }

    @Test
    @DisplayName("expiracao invalida e rejeitada na inicializacao")
    void expiracaoInvalidaERejeitada() {
        assertThatThrownBy(() -> new JwtService(SEGREDO, 0))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("JWT_EXPIRATION");
    }
}
