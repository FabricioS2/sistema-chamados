package br.edu.ifrn.chamados.dto;

import br.edu.ifrn.chamados.model.Prioridade;
import br.edu.ifrn.chamados.model.StatusChamado;

import java.time.LocalDateTime;
import java.util.List;

/**
 * Representacao de um chamado na resposta da API.
 *
 * <p>Os relacionamentos sao achatados em ids e nomes pelo MapStruct. Nas listagens o
 * atributo {@code interacoes} volta vazio; o detalhe ({@code GET /chamados/{id}}) traz o
 * historico completo.</p>
 */
public record ChamadoResponse(
        Long id,
        String titulo,
        String descricao,
        String local,
        Prioridade prioridade,
        StatusChamado status,
        LocalDateTime dataAbertura,
        LocalDateTime dataFechamento,
        String solucao,
        Long solicitanteId,
        String solicitanteNome,
        String solicitanteEmail,
        Long tecnicoId,
        String tecnicoNome,
        Long categoriaId,
        String categoriaNome,
        Long setorId,
        String setorNome,
        String setorSigla,
        List<InteracaoResponse> interacoes
) {
}
