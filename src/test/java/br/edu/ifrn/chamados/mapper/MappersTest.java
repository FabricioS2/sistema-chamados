package br.edu.ifrn.chamados.mapper;

import br.edu.ifrn.chamados.dto.CategoriaRequest;
import br.edu.ifrn.chamados.dto.CategoriaResponse;
import br.edu.ifrn.chamados.dto.ChamadoRequest;
import br.edu.ifrn.chamados.dto.ChamadoResponse;
import br.edu.ifrn.chamados.dto.InteracaoResponse;
import br.edu.ifrn.chamados.dto.LoginResponse;
import br.edu.ifrn.chamados.dto.RegistroRequest;
import br.edu.ifrn.chamados.dto.SetorRequest;
import br.edu.ifrn.chamados.dto.SetorResponse;
import br.edu.ifrn.chamados.dto.UsuarioRequest;
import br.edu.ifrn.chamados.dto.UsuarioResponse;
import br.edu.ifrn.chamados.model.Categoria;
import br.edu.ifrn.chamados.model.Chamado;
import br.edu.ifrn.chamados.model.Interacao;
import br.edu.ifrn.chamados.model.Prioridade;
import br.edu.ifrn.chamados.model.Setor;
import br.edu.ifrn.chamados.model.StatusChamado;
import br.edu.ifrn.chamados.model.TipoUsuario;
import br.edu.ifrn.chamados.model.Usuario;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.mapstruct.factory.Mappers;

import java.time.LocalDateTime;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Valida diretamente o contrato dos mappers gerados pelo MapStruct:
 * listas, campos achatados, campos ignorados e atualizacao com {@code @MappingTarget}.
 */
class MappersTest {

    private final SetorMapper setorMapper = Mappers.getMapper(SetorMapper.class);
    private final CategoriaMapper categoriaMapper = Mappers.getMapper(CategoriaMapper.class);
    private final UsuarioMapper usuarioMapper = Mappers.getMapper(UsuarioMapper.class);
    private final ChamadoMapper chamadoMapper = Mappers.getMapper(ChamadoMapper.class);
    private final InteracaoMapper interacaoMapper = Mappers.getMapper(InteracaoMapper.class);

    private Setor cotic;
    private Categoria rede;
    private Usuario maria;
    private Usuario carlos;
    private Chamado chamado;
    private Interacao interacao;

    @BeforeEach
    void preparar() {
        cotic = new Setor("Coordenação de Tecnologia da Informação e Comunicação", "COTIC");
        cotic.setId(1L);
        rede = new Categoria("Rede e Wi-Fi", "Falhas de conectividade", cotic);
        rede.setId(2L);

        maria = new Usuario("Maria Silva", "maria@ifrn.edu.br", "2019123456", TipoUsuario.SOLICITANTE, null);
        maria.setId(3L);
        maria.setSenha("$2a$10$hash-da-maria");

        carlos = new Usuario("Carlos Pereira", "carlos@ifrn.edu.br", "2015001122", TipoUsuario.TECNICO, cotic);
        carlos.setId(4L);
        carlos.setSenha("$2a$10$hash-do-carlos");

        chamado = new Chamado("Wi-Fi caiu", "Sem internet", "Lab 2", Prioridade.ALTA, maria, rede);
        chamado.setId(5L);
        chamado.setStatus(StatusChamado.EM_ATENDIMENTO);
        chamado.setDataAbertura(LocalDateTime.of(2026, 1, 10, 8, 0));
        chamado.setTecnico(carlos);

        interacao = new Interacao("Chamado assumido.", LocalDateTime.of(2026, 1, 10, 9, 0), chamado, carlos);
        interacao.setId(6L);
    }

    @Test
    @DisplayName("SetorMapper converte, lista e atualiza parcialmente com @MappingTarget")
    void setorMapper() {
        SetorResponse response = setorMapper.toResponse(cotic);
        assertThat(response).isEqualTo(new SetorResponse(1L, cotic.getNome(), "COTIC"));
        assertThat(setorMapper.toResponseList(List.of(cotic))).hasSize(1);

        Setor outro = new Setor("Antigo", "OLD");
        outro.setId(9L);
        setorMapper.updateEntity(new SetorRequest("Novo nome", "NOVO"), outro);

        assertThat(outro.getId()).isEqualTo(9L);
        assertThat(outro.getNome()).isEqualTo("Novo nome");
        assertThat(outro.getSigla()).isEqualTo("NOVO");

        Setor novo = setorMapper.toEntity(new SetorRequest("Criado", "CRI"));
        assertThat(novo.getId()).isNull();
        assertThat(novo.getNome()).isEqualTo("Criado");
        assertThat(novo.getSigla()).isEqualTo("CRI");
    }

