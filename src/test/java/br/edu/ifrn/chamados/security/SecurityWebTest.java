package br.edu.ifrn.chamados.security;

import br.edu.ifrn.chamados.controller.AuthController;
import br.edu.ifrn.chamados.controller.ChamadoController;
import br.edu.ifrn.chamados.controller.SetorController;
import br.edu.ifrn.chamados.controller.UsuarioController;
import br.edu.ifrn.chamados.dto.ChamadoResponse;
import br.edu.ifrn.chamados.dto.LoginResponse;
import br.edu.ifrn.chamados.dto.SetorResponse;
import br.edu.ifrn.chamados.model.Prioridade;
import br.edu.ifrn.chamados.model.Setor;
import br.edu.ifrn.chamados.model.StatusChamado;
import br.edu.ifrn.chamados.model.TipoUsuario;
import br.edu.ifrn.chamados.model.Usuario;
import br.edu.ifrn.chamados.service.AuthService;
import br.edu.ifrn.chamados.service.CategoriaService;
import br.edu.ifrn.chamados.service.ChamadoService;
import br.edu.ifrn.chamados.service.SetorService;
import br.edu.ifrn.chamados.service.UsuarioService;
import io.jsonwebtoken.MalformedJwtException;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.context.annotation.ComponentScan;
import org.springframework.context.annotation.FilterType;
import org.springframework.context.annotation.Import;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

import java.time.LocalDateTime;
import java.util.List;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.lenient;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * Testa a cadeia real do Spring Security (filtros habilitados):
 * 401 sem token/inválido, 403 por URL/@PreAuthorize, e acesso permitido por perfil.
 */
@WebMvcTest(
        controllers = {AuthController.class, ChamadoController.class, SetorController.class, UsuarioController.class},
        excludeFilters = @ComponentScan.Filter(
                type = FilterType.ASSIGNABLE_TYPE, classes = JwtAuthenticationFilter.class))
@Import({SecurityConfig.class, JwtAuthenticationFilter.class,
        RestAuthenticationEntryPoint.class, RestAccessDeniedHandler.class})
class SecurityWebTest {

    private static final String TOKEN_ADMIN = "token-admin";
    private static final String TOKEN_SOLICITANTE = "token-solicitante";
    private static final String TOKEN_TECNICO = "token-tecnico";

    @Autowired
    private MockMvc mockMvc;

    @MockitoBean
    private AuthService authService;
    @MockitoBean
    private ChamadoService chamadoService;
    @MockitoBean
    private SetorService setorService;
    @MockitoBean
    private CategoriaService categoriaService;
    @MockitoBean
    private UsuarioService usuarioService;
    @MockitoBean
    private JwtService jwtService;
    @MockitoBean
    private UsuarioDetailsService usuarioDetailsService;

    @BeforeEach
    void prepararTokens() {
        Usuario admin = usuario(8L, "admin@ifrn.edu.br", TipoUsuario.ADMIN, null);
        Usuario solicitante = usuario(1L, "maria@ifrn.edu.br", TipoUsuario.SOLICITANTE, null);
        Usuario tecnico = usuario(4L, "carlos@ifrn.edu.br", TipoUsuario.TECNICO,
                new Setor("COTIC", "COTIC"));

        lenient().when(jwtService.extrairEmail(TOKEN_ADMIN)).thenReturn(admin.getEmail());
        lenient().when(jwtService.extrairEmail(TOKEN_SOLICITANTE)).thenReturn(solicitante.getEmail());
        lenient().when(jwtService.extrairEmail(TOKEN_TECNICO)).thenReturn(tecnico.getEmail());
        lenient().when(usuarioDetailsService.loadUserByUsername(admin.getEmail())).thenReturn(admin);
        lenient().when(usuarioDetailsService.loadUserByUsername(solicitante.getEmail())).thenReturn(solicitante);
        lenient().when(usuarioDetailsService.loadUserByUsername(tecnico.getEmail())).thenReturn(tecnico);
        lenient().when(jwtService.tokenValido(TOKEN_ADMIN, admin)).thenReturn(true);
        lenient().when(jwtService.tokenValido(TOKEN_SOLICITANTE, solicitante)).thenReturn(true);
        lenient().when(jwtService.tokenValido(TOKEN_TECNICO, tecnico)).thenReturn(true);
    }

    private Usuario usuario(Long id, String email, TipoUsuario tipo, Setor setor) {
        Usuario usuario = new Usuario("Usuário " + tipo, email, "123", tipo, setor);
        usuario.setId(id);
        usuario.setSenha("$2a$10$hash");
        usuario.setAtivo(true);
        return usuario;
    }

    private ChamadoResponse chamadoExemplo() {
        return new ChamadoResponse(10L, "Wi-Fi caiu", "Sem internet", "Lab 2",
                Prioridade.MEDIA, StatusChamado.ABERTO, LocalDateTime.of(2026, 1, 10, 8, 0),
                null, null, 1L, "Maria Silva", "maria@ifrn.edu.br", null, null,
                1L, "Rede e Wi-Fi", 1L, "COTIC", "COTIC", List.of());
    }

