package br.edu.ifrn.chamados.controller;

import br.edu.ifrn.chamados.dto.ChamadoFiltro;
import br.edu.ifrn.chamados.dto.ChamadoResponse;
import br.edu.ifrn.chamados.dto.InteracaoResponse;
import br.edu.ifrn.chamados.exception.RecursoNaoEncontradoException;
import br.edu.ifrn.chamados.exception.RegraNegocioException;
import br.edu.ifrn.chamados.model.Prioridade;
import br.edu.ifrn.chamados.model.StatusChamado;
import br.edu.ifrn.chamados.model.TipoUsuario;
import br.edu.ifrn.chamados.security.JwtAuthenticationFilter;
import br.edu.ifrn.chamados.service.ChamadoService;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.context.annotation.ComponentScan;
import org.springframework.context.annotation.FilterType;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.PageImpl;
import org.springframework.data.domain.Pageable;
import org.springframework.http.MediaType;
import org.springframework.security.test.context.support.WithMockUser;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

import java.time.LocalDateTime;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * Testes da camada web de chamados: status HTTP, header Location, validacao do corpo,
 * envelope de paginacao, formato padrao de erro e repasse dos filtros para o service.
 *
 * <p>Os filtros de seguranca sao desligados neste slice; a autenticacao e a autorizacao
 * sao testadas nos testes de service/seguranca.</p>
 */
