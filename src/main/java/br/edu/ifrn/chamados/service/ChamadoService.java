package br.edu.ifrn.chamados.service;

import br.edu.ifrn.chamados.dto.ChamadoFiltro;
import br.edu.ifrn.chamados.dto.ChamadoRequest;
import br.edu.ifrn.chamados.dto.ChamadoResolverRequest;
import br.edu.ifrn.chamados.dto.ChamadoResponse;
import br.edu.ifrn.chamados.dto.InteracaoRequest;
import br.edu.ifrn.chamados.dto.InteracaoResponse;
import br.edu.ifrn.chamados.exception.AcessoNegadoException;
import br.edu.ifrn.chamados.exception.DadosInvalidosException;
import br.edu.ifrn.chamados.exception.RecursoNaoEncontradoException;
import br.edu.ifrn.chamados.exception.RegraNegocioException;
import br.edu.ifrn.chamados.mapper.ChamadoMapper;
import br.edu.ifrn.chamados.mapper.InteracaoMapper;
import br.edu.ifrn.chamados.model.Categoria;
import br.edu.ifrn.chamados.model.Chamado;
import br.edu.ifrn.chamados.model.Interacao;
import br.edu.ifrn.chamados.model.Prioridade;
import br.edu.ifrn.chamados.model.Setor;
import br.edu.ifrn.chamados.model.StatusChamado;
import br.edu.ifrn.chamados.model.Usuario;
import br.edu.ifrn.chamados.repository.CategoriaRepository;
import br.edu.ifrn.chamados.repository.ChamadoRepository;
import br.edu.ifrn.chamados.repository.InteracaoRepository;
import br.edu.ifrn.chamados.repository.UsuarioRepository;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDateTime;
import java.time.LocalTime;
import java.util.List;
import java.util.Objects;

/**
 * Coracao do sistema: concentra o ciclo de vida do chamado e as regras de negocio 1 a 8
 * do enunciado. Nenhuma regra fica nos controllers.
 *
 * <p>O autor de cada acao vem do token JWT ({@link UsuarioAutenticadoService}), nunca de
 * um id enviado pelo cliente. Alem das regras da versao 1, a versao 2 restringe o que
 * cada perfil enxerga: ADMIN ve tudo, SOLICITANTE ve os proprios chamados e TECNICO ve
 * os chamados do seu setor.</p>
 */
@Service
public class ChamadoService {

    /** Limite superior do dia para o filtro por periodo de abertura (precision de microssegundos). */
    private static final LocalTime FIM_DO_DIA = LocalTime.of(23, 59, 59, 999_999_000);

    private final ChamadoRepository chamadoRepository;
    private final CategoriaRepository categoriaRepository;
    private final UsuarioRepository usuarioRepository;
    private final InteracaoRepository interacaoRepository;
    private final ChamadoMapper chamadoMapper;
    private final InteracaoMapper interacaoMapper;
    private final UsuarioAutenticadoService usuarioAutenticadoService;

    public ChamadoService(ChamadoRepository chamadoRepository,
                          CategoriaRepository categoriaRepository,
                          UsuarioRepository usuarioRepository,
                          InteracaoRepository interacaoRepository,
                          ChamadoMapper chamadoMapper,
                          InteracaoMapper interacaoMapper,
                          UsuarioAutenticadoService usuarioAutenticadoService) {
        this.chamadoRepository = chamadoRepository;
        this.categoriaRepository = categoriaRepository;
        this.usuarioRepository = usuarioRepository;
        this.interacaoRepository = interacaoRepository;
        this.chamadoMapper = chamadoMapper;
        this.interacaoMapper = interacaoMapper;
        this.usuarioAutenticadoService = usuarioAutenticadoService;
    }

