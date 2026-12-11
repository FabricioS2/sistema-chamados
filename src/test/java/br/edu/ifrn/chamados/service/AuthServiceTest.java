package br.edu.ifrn.chamados.service;

import br.edu.ifrn.chamados.dto.LoginRequest;
import br.edu.ifrn.chamados.dto.LoginResponse;
import br.edu.ifrn.chamados.dto.RegistroRequest;
import br.edu.ifrn.chamados.dto.UsuarioResponse;
import br.edu.ifrn.chamados.mapper.UsuarioMapper;
import br.edu.ifrn.chamados.model.Setor;
import br.edu.ifrn.chamados.model.TipoUsuario;
import br.edu.ifrn.chamados.model.Usuario;
import br.edu.ifrn.chamados.security.JwtService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mapstruct.factory.Mappers;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.security.authentication.AuthenticationManager;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.Authentication;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * Testes do fluxo de autenticação: login via AuthenticationManager e delegação do
 * cadastro público ao service de usuários.
 */
@ExtendWith(MockitoExtension.class)
class AuthServiceTest {

    @Mock
    private AuthenticationManager authenticationManager;
    @Mock
    private JwtService jwtService;
    @Mock
    private UsuarioService usuarioService;

    private final UsuarioMapper usuarioMapper = Mappers.getMapper(UsuarioMapper.class);
    private AuthService service;

    private Usuario carlos;

    @BeforeEach
    void preparar() {
        service = new AuthService(authenticationManager, jwtService, usuarioService, usuarioMapper);
        carlos = new Usuario("Carlos Pereira", "carlos@ifrn.edu.br", "2015001122", TipoUsuario.TECNICO,
                new Setor("COTIC", "COTIC"));
        carlos.setId(4L);
        carlos.setSenha("$2a$10$hash");
    }

    @Test
    @DisplayName("login autentica, emite JWT e devolve os dados do usuário sem senha")
    void login() {
        Authentication autenticado = UsernamePasswordAuthenticationToken.authenticated(
                carlos, null, carlos.getAuthorities());
        when(authenticationManager.authenticate(any(UsernamePasswordAuthenticationToken.class)))
                .thenReturn(autenticado);
        when(jwtService.gerarToken(carlos)).thenReturn("jwt-gerado");
        when(jwtService.getExpiracaoEmSegundos()).thenReturn(3600L);

        LoginResponse response = service.login(new LoginRequest(" carlos@ifrn.edu.br ", "senha123"));

        assertThat(response.token()).isEqualTo("jwt-gerado");
        assertThat(response.tipo()).isEqualTo("Bearer");
        assertThat(response.expiraEm()).isEqualTo(3600L);
        assertThat(response.usuarioId()).isEqualTo(4L);
        assertThat(response.nome()).isEqualTo("Carlos Pereira");
        assertThat(response.email()).isEqualTo("carlos@ifrn.edu.br");
        assertThat(response.perfil()).isEqualTo(TipoUsuario.TECNICO);

        verify(authenticationManager).authenticate(any(UsernamePasswordAuthenticationToken.class));
        verify(jwtService).gerarToken(carlos);
    }

    @Test
    @DisplayName("cadastro público delega ao UsuarioService, que cria sempre SOLICITANTE")
    void registrar() {
        UsuarioResponse criado = new UsuarioResponse(9L, "Aluno", "aluno@ifrn.edu.br", "2026001",
                TipoUsuario.SOLICITANTE, true, null, null, null);
        when(usuarioService.registrar(any(RegistroRequest.class))).thenReturn(criado);

        UsuarioResponse response = service.registrar(new RegistroRequest(
                "Aluno", "aluno@ifrn.edu.br", "senha123", "2026001"));

        assertThat(response.id()).isEqualTo(9L);
        assertThat(response.tipo()).isEqualTo(TipoUsuario.SOLICITANTE);
        verify(usuarioService).registrar(any(RegistroRequest.class));
    }
}