    @Test
    @DisplayName("CategoriaMapper achata o setor, converte listas e ignora o setor no update")
    void categoriaMapper() {
        CategoriaResponse response = categoriaMapper.toResponse(rede);

        assertThat(response.nome()).isEqualTo("Rede e Wi-Fi");
        assertThat(response.setorId()).isEqualTo(1L);
        assertThat(response.setorNome()).isEqualTo(cotic.getNome());
        assertThat(response.setorSigla()).isEqualTo("COTIC");
        assertThat(categoriaMapper.toResponseList(List.of(rede))).hasSize(1);

        Setor outroSetor = new Setor("Outro", "OUT");
        outroSetor.setId(8L);
        categoriaMapper.updateEntity(
                new CategoriaRequest("Nova", "Nova descrição", 8L), rede);
        assertThat(rede.getNome()).isEqualTo("Nova");
        assertThat(rede.getDescricao()).isEqualTo("Nova descrição");
        assertThat(rede.getSetor()).isSameAs(cotic);

        Categoria nova = categoriaMapper.toEntity(new CategoriaRequest("X", "Y", 8L));
        assertThat(nova.getId()).isNull();
        assertThat(nova.getSetor()).isNull();
        assertThat(nova.getNome()).isEqualTo("X");
    }

    @Test
    @DisplayName("UsuarioMapper não expõe senha, monta login e preserva campos no update")
    void usuarioMapper() {
        UsuarioResponse response = usuarioMapper.toResponse(carlos);

        assertThat(response.id()).isEqualTo(4L);
        assertThat(response.nome()).isEqualTo("Carlos Pereira");
        assertThat(response.email()).isEqualTo("carlos@ifrn.edu.br");
        assertThat(response.tipo()).isEqualTo(TipoUsuario.TECNICO);
        assertThat(response.ativo()).isTrue();
        assertThat(response.setorId()).isEqualTo(1L);
        assertThat(response.setorSigla()).isEqualTo("COTIC");
        assertThat(usuarioMapper.toResponseList(List.of(carlos))).hasSize(1);

        LoginResponse login = usuarioMapper.toLoginResponse(carlos, "jwt-token", 3600);
        assertThat(login.token()).isEqualTo("jwt-token");
        assertThat(login.tipo()).isEqualTo("Bearer");
        assertThat(login.expiraEm()).isEqualTo(3600);
        assertThat(login.usuarioId()).isEqualTo(4L);
        assertThat(login.perfil()).isEqualTo(TipoUsuario.TECNICO);

        usuarioMapper.updateEntity(new UsuarioRequest(
                "Carlos Atualizado", "carlos.novo@ifrn.edu.br", "999", "senha-nova",
                TipoUsuario.TECNICO, 8L), carlos);

        assertThat(carlos.getId()).isEqualTo(4L);
        assertThat(carlos.getNome()).isEqualTo("Carlos Atualizado");
        assertThat(carlos.getEmail()).isEqualTo("carlos.novo@ifrn.edu.br");
        assertThat(carlos.getMatricula()).isEqualTo("999");
        assertThat(carlos.getSenha()).isEqualTo("$2a$10$hash-do-carlos");
        assertThat(carlos.isAtivo()).isTrue();
        assertThat(carlos.getSetor()).isSameAs(cotic);
        assertThat(carlos.getTipo()).isEqualTo(TipoUsuario.TECNICO);
    }

    @Test
    @DisplayName("UsuarioMapper cria entidades ignorando id, senha, ativo e setor")
    void usuarioMapperCriaEntidades() {
        Usuario administrativo = usuarioMapper.toEntity(new UsuarioRequest(
                "Novo", "novo@ifrn.edu.br", "123", "senha", TipoUsuario.SOLICITANTE, null));

        assertThat(administrativo.getId()).isNull();
        assertThat(administrativo.getSenha()).isNull();
        assertThat(administrativo.isAtivo()).isTrue();
        assertThat(administrativo.getSetor()).isNull();
        assertThat(administrativo.getTipo()).isEqualTo(TipoUsuario.SOLICITANTE);

        Usuario publico = usuarioMapper.toEntity(new RegistroRequest(
                "Público", "publico@ifrn.edu.br", "senha123", "456"));

        assertThat(publico.getId()).isNull();
        assertThat(publico.getSenha()).isNull();
        assertThat(publico.isAtivo()).isTrue();
        assertThat(publico.getSetor()).isNull();
        assertThat(publico.getTipo()).isNull();
    }

