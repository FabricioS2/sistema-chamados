package br.edu.ifrn.chamados.mapper;

import br.edu.ifrn.chamados.dto.SetorRequest;
import br.edu.ifrn.chamados.dto.SetorResponse;
import br.edu.ifrn.chamados.model.Setor;
import org.mapstruct.Mapper;
import org.mapstruct.Mapping;
import org.mapstruct.MappingTarget;

import java.util.List;

/**
 * Conversao entre a entidade {@link Setor} e os DTOs de setor.
 *
 * <p>O {@code componentModel = "spring"} faz o MapStruct gerar uma implementacao
 * anotada com {@code @Component}, injetada por construtor nos services.</p>
 */
@Mapper(componentModel = "spring")
public interface SetorMapper {

    SetorResponse toResponse(Setor setor);

    List<SetorResponse> toResponseList(List<Setor> setores);

    @Mapping(target = "id", ignore = true)
    @Mapping(target = "categorias", ignore = true)
    @Mapping(target = "tecnicos", ignore = true)
    Setor toEntity(SetorRequest request);

    /** Atualizacao parcial: apenas nome e sigla sao sobrescritos. */
    @Mapping(target = "id", ignore = true)
    @Mapping(target = "categorias", ignore = true)
    @Mapping(target = "tecnicos", ignore = true)
    void updateEntity(SetorRequest request, @MappingTarget Setor setor);
}
