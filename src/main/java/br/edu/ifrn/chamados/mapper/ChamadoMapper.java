package br.edu.ifrn.chamados.mapper;

import br.edu.ifrn.chamados.dto.ChamadoRequest;
import br.edu.ifrn.chamados.dto.ChamadoResponse;
import br.edu.ifrn.chamados.dto.InteracaoResponse;
import br.edu.ifrn.chamados.model.Chamado;
import org.mapstruct.Mapper;
import org.mapstruct.Mapping;

import java.util.List;

/**
 * Conversao entre a entidade {@link Chamado} e os DTOs de chamado.
 *
 * <p>Todos os relacionamentos sao achatados em ids/nomes no DTO de resposta. Os campos
 * que o cliente nao pode definir (id, status, datas, solucao, relacionamentos e
 * interacoes) sao ignorados ao criar a entidade.</p>
 */
@Mapper(componentModel = "spring")
public interface ChamadoMapper {

    @Mapping(target = "solicitanteId", source = "solicitante.id")
    @Mapping(target = "solicitanteNome", source = "solicitante.nome")
    @Mapping(target = "solicitanteEmail", source = "solicitante.email")
    @Mapping(target = "tecnicoId", source = "tecnico.id")
    @Mapping(target = "tecnicoNome", source = "tecnico.nome")
    @Mapping(target = "categoriaId", source = "categoria.id")
    @Mapping(target = "categoriaNome", source = "categoria.nome")
    @Mapping(target = "setorId", source = "categoria.setor.id")
    @Mapping(target = "setorNome", source = "categoria.setor.nome")
    @Mapping(target = "setorSigla", source = "categoria.setor.sigla")
    @Mapping(target = "interacoes", expression = "java(java.util.List.of())")
    ChamadoResponse toResponse(Chamado chamado);

    List<ChamadoResponse> toResponseList(List<Chamado> chamados);

    /** Detalhe do chamado com o historico de interacoes convertido em lista pelo MapStruct. */
    @Mapping(target = "id", source = "chamado.id")
    @Mapping(target = "titulo", source = "chamado.titulo")
    @Mapping(target = "descricao", source = "chamado.descricao")
    @Mapping(target = "local", source = "chamado.local")
    @Mapping(target = "prioridade", source = "chamado.prioridade")
    @Mapping(target = "status", source = "chamado.status")
    @Mapping(target = "dataAbertura", source = "chamado.dataAbertura")
    @Mapping(target = "dataFechamento", source = "chamado.dataFechamento")
    @Mapping(target = "solucao", source = "chamado.solucao")
    @Mapping(target = "solicitanteId", source = "chamado.solicitante.id")
    @Mapping(target = "solicitanteNome", source = "chamado.solicitante.nome")
    @Mapping(target = "solicitanteEmail", source = "chamado.solicitante.email")
    @Mapping(target = "tecnicoId", source = "chamado.tecnico.id")
    @Mapping(target = "tecnicoNome", source = "chamado.tecnico.nome")
    @Mapping(target = "categoriaId", source = "chamado.categoria.id")
    @Mapping(target = "categoriaNome", source = "chamado.categoria.nome")
    @Mapping(target = "setorId", source = "chamado.categoria.setor.id")
    @Mapping(target = "setorNome", source = "chamado.categoria.setor.nome")
    @Mapping(target = "setorSigla", source = "chamado.categoria.setor.sigla")
    @Mapping(target = "interacoes", source = "interacoes")
    ChamadoResponse toResponseComInteracoes(Chamado chamado, List<InteracaoResponse> interacoes);

    @Mapping(target = "id", ignore = true)
    @Mapping(target = "status", ignore = true)
    @Mapping(target = "dataAbertura", ignore = true)
    @Mapping(target = "dataFechamento", ignore = true)
    @Mapping(target = "solucao", ignore = true)
    @Mapping(target = "solicitante", ignore = true)
    @Mapping(target = "categoria", ignore = true)
    @Mapping(target = "tecnico", ignore = true)
    @Mapping(target = "interacoes", ignore = true)
    Chamado toEntity(ChamadoRequest request);
}
