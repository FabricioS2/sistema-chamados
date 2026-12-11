package br.edu.ifrn.chamados.dto;

import br.edu.ifrn.chamados.model.TipoUsuario;

/**
 * Resposta de {@code POST /auth/login}.
 *
 * @param token      JWT a ser enviado em {@code Authorization: Bearer <token>}
 * @param tipo       sempre "Bearer"
 * @param expiraEm   validade do token em segundos
 * @param usuarioId  id do usuario autenticado
 * @param nome       nome do usuario
 * @param email      e-mail do usuario (subject do token)
 * @param perfil     ADMIN, SOLICITANTE ou TECNICO
 */
public record LoginResponse(
        String token,
        String tipo,
        long expiraEm,
        Long usuarioId,
        String nome,
        String email,
        TipoUsuario perfil
) {
}