    @Test
    @DisplayName("ChamadoMapper achata relacionamentos e monta o detalhe com lista de interações")
    void chamadoMapper() {
        ChamadoResponse response = chamadoMapper.toResponse(chamado);

        assertThat(response.id()).isEqualTo(5L);
        assertThat(response.solicitanteId()).isEqualTo(3L);
        assertThat(response.solicitanteNome()).isEqualTo("Maria Silva");
        assertThat(response.solicitanteEmail()).isEqualTo("maria@ifrn.edu.br");
        assertThat(response.tecnicoId()).isEqualTo(4L);
        assertThat(response.tecnicoNome()).isEqualTo("Carlos Pereira");
        assertThat(response.categoriaId()).isEqualTo(2L);
        assertThat(response.categoriaNome()).isEqualTo("Rede e Wi-Fi");
        assertThat(response.setorId()).isEqualTo(1L);
        assertThat(response.setorSigla()).isEqualTo("COTIC");
        assertThat(response.interacoes()).isEmpty();
        assertThat(chamadoMapper.toResponseList(List.of(chamado))).hasSize(1);

        List<InteracaoResponse> interacoes = interacaoMapper.toResponseList(List.of(interacao));
        ChamadoResponse detalhe = chamadoMapper.toResponseComInteracoes(chamado, interacoes);

        assertThat(detalhe.interacoes()).hasSize(1);
        assertThat(detalhe.interacoes().get(0).autorId()).isEqualTo(4L);
        assertThat(detalhe.interacoes().get(0).autorNome()).isEqualTo("Carlos Pereira");
        assertThat(detalhe.interacoes().get(0).autorTipo()).isEqualTo(TipoUsuario.TECNICO);
    }

    @Test
    @DisplayName("ChamadoMapper ignora campos que o cliente não pode definir")
    void chamadoMapperIgnoraCamposProtegidos() {
        Chamado novo = chamadoMapper.toEntity(new ChamadoRequest(
                "Título", "Descrição", "Local", Prioridade.BAIXA, 2L));

        assertThat(novo.getId()).isNull();
        assertThat(novo.getTitulo()).isEqualTo("Título");
        assertThat(novo.getDescricao()).isEqualTo("Descrição");
        assertThat(novo.getLocal()).isEqualTo("Local");
        assertThat(novo.getPrioridade()).isEqualTo(Prioridade.BAIXA);
        assertThat(novo.getStatus()).isNull();
        assertThat(novo.getDataAbertura()).isNull();
        assertThat(novo.getDataFechamento()).isNull();
        assertThat(novo.getSolucao()).isNull();
        assertThat(novo.getSolicitante()).isNull();
        assertThat(novo.getCategoria()).isNull();
        assertThat(novo.getTecnico()).isNull();
        assertThat(novo.getInteracoes()).isEmpty();
    }

    @Test
    @DisplayName("InteracaoMapper achata o autor, converte listas e cria só com o texto")
    void interacaoMapper() {
        InteracaoResponse response = interacaoMapper.toResponse(interacao);

        assertThat(response.id()).isEqualTo(6L);
        assertThat(response.texto()).isEqualTo("Chamado assumido.");
        assertThat(response.autorId()).isEqualTo(4L);
        assertThat(response.autorNome()).isEqualTo("Carlos Pereira");
        assertThat(response.autorTipo()).isEqualTo(TipoUsuario.TECNICO);
        assertThat(interacaoMapper.toResponseList(List.of(interacao))).hasSize(1);

        Interacao nova = interacaoMapper.toEntity(new br.edu.ifrn.chamados.dto.InteracaoRequest("Andamento"));
        assertThat(nova.getId()).isNull();
        assertThat(nova.getTexto()).isEqualTo("Andamento");
        assertThat(nova.getDataHora()).isNull();
        assertThat(nova.getChamado()).isNull();
        assertThat(nova.getAutor()).isNull();
    }
}
