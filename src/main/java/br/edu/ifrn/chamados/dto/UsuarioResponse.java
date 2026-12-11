package br.edu.ifrn.chamados.dto;

import br.edu.ifrn.chamados.model.TipoUsuario;

/**
 * Representacao de um usuario na resposta da API.
 *
 * <p>A senha nunca aparece: o {@code UsuarioMapper} simplesmente nao mapeia esse campo
 * para o DTO. O setor vem nulo para solicitantes e administradores.</p>
 */
public record UsuarioResponse(
        Long id,
        String nome,
        String email,
        String matricula,
        TipoUsuario tipo,
        boolean ativo,
        Long setorId,
        String setorNome,
        String setorSigla
) {
}