    /**
     * Abre um chamado (regras 1 e 2).
     *
     * <p>Regra 1: nasce com status ABERTO, dataAbertura preenchida pelo sistema e
     * prioridade MEDIA quando nao informada. Regra 2: apenas SOLICITANTE abre chamado.</p>
     */
    @Transactional
    public ChamadoResponse abrir(ChamadoRequest request) {
        Usuario solicitante = usuarioAutenticadoService.atual();
        if (!solicitante.isSolicitante()) {
            throw new RegraNegocioException(
                    "Apenas usuários do tipo SOLICITANTE podem abrir chamados (regra 2). O usuário '%s' é %s."
                            .formatted(solicitante.getNome(), solicitante.getTipo()));
        }
        Categoria categoria = categoriaRepository.findById(request.categoriaId())
                .orElseThrow(() -> RecursoNaoEncontradoException.de("Categoria", request.categoriaId()));

        ChamadoRequest normalizado = normalizar(request);
        Chamado chamado = chamadoMapper.toEntity(normalizado);
        chamado.setPrioridade(request.prioridade() != null ? request.prioridade() : Prioridade.MEDIA);
        chamado.setSolicitante(solicitante);
        chamado.setCategoria(categoria);
        chamado.setStatus(StatusChamado.ABERTO);
        chamado.setDataAbertura(LocalDateTime.now());

        return chamadoMapper.toResponse(chamadoRepository.save(chamado));
    }

    /**
     * GET /chamados: listagem paginada com filtros combinaveis, sempre limitada pelo
     * perfil do usuario autenticado.
     */
    @Transactional(readOnly = true)
    public Page<ChamadoResponse> listar(ChamadoFiltro filtro, Pageable pageable) {
        Usuario atual = usuarioAutenticadoService.atual();
        ChamadoFiltro efetivo = filtroPermitido(filtro, atual);

        LocalDateTime inicio = efetivo.dataInicio() == null ? null : efetivo.dataInicio().atStartOfDay();
        LocalDateTime fim = efetivo.dataFim() == null ? null : efetivo.dataFim().atTime(FIM_DO_DIA);

        return chamadoRepository.buscarPorFiltro(
                        efetivo.status(),
                        efetivo.prioridade(),
                        efetivo.setorId(),
                        efetivo.categoriaId(),
                        efetivo.solicitanteId(),
                        efetivo.tecnicoId(),
                        inicio != null,
                        inicio,
                        fim != null,
                        fim,
                        pageable)
                .map(chamadoMapper::toResponse);
    }

    /** GET /chamados/{id}: detalha o chamado com o historico de interacoes. */
    @Transactional(readOnly = true)
    public ChamadoResponse buscarPorId(Long id) {
        Chamado chamado = carregar(id);
        exigirVisibilidade(chamado, usuarioAutenticadoService.atual());
        List<InteracaoResponse> interacoes = interacaoMapper.toResponseList(
                interacaoRepository.findByChamadoIdOrderByDataHoraAsc(id));
        return chamadoMapper.toResponseComInteracoes(chamado, interacoes);
    }

    /** GET /usuarios/{id}/chamados: chamados abertos pelo usuario ou atribuidos a ele. */
    @Transactional(readOnly = true)
    public Page<ChamadoResponse> listarPorUsuario(Long usuarioId, StatusChamado status, Pageable pageable) {
        Usuario atual = usuarioAutenticadoService.atual();
        if (!atual.isAdmin() && !Objects.equals(atual.getId(), usuarioId)) {
            throw new AcessoNegadoException(
                    "Você só pode consultar os chamados do seu próprio usuário.");
        }
        if (!usuarioRepository.existsById(usuarioId)) {
            throw RecursoNaoEncontradoException.de("Usuário", usuarioId);
        }
        return chamadoRepository.buscarPorUsuario(usuarioId, status, pageable)
                .map(chamadoMapper::toResponse);
    }

    /**
     * PATCH /chamados/{id}/assumir (regra 3): um tecnico so pode assumir um chamado ABERTO
     * cuja categoria pertenca ao seu setor. Ao assumir, o status vira EM_ATENDIMENTO.
     */
    @Transactional
    public ChamadoResponse assumir(Long id) {
        Chamado chamado = carregar(id);
        Usuario tecnico = usuarioAutenticadoService.atual();

        if (!tecnico.isTecnico()) {
            throw new RegraNegocioException(
                    "Somente usuários do tipo TECNICO podem assumir chamados. O usuário '%s' é %s."
                            .formatted(tecnico.getNome(), tecnico.getTipo()));
        }
        exigirTransicao(chamado, StatusChamado.EM_ATENDIMENTO);

        if (tecnico.getSetor() == null) {
            throw new RegraNegocioException(
                    "O técnico '%s' não está lotado em nenhum setor e não pode assumir chamados."
                            .formatted(tecnico.getNome()));
        }
        Setor setorResponsavel = chamado.getSetorResponsavel();
        if (!Objects.equals(tecnico.getSetor().getId(), setorResponsavel.getId())) {
            throw new RegraNegocioException(
                    "O chamado pertence à categoria '%s', do setor %s. O técnico '%s' é lotado no setor %s (regra 3)."
                            .formatted(chamado.getCategoria().getNome(),
                                    setorResponsavel.getSigla(),
                                    tecnico.getNome(),
                                    tecnico.getSetor().getSigla()));
        }

        chamado.setTecnico(tecnico);
        chamado.setStatus(StatusChamado.EM_ATENDIMENTO);
        return chamadoMapper.toResponse(chamadoRepository.save(chamado));
    }

