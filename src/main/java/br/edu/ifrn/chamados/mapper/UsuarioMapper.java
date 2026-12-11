package br.edu.ifrn.chamados.mapper;

import br.edu.ifrn.chamados.dto.RegistroRequest;
import br.edu.ifrn.chamados.dto.UsuarioRequest;
import br.edu.ifrn.chamados.dto.UsuarioResponse;
import br.edu.ifrn.chamados.dto.LoginResponse;
import br.edu.ifrn.chamados.model.Usuario;
import org.mapstruct.Mapper;
import org.mapstruct.Mapping;
import org.mapstruct.MappingTarget;

import java.util.List;

/**
 * Conversao entre a entidade {@link Usuario} e os DTOs de usuario.
 *
 * <p>A senha e sempre ignorada na entrada (o service grava o hash BCrypt) e nao existe
 * no DTO de resposta, portanto nunca aparece na API.</p>
 */
@Mapper(componentModel = "spring")
public interface UsuarioMapper {

    @Mapping(target = "setorId", source = "setor.id")
    @Mapping(target = "setorNome", source = "setor.nome")
    @Mapping(target = "setorSigla", source = "setor.sigla")
    UsuarioResponse toResponse(Usuario usuario);

    List<UsuarioResponse> toResponseList(List<Usuario> usuarios);

    /** Resposta de login: o token e a expiracao vem do JwtService, os dados do usuario da entidade. */
    @Mapping(target = "token", source = "token")
    @Mapping(target = "tipo", constant = "Bearer")
    @Mapping(target = "expiraEm", source = "expiraEm")
    @Mapping(target = "usuarioId", source = "usuario.id")
    @Mapping(target = "nome", source = "usuario.nome")
    @Mapping(target = "email", source = "usuario.email")
    @Mapping(target = "perfil", source = "usuario.tipo")
    LoginResponse toLoginResponse(Usuario usuario, String token, long expiraEm);

    @Mapping(target = "id", ignore = true)
    @Mapping(target = "senha", ignore = true)
    @Mapping(target = "ativo", ignore = true)
    @Mapping(target = "setor", ignore = true)
    @Mapping(target = "authorities", ignore = true)
    Usuario toEntity(UsuarioRequest request);

    /** Cadastro publico: sempre cria SOLICITANTE; tipo e setor sao definidos no service. */
    @Mapping(target = "id", ignore = true)
    @Mapping(target = "senha", ignore = true)
    @Mapping(target = "ativo", ignore = true)
    @Mapping(target = "setor", ignore = true)
    @Mapping(target = "tipo", ignore = true)
    @Mapping(target = "authorities", ignore = true)
    Usuario toEntity(RegistroRequest request);

    /** Atualizacao parcial: senha, ativo, id e setor ficam a cargo do service. */
    @Mapping(target = "id", ignore = true)
    @Mapping(target = "senha", ignore = true)
    @Mapping(target = "ativo", ignore = true)
    @Mapping(target = "setor", ignore = true)
    @Mapping(target = "authorities", ignore = true)
    void updateEntity(UsuarioRequest request, @MappingTarget Usuario usuario);
}
