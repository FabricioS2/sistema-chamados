package br.edu.ifrn.chamados.dto;

import br.edu.ifrn.chamados.model.TipoUsuario;

import java.time.LocalDateTime;

/**
 * Interacao (andamento) registrada no historico do chamado.
 */
public record InteracaoResponse(
        Long id,
        String texto,
        LocalDateTime dataHora,
        Long autorId,
        String autorNome,
        TipoUsuario autorTipo
) {
}