    /**
     * PATCH /chamados/{id}/resolver (regras 4 e 6): somente o tecnico atribuido pode resolver,
     * a solucao e obrigatoria e dataFechamento e preenchida.
     */
    @Transactional
    public ChamadoResponse resolver(Long id, ChamadoResolverRequest request) {
        Chamado chamado = carregar(id);
        Usuario tecnico = usuarioAutenticadoService.atual();

        if (!tecnico.isTecnico()) {
            throw new RegraNegocioException(
                    "Somente usuários do tipo TECNICO podem resolver chamados. O usuário '%s' é %s."
                            .formatted(tecnico.getNome(), tecnico.getTipo()));
        }
        exigirTransicao(chamado, StatusChamado.RESOLVIDO);

        if (chamado.getTecnico() == null || !Objects.equals(chamado.getTecnico().getId(), tecnico.getId())) {
            throw new RegraNegocioException(
                    "Somente o técnico atribuído ao chamado pode resolvê-lo (regra 4).");
        }
        Setor setorResponsavel = chamado.getSetorResponsavel();
        if (tecnico.getSetor() == null || setorResponsavel == null
                || !Objects.equals(tecnico.getSetor().getId(), setorResponsavel.getId())) {
            throw new RegraNegocioException(
                    "O técnico '%s' não pertence ao setor responsável pelo chamado e não pode encerrá-lo."
                            .formatted(tecnico.getNome()));
        }

        String solucao = request == null ? null : normalizar(request.solucao());
        if (solucao == null || solucao.isBlank()) {
            throw new DadosInvalidosException(
                    "solucao", "A solução é obrigatória ao resolver o chamado.");
        }

        chamado.setStatus(StatusChamado.RESOLVIDO);
        chamado.setSolucao(solucao);
        chamado.setDataFechamento(LocalDateTime.now());
        return chamadoMapper.toResponse(chamadoRepository.save(chamado));
    }

    /**
     * PATCH /chamados/{id}/cancelar (regras 5 e 6): somente o proprio solicitante pode cancelar,
     * e apenas enquanto o chamado estiver ABERTO.
     */
    @Transactional
    public ChamadoResponse cancelar(Long id) {
        Chamado chamado = carregar(id);
        Usuario solicitante = usuarioAutenticadoService.atual();

        if (!Objects.equals(chamado.getSolicitante().getId(), solicitante.getId())) {
            throw new RegraNegocioException(
                    "Somente o solicitante que abriu o chamado pode cancelá-lo (regra 5).");
        }
        exigirTransicao(chamado, StatusChamado.CANCELADO);

        chamado.setStatus(StatusChamado.CANCELADO);
        chamado.setDataFechamento(LocalDateTime.now());
        return chamadoMapper.toResponse(chamadoRepository.save(chamado));
    }

    /**
     * POST /chamados/{id}/interacoes (regras 6 e 7): chamados encerrados nao aceitam novas
     * interacoes e apenas o solicitante ou o tecnico atribuido podem registrar andamento.
     */
    @Transactional
    public InteracaoResponse registrarInteracao(Long chamadoId, InteracaoRequest request) {
        Chamado chamado = carregar(chamadoId);
        Usuario autor = usuarioAutenticadoService.atual();

        if (chamado.getStatus().isEncerrado()) {
            throw new RegraNegocioException(
                    "Chamado com status %s não aceita novas interações (regra 6).".formatted(chamado.getStatus()));
        }
        boolean ehSolicitante = Objects.equals(chamado.getSolicitante().getId(), autor.getId());
        boolean ehTecnicoAtribuido = chamado.getTecnico() != null
                && Objects.equals(chamado.getTecnico().getId(), autor.getId());
        if (!ehSolicitante && !ehTecnicoAtribuido) {
            throw new RegraNegocioException(
                    "Apenas o solicitante ou o técnico atribuído podem registrar interações neste chamado (regra 7).");
        }

        Interacao interacao = interacaoMapper.toEntity(request);
        interacao.setTexto(normalizar(request.texto()));
        interacao.setDataHora(LocalDateTime.now());
        interacao.setChamado(chamado);
        interacao.setAutor(autor);
        return interacaoMapper.toResponse(interacaoRepository.save(interacao));
    }

