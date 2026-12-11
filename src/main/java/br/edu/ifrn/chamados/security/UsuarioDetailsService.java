package br.edu.ifrn.chamados.security;

import br.edu.ifrn.chamados.repository.UsuarioRepository;
import org.springframework.security.core.userdetails.UserDetails;
import org.springframework.security.core.userdetails.UserDetailsService;
import org.springframework.security.core.userdetails.UsernameNotFoundException;
import org.springframework.stereotype.Service;

/**
 * Carrega o usuario pelo e-mail (ignorando diferencas de maiusculas/minusculas).
 *
 * <p>Como {@code Usuario} implementa {@link UserDetails}, nao ha classe adaptadora:
 * as authorities ({@code ROLE_ADMIN}, {@code ROLE_SOLICITANTE}, {@code ROLE_TECNICO})
 * e o estado {@code ativo} vem direto da entidade.</p>
 */
@Service
public class UsuarioDetailsService implements UserDetailsService {

    private final UsuarioRepository usuarioRepository;

    public UsuarioDetailsService(UsuarioRepository usuarioRepository) {
        this.usuarioRepository = usuarioRepository;
    }

    @Override
    public UserDetails loadUserByUsername(String email) throws UsernameNotFoundException {
        return usuarioRepository.findByEmailIgnoreCase(email)
                .orElseThrow(() -> new UsernameNotFoundException("Usuário não encontrado: " + email));
    }
}
