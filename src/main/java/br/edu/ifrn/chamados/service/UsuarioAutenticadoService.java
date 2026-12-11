package br.edu.ifrn.chamados.service;

import br.edu.ifrn.chamados.exception.AcessoNegadoException;
import br.edu.ifrn.chamados.model.Usuario;
import br.edu.ifrn.chamados.repository.UsuarioRepository;
import org.springframework.security.authentication.AnonymousAuthenticationToken;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Service;

/**
 * Recupera o usuario da requisicao a partir do token JWT.
 *
 * <p>E a unica fonte de identidade das regras de negocio: nenhum id de autor enviado
 * pelo cliente e aceito. O usuario e relido do banco para refletir imediatamente
 * eventuais alteracoes de perfil, setor ou situacao (ativo/inativo).</p>
 */
@Service
public class UsuarioAutenticadoService {

    private final UsuarioRepository usuarioRepository;

    public UsuarioAutenticadoService(UsuarioRepository usuarioRepository) {
        this.usuarioRepository = usuarioRepository;
    }

    public Usuario atual() {
        Authentication autenticacao = SecurityContextHolder.getContext().getAuthentication();
        if (autenticacao == null
                || !autenticacao.isAuthenticated()
                || autenticacao instanceof AnonymousAuthenticationToken) {
            throw new AcessoNegadoException("Não há usuário autenticado nesta requisição.");
        }
        String email = autenticacao.getName();
        Usuario usuario = usuarioRepository.findByEmailIgnoreCase(email)
                .orElseThrow(() -> new AcessoNegadoException(
                        "O usuário autenticado não existe mais ou foi desativado."));
        if (!usuario.isEnabled()) {
            throw new AcessoNegadoException("O usuário autenticado está desativado.");
        }
        return usuario;
    }
}
