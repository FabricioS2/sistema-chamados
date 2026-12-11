package br.edu.ifrn.chamados.controller;

import br.edu.ifrn.chamados.dto.LoginRequest;
import br.edu.ifrn.chamados.dto.LoginResponse;
import br.edu.ifrn.chamados.dto.RegistroRequest;
import br.edu.ifrn.chamados.dto.UsuarioResponse;
import br.edu.ifrn.chamados.service.AuthService;
import jakarta.validation.Valid;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.util.UriComponentsBuilder;

import java.net.URI;

/**
 * Endpoints publicos de autenticacao.
 *
 * <ul>
 *   <li>{@code POST /auth/registrar} - cria sempre um SOLICITANTE;</li>
 *   <li>{@code POST /auth/login} - autentica e devolve o token JWT.</li>
 * </ul>
 */
@RestController
@RequestMapping("/auth")
public class AuthController {

    private final AuthService authService;

    public AuthController(AuthService authService) {
        this.authService = authService;
    }

    /** Cadastro publico de solicitante. 201 + Location. */
    @PostMapping("/registrar")
    public ResponseEntity<UsuarioResponse> registrar(@Valid @RequestBody RegistroRequest request,
                                                     UriComponentsBuilder uriBuilder) {
        UsuarioResponse response = authService.registrar(request);
        URI location = uriBuilder.path("/usuarios/{id}").buildAndExpand(response.id()).toUri();
        return ResponseEntity.created(location).body(response);
    }

    /** Login: devolve o token JWT e os dados basicos do usuario autenticado. */
    @PostMapping("/login")
    public LoginResponse login(@Valid @RequestBody LoginRequest request) {
        return authService.login(request);
    }
}
