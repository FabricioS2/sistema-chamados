package br.edu.ifrn.chamados.service;

import br.edu.ifrn.chamados.dto.RegistroRequest;
import br.edu.ifrn.chamados.dto.UsuarioRequest;
import br.edu.ifrn.chamados.dto.UsuarioResponse;
import br.edu.ifrn.chamados.exception.DadosInvalidosException;
import br.edu.ifrn.chamados.exception.RecursoNaoEncontradoException;
import br.edu.ifrn.chamados.exception.RegraNegocioException;
import br.edu.ifrn.chamados.mapper.UsuarioMapper;
import br.edu.ifrn.chamados.model.Setor;
import br.edu.ifrn.chamados.model.TipoUsuario;
import br.edu.ifrn.chamados.model.Usuario;
import br.edu.ifrn.chamados.repository.SetorRepository;
import br.edu.ifrn.chamados.repository.UsuarioRepository;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.Locale;

/**
 * Regras de negocio do cadastro de usuarios.
 *
 * <p>E-mail duplicado retorna 409. Tecnico precisa estar lotado em um setor; solicitantes
 * e administradores nao pertencem a setor. A senha e sempre gravada com BCrypt e nunca
 * aparece nas respostas.</p>
 */
@Service
public class UsuarioService {

    private final UsuarioRepository usuarioRepository;
    private final SetorRepository setorRepository;
    private final UsuarioMapper usuarioMapper;
    private final PasswordEncoder passwordEncoder;

    public UsuarioService(UsuarioRepository usuarioRepository,
                          SetorRepository setorRepository,
                          UsuarioMapper usuarioMapper,
                          PasswordEncoder passwordEncoder) {
        this.usuarioRepository = usuarioRepository;
        this.setorRepository = setorRepository;
        this.usuarioMapper = usuarioMapper;
        this.passwordEncoder = passwordEncoder;
    }

    /** Cadastro administrativo (ADMIN): pode criar ADMIN, SOLICITANTE ou TECNICO. */
    @Transactional
    public UsuarioResponse criar(UsuarioRequest request) {
        if (request.senha() == null || request.senha().isBlank()) {
            throw new DadosInvalidosException("senha", "A senha é obrigatória no cadastro de usuário.");
        }
        UsuarioRequest normalizado = normalizar(request);
        exigirEmailDisponivel(normalizado.email());

        Usuario usuario = usuarioMapper.toEntity(normalizado);
        usuario.setSenha(passwordEncoder.encode(request.senha()));
        usuario.setAtivo(true);
        usuario.setSetor(resolverSetor(normalizado.tipo(), normalizado.setorId()));
        return usuarioMapper.toResponse(usuarioRepository.save(usuario));
    }

    /** Cadastro publico: sempre cria um SOLICITANTE ativo, sem setor. */
    @Transactional
    public UsuarioResponse registrar(RegistroRequest request) {
        String email = normalizarEmail(request.email());
        exigirEmailDisponivel(email);

        Usuario usuario = usuarioMapper.toEntity(request);
        usuario.setNome(normalizar(request.nome()));
        usuario.setEmail(email);
        usuario.setMatricula(normalizar(request.matricula()));
        usuario.setSenha(passwordEncoder.encode(request.senha()));
        usuario.setTipo(TipoUsuario.SOLICITANTE);
        usuario.setAtivo(true);
        usuario.setSetor(null);
        return usuarioMapper.toResponse(usuarioRepository.save(usuario));
    }

    @Transactional(readOnly = true)
    public Page<UsuarioResponse> listar(String nome, TipoUsuario tipo, Long setorId, Pageable pageable) {
        if (setorId != null && !setorRepository.existsById(setorId)) {
            throw RecursoNaoEncontradoException.de("Setor", setorId);
        }
        return usuarioRepository
                .buscarPorFiltro(filtroOpcional(nome), tipo, setorId, pageable)
                .map(usuarioMapper::toResponse);
    }

    @Transactional(readOnly = true)
    public UsuarioResponse buscarPorId(Long id) {
        return usuarioMapper.toResponse(carregar(id));
    }

    @Transactional
    public UsuarioResponse atualizar(Long id, UsuarioRequest request) {
        Usuario usuario = carregar(id);
        UsuarioRequest normalizado = normalizar(request);
        if (usuarioRepository.existsByEmailIgnoreCaseAndIdNot(normalizado.email(), id)) {
            throw new RegraNegocioException(
                    "O e-mail '%s' já pertence a outro usuário.".formatted(normalizado.email()));
        }

        usuarioMapper.updateEntity(normalizado, usuario);
        if (request.senha() != null && !request.senha().isBlank()) {
            usuario.setSenha(passwordEncoder.encode(request.senha()));
        }
        usuario.setSetor(resolverSetor(normalizado.tipo(), normalizado.setorId()));
        return usuarioMapper.toResponse(usuarioRepository.save(usuario));
    }

    /** Desativacao de tecnico pelo ADMIN. O historico de chamados e preservado. */
    @Transactional
    public UsuarioResponse desativar(Long id) {
        Usuario usuario = carregar(id);
        if (!usuario.isTecnico()) {
            throw new RegraNegocioException(
                    "Somente usuários do tipo TECNICO podem ser desativados por este endpoint.");
        }
        if (!usuario.isAtivo()) {
            throw new RegraNegocioException("O técnico '%s' já está desativado.".formatted(usuario.getNome()));
        }
        usuario.setAtivo(false);
        return usuarioMapper.toResponse(usuarioRepository.save(usuario));
    }

    private Usuario carregar(Long id) {
        return usuarioRepository.findById(id)
                .orElseThrow(() -> RecursoNaoEncontradoException.de("Usuário", id));
    }

    private void exigirEmailDisponivel(String email) {
        if (usuarioRepository.existsByEmailIgnoreCase(email)) {
            throw new RegraNegocioException(
                    "Já existe um usuário cadastrado com o e-mail '%s'.".formatted(email));
        }
    }

    /**
     * Tecnico pertence a um setor (obrigatorio); solicitantes e administradores nao.
     */
    private Setor resolverSetor(TipoUsuario tipo, Long setorId) {
        if (tipo == TipoUsuario.TECNICO) {
            if (setorId == null) {
                throw new DadosInvalidosException("setorId",
                        "Um usuário do tipo TECNICO precisa estar vinculado a um setor.");
            }
            return setorRepository.findById(setorId)
                    .orElseThrow(() -> RecursoNaoEncontradoException.de("Setor", setorId));
        }
        if (setorId != null) {
            throw new DadosInvalidosException("setorId",
                    "Somente usuários do tipo TECNICO são vinculados a um setor.");
        }
        return null;
    }

    private UsuarioRequest normalizar(UsuarioRequest request) {
        return new UsuarioRequest(
                normalizar(request.nome()),
                normalizarEmail(request.email()),
                normalizar(request.matricula()),
                request.senha(),
                request.tipo(),
                request.setorId());
    }

    private String normalizar(String valor) {
        return valor == null ? null : valor.trim();
    }

    private String normalizarEmail(String email) {
        return email == null ? null : email.trim().toLowerCase(Locale.ROOT);
    }

    private String filtroOpcional(String valor) {
        return (valor == null || valor.isBlank()) ? null : valor.trim();
    }
}