    /**
     * Aplica a maquina de estados do chamado. Transicoes permitidas:
     * ABERTO -&gt; EM_ATENDIMENTO -&gt; RESOLVIDO e ABERTO -&gt; CANCELADO.
     */
    private void exigirTransicao(Chamado chamado, StatusChamado destino) {
        StatusChamado atual = chamado.getStatus();
        if (atual == destino) {
            throw new RegraNegocioException(atual.isEncerrado()
                    ? "Chamado com status %s não aceita alterações (regra 6).".formatted(atual)
                    : "O chamado já está com status %s.".formatted(atual));
        }
        if (!atual.permiteTransicaoPara(destino)) {
            String detalhe = atual.isEncerrado()
                    ? "Chamados RESOLVIDO ou CANCELADO não aceitam alterações (regra 6)."
                    : "Ciclo de vida permitido: ABERTO -> EM_ATENDIMENTO -> RESOLVIDO, e ABERTO -> CANCELADO.";
            throw new RegraNegocioException(
                    "Transição de status inválida: %s -> %s. %s".formatted(atual, destino, detalhe));
        }
    }

    /**
     * Restringe a consulta conforme o perfil, ignorando ids de outro usuario enviados
     * pelo cliente:
     * ADMIN ve tudo; SOLICITANTE ve apenas os proprios chamados; TECNICO ve apenas o setor.
     */
    private ChamadoFiltro filtroPermitido(ChamadoFiltro filtro, Usuario atual) {
        if (atual.isAdmin()) {
            return filtro;
        }
        if (atual.isSolicitante()) {
            return new ChamadoFiltro(
                    filtro.status(),
                    filtro.prioridade(),
                    filtro.setorId(),
                    filtro.categoriaId(),
                    atual.getId(),
                    filtro.tecnicoId(),
                    filtro.dataInicio(),
                    filtro.dataFim());
        }
        if (atual.isTecnico()) {
            if (atual.getSetor() == null) {
                throw new AcessoNegadoException(
                        "O técnico autenticado não está vinculado a um setor.");
            }
            return new ChamadoFiltro(
                    filtro.status(),
                    filtro.prioridade(),
                    atual.getSetor().getId(),
                    filtro.categoriaId(),
                    filtro.solicitanteId(),
                    filtro.tecnicoId(),
                    filtro.dataInicio(),
                    filtro.dataFim());
        }
        throw new AcessoNegadoException("O perfil do usuário autenticado não pode consultar chamados.");
    }

    /** ADMIN ve tudo; SOLICITANTE so os proprios; TECNICO so os do seu setor. */
    private void exigirVisibilidade(Chamado chamado, Usuario atual) {
        if (atual.isAdmin()) {
            return;
        }
        if (atual.isSolicitante()) {
            if (!Objects.equals(chamado.getSolicitante().getId(), atual.getId())) {
                throw new AcessoNegadoException(
                        "Você só pode consultar os seus próprios chamados.");
            }
            return;
        }
        if (atual.isTecnico()) {
            Setor setorChamado = chamado.getSetorResponsavel();
            if (atual.getSetor() == null || setorChamado == null
                    || !Objects.equals(atual.getSetor().getId(), setorChamado.getId())) {
                throw new AcessoNegadoException(
                        "Você só pode consultar chamados do seu setor.");
            }
            return;
        }
        throw new AcessoNegadoException("O perfil do usuário autenticado não pode consultar este chamado.");
    }

    private Chamado carregar(Long id) {
        return chamadoRepository.findById(id)
                .orElseThrow(() -> RecursoNaoEncontradoException.de("Chamado", id));
    }

    private ChamadoRequest normalizar(ChamadoRequest request) {
        return new ChamadoRequest(
                normalizar(request.titulo()),
                normalizar(request.descricao()),
                normalizar(request.local()),
                request.prioridade(),
                request.categoriaId());
    }

    private String normalizar(String valor) {
        return valor == null ? null : valor.trim();
    }
}
