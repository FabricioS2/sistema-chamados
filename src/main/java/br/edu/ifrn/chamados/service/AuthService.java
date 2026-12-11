package br.edu.ifrn.chamados.service;

import br.edu.ifrn.chamados.dto.LoginRequest;
import br.edu.ifrn.chamados.dto.LoginResponse;
import br.edu.ifrn.chamados.dto.RegistroRequest;
import br.edu.ifrn.chamados.dto.UsuarioResponse;
import br.edu.ifrn.chamados.mapper.UsuarioMapper;
import br.edu.ifrn.chamados.model.Usuario;
import br.edu.ifrn.chamados.security.JwtService;
import org.springframework.security.authentication.AuthenticationManager;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.stereotype.Service;

/**
 * Casos de uso de autenticacao: cadastro publico de solicitante e login com JWT.
 */
@Service
public class AuthService {

    private final AuthenticationManager authenticationManager;
    private final JwtService jwtService;
    private final UsuarioService usuarioService;
    private final UsuarioMapper usuarioMapper;

    public AuthService(AuthenticationManager authenticationManager,
                       JwtService jwtService,
                       UsuarioService usuarioService,
                       UsuarioMapper usuarioMapper) {
        this.authenticationManager = authenticationManager;
        this.jwtService = jwtService;
        this.usuarioService = usuarioService;
        this.usuarioMapper = usuarioMapper;
    }

    /**
     * Cadastro publico: cria sempre um SOLICITANTE, com senha BCrypt.
     * Perfis TECNICO e ADMIN exigem o endpoint administrativo /usuarios.
     */
    public UsuarioResponse registrar(RegistroRequest request) {
        return usuarioService.registrar(request);
    }

    /**
     * Autentica e-mail/senha pelo {@link AuthenticationManager} (UsuarioDetailsService +
     * BCryptPasswordEncoder) e emite o token JWT com o perfil do usuario.
     */
    public LoginResponse login(LoginRequest request) {
        var autenticacao = authenticationManager.authenticate(
                new UsernamePasswordAuthenticationToken(request.email().trim(), request.senha()));
        Usuario usuario = (Usuario) autenticacao.getPrincipal();

        return usuarioMapper.toLoginResponse(
                usuario,
                jwtService.gerarToken(usuario),
                jwtService.getExpiracaoEmSegundos());
    }
}
