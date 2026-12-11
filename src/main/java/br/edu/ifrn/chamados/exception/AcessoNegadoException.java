package br.edu.ifrn.chamados.exception;

/**
 * Lancada quando o usuario esta autenticado mas nao e dono do recurso (ou nao tem o
 * vinculo exigido para acessa-lo). Traduzida para <b>HTTP 403</b> pelo
 * {@link GlobalExceptionHandler}.
 */
public class AcessoNegadoException extends RuntimeException {

    public AcessoNegadoException(String mensagem) {
        super(mensagem);
    }
}