@WebMvcTest(controllers = ChamadoController.class, excludeFilters = @ComponentScan.Filter(type = FilterType.ASSIGNABLE_TYPE, classes = JwtAuthenticationFilter.class))
@AutoConfigureMockMvc(addFilters = false)
@WithMockUser(roles = {"ADMIN", "SOLICITANTE", "TECNICO"})
class ChamadoControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @MockitoBean
    private ChamadoService chamadoService;

    private static final LocalDateTime AGORA = LocalDateTime.of(2026, 10, 1, 8, 30, 0);

    private ChamadoResponse chamadoExemplo() {
        return new ChamadoResponse(10L, "Wi-Fi do laboratório caiu", "Sem internet", "Lab 2",
                Prioridade.MEDIA, StatusChamado.ABERTO, AGORA, null, null,
                1L, "Maria Silva", "maria.silva@ifrn.edu.br",
                null, null,
                1L, "Rede e Wi-Fi",
                1L, "Coordenação de Tecnologia da Informação e Comunicação", "COTIC",
                List.of());
    }

    @Test
    @DisplayName("POST /chamados valido retorna 201 com Location")
    void abreChamado() throws Exception {
        when(chamadoService.abrir(any())).thenReturn(chamadoExemplo());

        mockMvc.perform(post("/chamados")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"titulo":"Wi-Fi do laboratório caiu","descricao":"Sem internet","local":"Lab 2",
                                 "categoriaId":1}
                                """))
                .andExpect(status().isCreated())
                .andExpect(header().string("Location", "http://localhost/chamados/10"))
                .andExpect(jsonPath("$.id").value(10))
                .andExpect(jsonPath("$.status").value("ABERTO"))
                .andExpect(jsonPath("$.solicitanteNome").value("Maria Silva"))
                .andExpect(jsonPath("$.categoriaNome").value("Rede e Wi-Fi"))
                .andExpect(jsonPath("$.setorSigla").value("COTIC"));
    }

    @Test
    @DisplayName("POST /chamados sem titulo retorna 400 com o campo invalido")
    void validacaoDoCorpo() throws Exception {
        mockMvc.perform(post("/chamados")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"titulo":"","descricao":"Sem internet","local":"Lab 2","categoriaId":1}
                                """))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.status").value(400))
                .andExpect(jsonPath("$.caminho").value("/chamados"))
                .andExpect(jsonPath("$.erros[0].campo").value("titulo"));
    }

    @Test
    @DisplayName("GET /chamados repassa filtros e devolve o envelope de paginacao")
    void listaComFiltros() throws Exception {
        when(chamadoService.listar(any(ChamadoFiltro.class), any(Pageable.class)))
                .thenReturn(new PageImpl<>(List.of(chamadoExemplo()),
                        org.springframework.data.domain.PageRequest.of(0, 10), 1));

        mockMvc.perform(get("/chamados")
                        .param("status", "ABERTO")
                        .param("prioridade", "ALTA")
                        .param("setorId", "1")
                        .param("categoriaId", "2")
                        .param("solicitanteId", "3")
                        .param("tecnicoId", "4")
                        .param("dataInicio", "2026-01-01")
                        .param("dataFim", "2026-01-31")
                        .param("page", "0")
                        .param("size", "10")
                        .param("sort", "dataAbertura,desc"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.content[0].id").value(10))
                .andExpect(jsonPath("$.page").value(0))
                .andExpect(jsonPath("$.size").value(10))
                .andExpect(jsonPath("$.totalElements").value(1))
                .andExpect(jsonPath("$.totalPages").value(1));

        ArgumentCaptor<ChamadoFiltro> filtro = ArgumentCaptor.forClass(ChamadoFiltro.class);
        ArgumentCaptor<Pageable> paginacao = ArgumentCaptor.forClass(Pageable.class);
        verify(chamadoService).listar(filtro.capture(), paginacao.capture());

        assertThat(filtro.getValue().status()).isEqualTo(StatusChamado.ABERTO);
        assertThat(filtro.getValue().prioridade()).isEqualTo(Prioridade.ALTA);
        assertThat(filtro.getValue().setorId()).isEqualTo(1L);
        assertThat(filtro.getValue().categoriaId()).isEqualTo(2L);
        assertThat(filtro.getValue().solicitanteId()).isEqualTo(3L);
        assertThat(filtro.getValue().tecnicoId()).isEqualTo(4L);
        assertThat(filtro.getValue().dataInicio()).isEqualTo(java.time.LocalDate.of(2026, 1, 1));
        assertThat(filtro.getValue().dataFim()).isEqualTo(java.time.LocalDate.of(2026, 1, 31));
        assertThat(paginacao.getValue().getPageSize()).isEqualTo(10);
        assertThat(paginacao.getValue().getSort().isSorted()).isTrue();
    }

    @Test
    @DisplayName("filtro de status invalido retorna 400 listando os valores aceitos")
    void filtroInvalido() throws Exception {
        mockMvc.perform(get("/chamados").param("status", "URGENTE"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.status").value(400))
                .andExpect(jsonPath("$.mensagem").value(
                        org.hamcrest.Matchers.containsString("ABERTO, EM_ATENDIMENTO, RESOLVIDO, CANCELADO")));
    }

    @Test
    @DisplayName("GET /chamados/{id} inexistente retorna 404 padronizado")
    void chamadoNaoEncontrado() throws Exception {
        when(chamadoService.buscarPorId(999L)).thenThrow(RecursoNaoEncontradoException.de("Chamado", 999L));

        mockMvc.perform(get("/chamados/999"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.status").value(404))
                .andExpect(jsonPath("$.mensagem").value("Chamado com id 999 não encontrado."))
                .andExpect(jsonPath("$.caminho").value("/chamados/999"));
    }

    @Test
    @DisplayName("PATCH /chamados/{id}/assumir retorna 200 com o chamado em atendimento")
    void assumeChamado() throws Exception {
        ChamadoResponse emAtendimento = new ChamadoResponse(10L, "Wi-Fi caiu", "Sem internet", "Lab 2",
                Prioridade.MEDIA, StatusChamado.EM_ATENDIMENTO, AGORA, null, null,
                1L, "Maria Silva", "maria.silva@ifrn.edu.br",
                4L, "Carlos Pereira",
                1L, "Rede e Wi-Fi",
                1L, "Coordenação de Tecnologia da Informação e Comunicação", "COTIC",
                List.of());
        when(chamadoService.assumir(10L)).thenReturn(emAtendimento);

        mockMvc.perform(patch("/chamados/10/assumir"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("EM_ATENDIMENTO"))
                .andExpect(jsonPath("$.tecnicoNome").value("Carlos Pereira"));
    }

    @Test
    @DisplayName("PATCH /chamados/{id}/resolver sem solucao retorna 400")
    void resolucaoObrigatoria() throws Exception {
        mockMvc.perform(patch("/chamados/10/resolver")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"solucao\":\"  \"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.erros[0].campo").value("solucao"));
    }

    @Test
    @DisplayName("PATCH em chamado encerrado retorna 409 (regra 6)")
    void chamadoEncerradoNaoAceitaAlteracao() throws Exception {
        when(chamadoService.cancelar(10L)).thenThrow(new RegraNegocioException(
                "Chamados RESOLVIDO ou CANCELADO não aceitam alterações (regra 6)."));

        mockMvc.perform(patch("/chamados/10/cancelar"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.mensagem").value(org.hamcrest.Matchers.containsString("regra 6")));
    }

    @Test
    @DisplayName("POST /chamados/{id}/interacoes retorna 201 com Location")
    void registraInteracao() throws Exception {
        when(chamadoService.registrarInteracao(eq(10L), any())).thenReturn(
                new InteracaoResponse(100L, "A caminho do laboratório.", AGORA,
                        1L, "Maria Silva", TipoUsuario.SOLICITANTE));

        mockMvc.perform(post("/chamados/10/interacoes")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"texto\":\"A caminho do laboratório.\"}"))
                .andExpect(status().isCreated())
                .andExpect(header().string("Location", "http://localhost/chamados/10"))
                .andExpect(jsonPath("$.id").value(100))
                .andExpect(jsonPath("$.autorNome").value("Maria Silva"));
    }
}
