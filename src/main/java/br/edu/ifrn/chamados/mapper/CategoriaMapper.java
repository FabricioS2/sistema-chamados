package br.edu.ifrn.chamados.mapper;

import br.edu.ifrn.chamados.dto.CategoriaRequest;
import br.edu.ifrn.chamados.dto.CategoriaResponse;
import br.edu.ifrn.chamados.model.Categoria;
import org.mapstruct.Mapper;
import org.mapstruct.Mapping;
import org.mapstruct.MappingTarget;

import java.util.List;

/**
 * Conversao entre a entidade {@link Categoria} e os DTOs de categoria.
 *
 * <p>O relacionamento com o setor e achatado em {@code setorId}, {@code setorNome}
 * e {@code setorSigla} (ex.: {@code setor.nome -> setorNome}).</p>
 */
@Mapper(componentModel = "spring")
public interface CategoriaMapper {

    @Mapping(target = "setorId", source = "setor.id")
    @Mapping(target = "setorNome", source = "setor.nome")
    @Mapping(target = "setorSigla", source = "setor.sigla")
    CategoriaResponse toResponse(Categoria categoria);

    List<CategoriaResponse> toResponseList(List<Categoria> categorias);

    @Mapping(target = "id", ignore = true)
    @Mapping(target = "setor", ignore = true)
    Categoria toEntity(CategoriaRequest request);

    /** Atualizacao parcial: o setor e resolvido pelo service e nao vem do DTO. */
    @Mapping(target = "id", ignore = true)
    @Mapping(target = "setor", ignore = true)
    void updateEntity(CategoriaRequest request, @MappingTarget Categoria categoria);
}
