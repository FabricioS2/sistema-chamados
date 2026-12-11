package br.edu.ifrn.chamados.dto;

import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/**
 * Corpo de {@code POST /auth/registrar}.
 *
 * <p>O cadastro publico cria sempre um usuario do tipo SOLICITANTE; perfis TECNICO e
 * ADMIN so podem ser criados por um administrador em {@code POST /usuarios}.</p>
 */
public record RegistroRequest(

        @NotBlank(message = "O nome é obrigatório.")
        @Size(max = 120, message = "O nome deve ter no máximo 120 caracteres.")
        String nome,

        @NotBlank(message = "O e-mail é obrigatório.")
        @Email(message = "O e-mail informado é inválido.")
        @Size(max = 160, message = "O e-mail deve ter no máximo 160 caracteres.")
        String email,

        @NotBlank(message = "A senha é obrigatória.")
        @Size(min = 6, max = 72, message = "A senha deve ter entre 6 e 72 caracteres.")
        String senha,

        @NotBlank(message = "A matrícula é obrigatória.")
        @Size(max = 30, message = "A matrícula deve ter no máximo 30 caracteres.")
        String matricula
) {
}