    @Test
    @DisplayName("sem token -> 401 com JSON")
    void semToken() throws Exception {
        mockMvc.perform(get("/chamados"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.status").value(401))
                .andExpect(jsonPath("$.caminho").value("/chamados"));
    }

    @Test
    @DisplayName("token inválido -> 401 com JSON")
    void tokenInvalido() throws Exception {
        when(jwtService.extrairEmail("token.invalido"))
                .thenThrow(new MalformedJwtException("inválido"));

        mockMvc.perform(get("/chamados").header("Authorization", "Bearer token.invalido"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.status").value(401))
                .andExpect(jsonPath("$.mensagem").exists());
    }

    @Test
    @DisplayName("POST /auth/login é público -> 200 sem token")
    void loginPublico() throws Exception {
        when(authService.login(any())).thenReturn(new LoginResponse(
                "jwt-token", "Bearer", 3600L, 8L, "Administrador",
                "admin@ifrn.edu.br", TipoUsuario.ADMIN));

        mockMvc.perform(post("/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"admin@ifrn.edu.br\",\"senha\":\"Admin@2026\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.token").value("jwt-token"))
                .andExpect(jsonPath("$.perfil").value("ADMIN"));
    }

    @Test
    @DisplayName("GET /auth/login não é público -> 401 (apenas POST de login/registro é liberado)")
    void getAuthLoginNaoEPublico() throws Exception {
        mockMvc.perform(get("/auth/login"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.status").value(401));
    }

    @Test
    @DisplayName("SOLICITANTE não pode criar setor -> 403 por regra de URL")
    void solicitanteNaoCriaSetor() throws Exception {
        mockMvc.perform(post("/setores")
                        .header("Authorization", "Bearer " + TOKEN_SOLICITANTE)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"nome\":\"Novo\",\"sigla\":\"NOVO\"}"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.status").value(403))
                .andExpect(jsonPath("$.caminho").value("/setores"));

        verifyNoInteractions(setorService);
    }

    @Test
    @DisplayName("ADMIN pode criar setor -> 201")
    void adminCriaSetor() throws Exception {
        when(setorService.criar(any())).thenReturn(new SetorResponse(4L, "Novo", "NOVO"));

        mockMvc.perform(post("/setores")
                        .header("Authorization", "Bearer " + TOKEN_ADMIN)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"nome\":\"Novo\",\"sigla\":\"NOVO\"}"))
                .andExpect(status().isCreated())
                .andExpect(header().string("Location", "http://localhost/setores/4"));
    }

    @Test
    @DisplayName("SOLICITANTE pode abrir chamado -> 201")
    void solicitanteAbreChamado() throws Exception {
        when(chamadoService.abrir(any())).thenReturn(chamadoExemplo());

        mockMvc.perform(post("/chamados")
                        .header("Authorization", "Bearer " + TOKEN_SOLICITANTE)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"titulo":"Wi-Fi caiu","descricao":"Sem internet","local":"Lab 2","categoriaId":1}
                                """))
                .andExpect(status().isCreated())
                .andExpect(header().string("Location", "http://localhost/chamados/10"));
    }

    @Test
    @DisplayName("ADMIN não pode abrir chamado -> 403 via @PreAuthorize")
    void adminNaoAbreChamado() throws Exception {
        mockMvc.perform(post("/chamados")
                        .header("Authorization", "Bearer " + TOKEN_ADMIN)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"titulo":"Wi-Fi caiu","descricao":"Sem internet","local":"Lab 2","categoriaId":1}
                                """))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.status").value(403));

        verifyNoInteractions(chamadoService);
    }

    @Test
    @DisplayName("TECNICO não pode listar todos os usuários -> 403")
    void tecnicoNaoListaUsuarios() throws Exception {
        mockMvc.perform(get("/usuarios").header("Authorization", "Bearer " + TOKEN_TECNICO))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.status").value(403));
    }

    @Test
    @DisplayName("dono consulta seus chamados em /usuarios/{id}/chamados -> 200")
    void solicitanteConsultaPropriosChamados() throws Exception {
        when(chamadoService.listarPorUsuario(eq(1L), isNull(), any(Pageable.class)))
                .thenReturn(Page.empty());

        mockMvc.perform(get("/usuarios/1/chamados").header("Authorization", "Bearer " + TOKEN_SOLICITANTE))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.content").isArray());
    }

    @Test
    @DisplayName("ADMIN lista usuários -> 200")
    void adminListaUsuarios() throws Exception {
        when(usuarioService.listar(any(), any(), any(), any())).thenReturn(Page.empty());

        mockMvc.perform(get("/usuarios").header("Authorization", "Bearer " + TOKEN_ADMIN))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.content").isArray());
    }
}
