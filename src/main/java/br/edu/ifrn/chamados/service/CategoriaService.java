package br.edu.ifrn.chamados.service;

import br.edu.ifrn.chamados.dto.CategoriaRequest;
import br.edu.ifrn.chamados.dto.CategoriaResponse;
import br.edu.ifrn.chamados.exception.RecursoNaoEncontradoException;
import br.edu.ifrn.chamados.exception.RegraNegocioException;
import br.edu.ifrn.chamados.mapper.CategoriaMapper;
import br.edu.ifrn.chamados.model.Categoria;
import br.edu.ifrn.chamados.model.Setor;
import br.edu.ifrn.chamados.repository.CategoriaRepository;
import br.edu.ifrn.chamados.repository.ChamadoRepository;
import br.edu.ifrn.chamados.repository.SetorRepository;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Regras de negocio do cadastro de categorias. Toda categoria pertence a um setor,
 * que passa a ser o setor responsavel pelos chamados abertos nela.
 */
@Service
public class CategoriaService {

    private final CategoriaRepository categoriaRepository;
    private final SetorRepository setorRepository;
    private final ChamadoRepository chamadoRepository;
    private final CategoriaMapper categoriaMapper;

    public CategoriaService(CategoriaRepository categoriaRepository,
                            SetorRepository setorRepository,
                            ChamadoRepository chamadoRepository,
                            CategoriaMapper categoriaMapper) {
        this.categoriaRepository = categoriaRepository;
        this.setorRepository = setorRepository;
        this.chamadoRepository = chamadoRepository;
        this.categoriaMapper = categoriaMapper;
    }

    @Transactional
    public CategoriaResponse criar(CategoriaRequest request) {
        CategoriaRequest normalizado = normalizar(request);
        Setor setor = carregarSetor(normalizado.setorId());
        Categoria categoria = categoriaMapper.toEntity(normalizado);
        categoria.setSetor(setor);
        return categoriaMapper.toResponse(categoriaRepository.save(categoria));
    }

    @Transactional(readOnly = true)
    public Page<CategoriaResponse> listar(String nome, Long setorId, Pageable pageable) {
        if (setorId != null && !setorRepository.existsById(setorId)) {
            throw RecursoNaoEncontradoException.de("Setor", setorId);
        }
        return categoriaRepository
                .buscarPorFiltro(filtroOpcional(nome), setorId, pageable)
                .map(categoriaMapper::toResponse);
    }

    /** GET /setores/{id}/categorias: categorias de um setor. */
    @Transactional(readOnly = true)
    public Page<CategoriaResponse> listarPorSetor(Long setorId, Pageable pageable) {
        carregarSetor(setorId);
        return categoriaRepository.findBySetorId(setorId, pageable)
                .map(categoriaMapper::toResponse);
    }

    @Transactional(readOnly = true)
    public CategoriaResponse buscarPorId(Long id) {
        return categoriaMapper.toResponse(carregar(id));
    }

    @Transactional
    public CategoriaResponse atualizar(Long id, CategoriaRequest request) {
        Categoria categoria = carregar(id);
        CategoriaRequest normalizado = normalizar(request);
        Setor setor = carregarSetor(normalizado.setorId());
        categoriaMapper.updateEntity(normalizado, categoria);
        categoria.setSetor(setor);
        return categoriaMapper.toResponse(categoriaRepository.save(categoria));
    }

    /** Regra 8: nao e permitido excluir categoria que tenha chamados vinculados. */
    @Transactional
    public void excluir(Long id) {
        Categoria categoria = carregar(id);
        if (chamadoRepository.existsByCategoriaId(id)) {
            throw new RegraNegocioException(
                    "Não é permitido excluir uma categoria com chamados vinculados (regra 8).");
        }
        categoriaRepository.delete(categoria);
    }

    private Categoria carregar(Long id) {
        return categoriaRepository.findById(id)
                .orElseThrow(() -> RecursoNaoEncontradoException.de("Categoria", id));
    }

    private Setor carregarSetor(Long id) {
        return setorRepository.findById(id)
                .orElseThrow(() -> RecursoNaoEncontradoException.de("Setor", id));
    }

    private CategoriaRequest normalizar(CategoriaRequest request) {
        return new CategoriaRequest(
                normalizar(request.nome()),
                normalizar(request.descricao()),
                request.setorId());
    }

    private String normalizar(String valor) {
        return valor == null ? null : valor.trim();
    }

    private String filtroOpcional(String valor) {
        return (valor == null || valor.isBlank()) ? null : valor.trim();
    }
}
