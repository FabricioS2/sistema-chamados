package br.edu.ifrn.chamados.controller;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Indice da API em {@code GET /}: conveniencia (fora do escopo minimo do enunciado)
 * para descobrir as rotas disponiveis sem abrir o codigo ou o README.
 *
 * <p>A rota exige token, como todas as demais, exceto {@code /auth/**}.</p>
 */
@RestController
public class ApiIndexController {

    @GetMapping(path = "/", produces = "application/json")
    public Map<String, Object> index() {
        Map<String, Object> indice = new LinkedHashMap<>();
        indice.put("api", "Sistema de Chamados de Suporte do IFRN - versão 2");
        indice.put("descricao", "API REST para abertura, atendimento e histórico de chamados de suporte.");
        indice.put("stack", "Java 21 + Spring Boot 4 + Spring Data JPA + Spring Security/JWT + MapStruct + PostgreSQL + Flyway");
        indice.put("autenticacao", "POST /auth/login devolve um JWT; envie Authorization: Bearer <token> nas demais rotas.");
        indice.put("documentacao", "Veja o README.md, requisicoes.http e a coleção Postman na raiz do repositório.");
        indice.put("paginacao", "Use ?page=0&size=10&sort=dataAbertura,desc (tamanho padrão 10, máximo 50).");
        indice.put("erros", "Toda falha devolve JSON com timestamp, status, mensagem e caminho (401/403 inclusive).");

        Map<String, Object> recursos = new LinkedHashMap<>();
        recursos.put("autenticacao", List.of(
                rota("POST", "/auth/registrar", "cadastro público de SOLICITANTE"),
                rota("POST", "/auth/login", "login; devolve o token JWT")));
        recursos.put("setores", List.of(
                rota("POST", "/setores", "cria um setor (ADMIN)"),
                rota("GET", "/setores", "lista paginada (filtro: nome)"),
                rota("GET", "/setores/{id}", "detalha um setor"),
                rota("PUT", "/setores/{id}", "atualiza um setor (ADMIN)"),
                rota("DELETE", "/setores/{id}", "exclui um setor (ADMIN; 409 se houver chamados vinculados)"),
                rota("GET", "/setores/{id}/categorias", "categorias do setor, paginadas")));
        recursos.put("categorias", List.of(
                rota("POST", "/categorias", "cria uma categoria em um setor (ADMIN)"),
                rota("GET", "/categorias", "lista paginada (filtros: nome, setorId)"),
                rota("GET", "/categorias/{id}", "detalha uma categoria"),
                rota("PUT", "/categorias/{id}", "atualiza uma categoria (ADMIN)"),
                rota("DELETE", "/categorias/{id}", "exclui uma categoria (ADMIN; 409 se houver chamados)")));
        recursos.put("usuarios", List.of(
                rota("POST", "/usuarios", "cadastra usuário/técnico (ADMIN; 409 se o e-mail já existir)"),
                rota("GET", "/usuarios", "lista paginada (ADMIN; filtros: nome, tipo, setorId)"),
                rota("GET", "/usuarios/{id}", "detalha um usuário (ADMIN)"),
                rota("PUT", "/usuarios/{id}", "atualiza um usuário (ADMIN)"),
                rota("PATCH", "/usuarios/{id}/desativar", "desativa um técnico (ADMIN)"),
                rota("GET", "/usuarios/{id}/chamados", "chamados do próprio usuário ou de qualquer um (ADMIN)")));
        recursos.put("chamados", List.of(
                rota("POST", "/chamados", "abre um chamado (SOLICITANTE)"),
                rota("GET", "/chamados", "lista paginada; SOLICITANTE vê os próprios, TECNICO vê o setor, ADMIN vê tudo"),
                rota("GET", "/chamados/{id}", "detalha com o histórico (dono, setor ou ADMIN)"),
                rota("PATCH", "/chamados/{id}/assumir", "técnico do setor assume (ABERTO -> EM_ATENDIMENTO)"),
                rota("PATCH", "/chamados/{id}/resolver", "técnico atribuído resolve (-> RESOLVIDO)"),
                rota("PATCH", "/chamados/{id}/cancelar", "solicitante dono cancela (ABERTO -> CANCELADO)"),
                rota("POST", "/chamados/{id}/interacoes", "solicitante dono ou técnico atribuído registra interação")));
        indice.put("recursos", recursos);

        return indice;
    }

    private Map<String, String> rota(String metodo, String caminho, String descricao) {
        Map<String, String> rota = new LinkedHashMap<>();
        rota.put("metodo", metodo);
        rota.put("caminho", caminho);
        rota.put("descricao", descricao);
        return rota;
    }
}
