package br.edu.ifrn.chamados.dto;

/**
 * Representacao de uma categoria na resposta da API.
 *
 * <p>O setor e "achatado" em campos simples ({@code setorId}, {@code setorNome},
 * {@code setorSigla}) pelo MapStruct, evitando aninhamento desnecessario no JSON.</p>
 */
public record CategoriaResponse(
        Long id,
        String nome,
        String descricao,
        Long setorId,
        String setorNome,
        String setorSigla
) {
}
