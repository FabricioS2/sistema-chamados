#!/usr/bin/env python3
"""Demonstração ponta a ponta do caminho feliz da API do Sistema de Chamados do IFRN.

O script percorre TODOS os recursos da API (auth, setores, categorias, usuários e
chamados) executando apenas operações que devem terminar com sucesso, e imprime a
requisição e o resultado de cada ação. Ao final, gera também um relatório HTML
didático e autocontido (sem rede) com todas as etapas, explicações e JSONs.

Pré-requisitos:
    docker compose up --build -d

Uso:
    python3 scripts/demo_caminho_feliz.py
    python3 scripts/demo_caminho_feliz.py --base-url http://localhost:8080
    python3 scripts/demo_caminho_feliz.py --html /tmp/relatorio.html

Por padrão o relatório é salvo em demo_caminho_feliz.html na raiz do projeto.

Usa apenas a biblioteca padrão do Python (sem dependências externas).
As credenciais do ADMIN e do TÉCNICO do seed podem ser sobrescritas pelas variáveis
de ambiente DEMO_ADMIN_EMAIL, DEMO_ADMIN_SENHA, DEMO_TECNICO_EMAIL e DEMO_TECNICO_SENHA.
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from http import HTTPStatus
from pathlib import Path
from typing import Any

SEPARADOR = "=" * 78

# Códigos ANSI para deixar a saída mais legível no terminal.
RESET = "\033[0m"
NEGRITO = "\033[1m"
CIANO = "\033[96m"
AZUL = "\033[94m"
VERDE = "\033[92m"
AMARELO = "\033[93m"
MAGENTA = "\033[95m"
VERMELHO = "\033[91m"
CINZA = "\033[90m"

PADRAO_JSON = re.compile(
    r'("(?:\\.|[^"\\])*")(\s*:)?'
    r"|\b(true|false|null)\b"
    r"|(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)"
)

# Metadados didáticos usados no relatório HTML: título da ação -> (grupo, explicação).
GUIA_ACOES: dict[str, tuple[str, str]] = {
    "Login do ADMIN (usuário do seed)": (
        "Autenticação e visão geral",
        "Autentica com e-mail e senha do usuário ADMIN criado pela migration de seed. "
        "A API confere o hash BCrypt e devolve um token JWT com o perfil ADMIN; esse token "
        "será enviado no cabeçalho Authorization: Bearer nas operações administrativas.",
    ),
    "Login do TÉCNICO do seed (Carlos, setor COTIC)": (
        "Autenticação e visão geral",
        "Autentica o técnico Carlos, lotado no setor COTIC. O token carrega o perfil TECNICO "
        "e será usado para assumir e resolver um chamado do setor dele.",
    ),
    "Índice da API: visão geral dos recursos disponíveis": (
        "Autenticação e visão geral",
        "Mostra um resumo dos recursos e da stack da API. A rota exige token porque, exceto "
        "POST /auth/registrar e POST /auth/login, todos os endpoints são protegidos.",
    ),
    "Cadastro público de um novo SOLICITANTE": (
        "Autenticação e visão geral",
        "Cria um novo usuário do tipo SOLICITANTE com senha gravada em BCrypt. O cadastro "
        "público nunca permite escolher ADMIN/TECNICO e a resposta nunca devolve a senha.",
    ),
    "Login do novo SOLICITANTE": (
        "Autenticação e visão geral",
        "Autentica o solicitante recém-criado. O perfil SOLICITANTE pode abrir chamados e "
        "consultar apenas os próprios chamados.",
    ),
    "Listar setores (paginado e ordenado por nome)": (
        "Setores e categorias",
        "Lista os setores usando Pageable (page, size, sort). O envelope de resposta traz "
        "content, page, size, totalElements e totalPages. Localizamos o setor COTIC do seed.",
    ),
    "Filtrar setores por nome (contém, sem diferenciar maiúsculas)": (
        "Setores e categorias",
        "Aplica o filtro opcional nome com busca por trecho (LIKE) sem diferenciar maiúsculas "
        "de minúsculas. Filtros não informados são ignorados e os informados podem ser combinados.",
    ),
    "Detalhar o setor COTIC": (
        "Setores e categorias",
        "Busca um setor pelo id. Se o setor não existir, o service lança "
        "RecursoNaoEncontradoException e o tratamento global devolve 404 com JSON padronizado.",
    ),
    "Listar as categorias do setor COTIC": (
        "Setores e categorias",
        "Lista as categorias de um setor pela rota aninhada /setores/{id}/categorias. O setor "
        "responsável por um chamado é sempre o setor da sua categoria; aqui localizamos "
        "'Equipamentos de Informática' para usar no fluxo de chamados.",
    ),
    "Criar setor temporário (ADMIN)": (
        "Setores e categorias",
        "O ADMIN cria um setor novo com sigla única e recebe 201 Created com header Location. "
        "Esse setor temporário será usado para demonstrar o CRUD completo sem afetar os chamados do seed.",
    ),
    "Atualizar o setor temporário (ADMIN)": (
        "Setores e categorias",
        "O ADMIN altera nome e sigla pelo PUT. O service verifica se a sigla já pertence a "
        "outro setor para evitar duplicidade.",
    ),
    "Criar categoria temporária vinculada ao setor temporário (ADMIN)": (
        "Setores e categorias",
        "O ADMIN cria uma categoria vinculada ao setor temporário. A resposta usa DTO com o "
        "relacionamento achatado em setorId, setorNome e setorSigla, gerado pelo MapStruct.",
    ),
    "Atualizar a categoria temporária (ADMIN)": (
        "Setores e categorias",
        "O ADMIN atualiza nome, descrição e setor da categoria via PUT, usando atualização "
        "com @MappingTarget no mapper MapStruct.",
    ),
    "Detalhar a categoria temporária (relacionamento com setor achatado no DTO)": (
        "Setores e categorias",
        "Consulta a categoria por id e mostra que o controller devolve apenas DTO, nunca a "
        "entidade JPA, com os dados do setor achatados.",
    ),
    "Listar categorias filtrando por nome e setor": (
        "Setores e categorias",
        "Combina os filtros opcionais nome (contém) e setorId na mesma consulta, com paginação "
        "e ordenação feitas pelo Spring Data JPA.",
    ),
    "Listar as categorias do setor temporário": (
        "Setores e categorias",
        "Demonstra novamente a listagem paginada de categorias de um setor específico, agora "
        "com o setor temporário antes da exclusão.",
    ),
    "Excluir a categoria temporária (ADMIN)": (
        "Setores e categorias",
        "O ADMIN exclui uma categoria sem chamados vinculados e recebe 204 No Content. Se "
        "houvesse chamados vinculados, a regra 8 impediria a exclusão com 409 Conflict.",
    ),
    "Excluir o setor temporário, já sem vínculos (ADMIN)": (
        "Setores e categorias",
        "O ADMIN exclui o setor temporário depois de remover a categoria. A regra 8 também "
        "proíbe excluir setor com chamados vinculados, categorias ou técnicos.",
    ),
    "Listar categorias com filtros de nome e setor (COTIC)": (
        "Setores e categorias",
        "Usa filtros combinados de nome e setor para localizar a categoria do seed que será "
        "usada na abertura dos chamados.",
    ),
    "Detalhar a categoria que será usada no chamado": (
        "Setores e categorias",
        "Mostra os dados da categoria do seed e o setor achatado antes de abrirmos o chamado.",
    ),
    "Cadastrar um TÉCNICO temporário vinculado à COTIC (ADMIN)": (
        "Usuários",
        "O ADMIN cadastra um TÉCNICO vinculado ao setor COTIC. Técnico precisa de setor; a "
        "senha é obrigatória, gravada com BCrypt e não aparece em nenhuma resposta da API.",
    ),
    "Atualizar o técnico temporário (ADMIN)": (
        "Usuários",
        "O ADMIN edita os dados do técnico sem enviar senha: quando a senha vem nula, o service "
        "preserva o hash atual.",
    ),
    "Detalhar o técnico temporário (ADMIN)": (
        "Usuários",
        "Consulta administrativa do usuário criado. O DTO de resposta mostra tipo, ativo e "
        "dados do setor, mas não possui campo de senha.",
    ),
    "Listar usuários filtrando por nome, tipo e setor (ADMIN)": (
        "Usuários",
        "Combina os filtros opcionais nome, tipo e setorId com paginação e ordenação, "
        "retornando apenas usuários que atendem a todos os critérios informados.",
    ),
    "Listar todos os usuários (paginado, ADMIN)": (
        "Usuários",
        "Listagem paginada e ordenada de todos os usuários. Em um banco limpo, este é o ponto "
        "em que aparecem os 8 usuários do seed mais os 2 criados pelo script.",
    ),
    "Desativar o técnico temporário (ADMIN)": (
        "Usuários",
        "O ADMIN desativa o técnico temporário (ativo=false). Usuários desativados não "
        "conseguem autenticar e tokens já emitidos deixam de autenticar porque o filtro JWT "
        "recarrega o usuário do banco a cada requisição.",
    ),
    "Abrir chamado como SOLICITANTE (sem informar prioridade -> padrão MEDIA)": (
        "Chamados",
        "O SOLICITANTE abre um chamado sem informar prioridade. Regra 1: o chamado nasce "
        "ABERTO, com dataAbertura preenchida pelo sistema e prioridade padrão MEDIA. O "
        "solicitante vem do token JWT, nunca do corpo da requisição.",
    ),
    "Detalhar o chamado recém-aberto": (
        "Chamados",
        "GET /chamados/{id} devolve o chamado com a lista de interações (vazia no início). "
        "O solicitante só pode consultar os próprios chamados.",
    ),
    "Listar os chamados do SOLICITANTE (ele vê apenas os próprios)": (
        "Chamados",
        "Mesmo que envie filtros, o service força solicitanteId para o usuário autenticado: "
        "o perfil SOLICITANTE enxerga apenas os próprios chamados.",
    ),
    "Listar chamados do usuário com filtro de status": (
        "Chamados",
        "Usa GET /usuarios/{id}/chamados com filtro opcional status (e paginação). O próprio "
        "usuário ou um ADMIN pode consultar essa listagem.",
    ),
    "Filtrar chamados (ADMIN): status, prioridade, setor, categoria, solicitante e período": (
        "Chamados",
        "O ADMIN combina filtros de status, prioridade, setor, categoria, solicitante e período "
        "de abertura (dataInicio/dataFim), com paginação e ordenação por dataAbertura.",
    ),
    "Técnico da COTIC assume o chamado": (
        "Chamados",
        "Regra 3: um TÉCNICO assume um chamado ABERTO cuja categoria pertence ao setor dele. "
        "O status muda para EM_ATENDIMENTO e ele passa a ser o técnico atribuído. Se fosse de "
        "outro setor, o service devolveria 409 Conflict.",
    ),
    "Filtrar chamados (ADMIN) incluindo o técnico atribuído": (
        "Chamados",
        "Agora o ADMIN filtra por status EM_ATENDIMENTO e tecnicoId, confirmando que o técnico "
        "autenticado foi gravado como responsável pelo chamado.",
    ),
    "Solicitante registra uma interação no chamado": (
        "Chamados",
        "Regra 7: o solicitante dono registra uma interação. O autor vem do token e dataHora "
        "é preenchida pelo sistema; a resposta é 201 Created.",
    ),
    "Técnico atribuído registra uma interação no chamado": (
        "Chamados",
        "O técnico atribuído também registra uma interação no histórico, mostrando que os dois "
        "participantes do atendimento podem acompanhar o andamento.",
    ),
    "Detalhar o chamado com o histórico de interações": (
        "Chamados",
        "O detalhe do chamado traz as duas interações em ordem cronológica. O MapStruct converte "
        "a lista de entidades Interacao em uma lista de InteracaoResponse.",
    ),
    "Técnico atribuído resolve o chamado informando a solução": (
        "Chamados",
        "Regra 4: somente o técnico atribuído pode resolver o chamado, informando a solução "
        "obrigatória. O status vira RESOLVIDO e dataFechamento é preenchida pelo sistema.",
    ),
    "Listar chamados do solicitante com status RESOLVIDO": (
        "Chamados",
        "Filtra os chamados do solicitante por status RESOLVIDO para confirmar o encerramento "
        "e o histórico preservado.",
    ),
    "Abrir segundo chamado com prioridade ALTA (para demonstrar cancelamento)": (
        "Chamados",
        "Agora o solicitante informa prioridade ALTA. A regra 1 só aplica MEDIA quando a "
        "prioridade não é informada; este chamado servirá para demonstrar o cancelamento.",
    ),
    "Próprio solicitante cancela o chamado enquanto está ABERTO": (
        "Chamados",
        "Regra 5: somente o próprio solicitante pode cancelar e apenas enquanto o chamado está "
        "ABERTO. O status vira CANCELADO e dataFechamento é preenchida.",
    ),
    "Listar chamados (ADMIN): visão geral paginada de todos os chamados": (
        "Chamados",
        "Visão geral paginada de todos os chamados. O ADMIN enxerga tudo: os 4 chamados do seed "
        "mais os 2 criados neste caminho feliz (um RESOLVIDO e um CANCELADO).",
    ),
}

@dataclass(frozen=True)
class GrupoInfo:
    """Conteúdo didático de cada seção do relatório HTML."""

    nome: str
    slug: str
    intro: str
    por_que: str
    resumo_feito: str
    resumo_aprendido: str


GRUPOS_INFO: list[GrupoInfo] = [
    GrupoInfo(
        nome="Autenticação e visão geral",
        slug="autenticacao",
        intro=(
            "Tudo começa com autenticação. A API é stateless: o login devolve um JWT assinado que "
            "identifica o usuário e seu perfil (ADMIN, SOLICITANTE ou TECNICO), e esse token é enviado "
            "no cabeçalho Authorization: Bearer em todas as chamadas seguintes. O cadastro público "
            "sempre cria um SOLICITANTE."
        ),
        por_que=(
            "Autenticação responde “quem é você” e autorização responde “o que você pode fazer”. "
            "Com JWT a API não precisa guardar sessão no servidor (stateless), e o Spring Security "
            "aplica regras por URL, por método (@PreAuthorize) e por dono do recurso. O hash BCrypt "
            "protege as senhas mesmo que o banco seja exposto."
        ),
        resumo_feito=(
            "autenticou o ADMIN e o TÉCNICO do seed, cadastrou e autenticou um novo SOLICITANTE e "
            "apresentou o índice de recursos da API."
        ),
        resumo_aprendido=(
            "login com BCrypt + JWT, perfis ADMIN/TECNICO/SOLICITANTE, cadastro público que sempre "
            "cria SOLICITANTE e rotas protegidas exigindo Authorization: Bearer."
        ),
    ),
    GrupoInfo(
        nome="Setores e categorias",
        slug="setores-categorias",
        intro=(
            "Setores organizam o atendimento (ex.: COTIC, Manutenção) e cada categoria pertence a um "
            "setor — é o setor da categoria que define para onde o chamado vai. O ADMIN demonstra o "
            "CRUD completo com um setor e uma categoria temporários, que são excluídos ao final; "
            "depois usamos uma categoria do seed para o fluxo de chamados."
        ),
        por_que=(
            "Setor e Categoria organizam o domínio e determinam o roteamento do chamado. Usar DTOs "
            "com MapStruct evita expor entidades JPA e mantém o contrato da API estável; paginação "
            "com Pageable e filtros combináveis evitam respostas gigantes e consultas desnecessárias."
        ),
        resumo_feito=(
            "listou e filtrou setores, criou, atualizou e excluiu um setor e uma categoria temporários, "
            "listou categorias por setor e localizou a categoria do COTIC usada nos chamados."
        ),
        resumo_aprendido=(
            "CRUD em camadas, paginação com Pageable, filtros combináveis com @Query, DTOs com "
            "relacionamento achatado, atualização com @MappingTarget e a Regra 8 (não excluir setor "
            "ou categoria com chamados vinculados)."
        ),
    ),
    GrupoInfo(
        nome="Usuários",
        slug="usuarios",
        intro=(
            "O ADMIN mantém o cadastro de usuários. Para ser TÉCNICO é obrigatório estar vinculado a "
            "um setor. Criamos um técnico temporário, editamos seus dados, listamos com filtros e o "
            "desativamos. A senha é gravada com BCrypt e nunca aparece nas respostas."
        ),
        por_que=(
            "Usuários são a identidade do domínio e participam de todas as regras de negócio: quem "
            "abre, quem assume, quem resolve e quem interage. Separar perfis e nunca devolver senha "
            "são requisitos básicos de segurança corporativa; desativar um usuário precisa invalidar "
            "novos logins e tokens já emitidos."
        ),
        resumo_feito=(
            "cadastrou um TÉCNICO temporário vinculado à COTIC, atualizou seus dados, consultou e "
            "filtrou usuários e o desativou ao final."
        ),
        resumo_aprendido=(
            "vínculo obrigatório de TÉCNICO com setor, senha BCrypt nunca retornada, atualização "
            "preservando a senha quando omitida, desativação invalidando login/tokens e DTOs/MapStruct "
            "para não vazar campos sensíveis."
        ),
    ),
    GrupoInfo(
        nome="Chamados",
        slug="chamados",
        intro=(
            "Aqui acontece o ciclo de vida completo. Um SOLICITANTE abre chamados, um TÉCNICO do "
            "setor da categoria assume e registra o andamento, o solicitante também interage e o "
            "técnico encerra com a solução. Também mostramos o cancelamento pelo próprio solicitante "
            "e as consultas com paginação, filtros e controle de visibilidade por perfil."
        ),
        por_que=(
            "Chamados concentram o ciclo de vida e as regras de negócio do sistema. Centralizar as "
            "transições no service garante que qualquer cliente (web, mobile, Postman) obedeça às "
            "mesmas regras. O recorte por perfil, setor e dono protege os dados e impede que um "
            "usuário acesse ou altere o chamado de outro."
        ),
        resumo_feito=(
            "abriu dois chamados como novo SOLICITANTE, o TÉCNICO Carlos assumiu o primeiro, os dois "
            "registraram interações, o técnico resolveu com solução e o solicitante cancelou o segundo; "
            "também consultou chamados com filtros, paginação e visibilidade por perfil."
        ),
        resumo_aprendido=(
            "máquina de estados ABERTO → EM_ATENDIMENTO → RESOLVIDO e ABERTO → CANCELADO, prioridade "
            "padrão MEDIA, regras 1 a 7, identidade sempre vinda do JWT, visibilidade por perfil/setor/dono "
            "e DTOs de entrada e saída."
        ),
    ),
]

REGRAS_POR_ACAO: dict[str, list[str]] = {
    "Excluir a categoria temporária (ADMIN)": ["Regra 8"],
    "Excluir o setor temporário, já sem vínculos (ADMIN)": ["Regra 8"],
    "Abrir chamado como SOLICITANTE (sem informar prioridade -> padrão MEDIA)": ["Regra 1", "Regra 2"],
    "Técnico da COTIC assume o chamado": ["Regra 3"],
    "Solicitante registra uma interação no chamado": ["Regra 7"],
    "Técnico atribuído registra uma interação no chamado": ["Regra 7"],
    "Técnico atribuído resolve o chamado informando a solução": ["Regra 4"],
    "Abrir segundo chamado com prioridade ALTA (para demonstrar cancelamento)": ["Regra 1", "Regra 2"],
    "Próprio solicitante cancela o chamado enquanto está ABERTO": ["Regra 5"],
}

TIMELINE_POR_ACAO: dict[str, str] = {
    "Abrir chamado como SOLICITANTE (sem informar prioridade -> padrão MEDIA)": "resolvido:0",
    "Detalhar o chamado recém-aberto": "resolvido:0",
    "Listar os chamados do SOLICITANTE (ele vê apenas os próprios)": "resolvido:0",
    "Listar chamados do usuário com filtro de status": "resolvido:0",
    "Filtrar chamados (ADMIN): status, prioridade, setor, categoria, solicitante e período": "resolvido:0",
    "Técnico da COTIC assume o chamado": "resolvido:1",
    "Filtrar chamados (ADMIN) incluindo o técnico atribuído": "resolvido:1",
    "Solicitante registra uma interação no chamado": "resolvido:1",
    "Técnico atribuído registra uma interação no chamado": "resolvido:1",
    "Detalhar o chamado com o histórico de interações": "resolvido:1",
    "Técnico atribuído resolve o chamado informando a solução": "resolvido:2",
    "Listar chamados do solicitante com status RESOLVIDO": "resolvido:2",
    "Abrir segundo chamado com prioridade ALTA (para demonstrar cancelamento)": "cancelado:0",
    "Próprio solicitante cancela o chamado enquanto está ABERTO": "cancelado:1",
    "Listar chamados (ADMIN): visão geral paginada de todos os chamados": "cancelado:1",
}


@dataclass
class Acao:
    """Uma ação executada contra a API, usada para gerar o relatório HTML."""

    numero: int
    grupo: str
    titulo: str
    explicacao: str
    metodo: str
    url: str
    corpo: Any
    status: int
    frase_status: str
    resposta: Any
    sucesso: bool
    regras: list[str]
    entidades: list[str]
    executor_papel: str
    executor_detalhe: str
    alteracoes: dict[str, dict[str, Any]] | None
    timeline: str | None


class Cores:
    """Aplica ou remove cores ANSI conforme a opção escolhida."""

    def __init__(self, ativo: bool) -> None:
        self.ativo = ativo

    def pintar(self, texto: str, *codigos: str) -> str:
        if not self.ativo or not codigos:
            return texto
        return "".join(codigos) + texto + RESET

    def titulo(self, numero: int, titulo: str) -> str:
        return self.pintar(f"[{numero:02d}] {titulo}", NEGRITO, CIANO)

    def metodo(self, metodo: str) -> str:
        cor = {
            "GET": CIANO,
            "POST": VERDE,
            "PUT": AMARELO,
            "PATCH": MAGENTA,
            "DELETE": VERMELHO,
        }.get(metodo, NEGRITO)
        return self.pintar(metodo, NEGRITO, cor)

    def status(self, status: int) -> str:
        if 200 <= status < 300:
            cor = VERDE
        elif 300 <= status < 400:
            cor = CIANO
        elif 400 <= status < 500:
            cor = AMARELO
        else:
            cor = VERMELHO
        return self.pintar(str(status), NEGRITO, cor)

    def json(self, texto: str) -> str:
        if not self.ativo:
            return texto

        def destacar(match: re.Match[str]) -> str:
            chave, dois_pontos, booleano_ou_null, numero = match.groups()
            if chave is not None:
                if dois_pontos is not None:
                    return f"{self.pintar(chave, AZUL)}{dois_pontos}"
                return self.pintar(chave, VERDE)
            if booleano_ou_null is not None:
                return self.pintar(booleano_ou_null, MAGENTA)
            return self.pintar(numero, AMARELO)

        return PADRAO_JSON.sub(destacar, texto)

    def cor(self, texto: str, *codigos: str) -> str:
        return self.pintar(texto, *codigos)

ADMIN_EMAIL_PADRAO = "admin@ifrn.edu.br"
ADMIN_SENHA_PADRAO = "Admin@2026"
TECNICO_EMAIL_PADRAO = "carlos.pereira@ifrn.edu.br"
TECNICO_SENHA_PADRAO = "ifrn@2026"


class ApiError(RuntimeError):
    """Resposta HTTP diferente da esperada."""

    def __init__(self, metodo: str, caminho: str, status: int, corpo: Any) -> None:
        self.metodo = metodo
        self.caminho = caminho
        self.status = status
        self.corpo = corpo
        texto = corpo if isinstance(corpo, str) else json.dumps(corpo, ensure_ascii=False)
        super().__init__(f"{metodo} {caminho} retornou HTTP {status}: {texto}")


def redigir_senhas(valor: Any) -> Any:
    """Oculta campos de senha do corpo de requisição exibido no terminal."""
    if isinstance(valor, dict):
        return {
            chave: ("***" if chave.lower() == "senha" else redigir_senhas(item))
            for chave, item in valor.items()
        }
    if isinstance(valor, list):
        return [redigir_senhas(item) for item in valor]
    return valor


class Api:
    """Cliente HTTP mínimo, baseado em urllib, que imprime cada ação e resultado."""

    def __init__(self, base_url: str, cores: Cores, timeout: float = 20.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.cores = cores
        self.timeout = timeout
        self.acao = 0
        self.acoes: list[Acao] = []
        self.identidades: dict[str, tuple[str, str]] = {}
        self.estados: dict[tuple[str, str], dict[str, Any]] = {}

    def definir_identidade(self, token: str, papel: str, detalhe: str) -> None:
        """Associa um token JWT ao chip de identidade exibido no relatório."""
        self.identidades[token] = (papel, detalhe)

    def _resolver_identidade(self, token: str | None, titulo: str) -> tuple[str, str]:
        if token and token in self.identidades:
            return self.identidades[token]
        if not token:
            if titulo.startswith("Login do ADMIN"):
                return "ADMIN", "seed · login"
            if titulo.startswith("Login do TÉCNICO"):
                return "TECNICO", "Carlos · COTIC · login"
            if titulo.startswith("Login do novo"):
                return "SOLICITANTE", "novo · login"
            if titulo.startswith("Cadastro público"):
                return "PÚBLICO", "cadastro de solicitante"
        return "PÚBLICO", "sem autenticação"

    def _entidades_da_acao(self, grupo: str, titulo: str) -> list[str]:
        if grupo == "Autenticação e visão geral":
            return [] if titulo.startswith("Índice") else ["Usuario"]
        if grupo == "Setores e categorias":
            return ["Categoria"] if "categoria" in titulo.lower() else ["Setor"]
        if grupo == "Usuários":
            return ["Usuario"]
        if grupo == "Chamados":
            minusculo = titulo.lower()
            if "interaç" in minusculo or "histórico" in minusculo:
                return ["Chamado", "Interacao"]
            return ["Chamado"]
        return []

    @staticmethod
    def _normalizar_para_diff(valor: Any) -> Any:
        """Ignora diferenças de precisão de timestamp (nanossegundos x microssegundos do PostgreSQL)."""
        if isinstance(valor, str):
            return re.sub(r"(\.\d{6})\d+", r"\1", valor)
        if isinstance(valor, list):
            return [Api._normalizar_para_diff(item) for item in valor]
        if isinstance(valor, dict):
            return {
                chave: Api._normalizar_para_diff(item)
                for chave, item in valor.items()
            }
        return valor

    def _registrar_alteracoes(
        self, metodo: str, url_exibida: str, resultado: Any
    ) -> dict[str, dict[str, Any]] | None:
        """Calcula o antes/depois de PUT/PATCH usando os snapshots das respostas anteriores."""
        caminho = url_exibida.split("?", 1)[0]
        tipos = {
            "setores": "Setor",
            "categorias": "Categoria",
            "usuarios": "Usuario",
            "chamados": "Chamado",
        }
        item = re.match(r"^/(setores|categorias|usuarios|chamados)/(\d+)(?:/.*)?$", caminho)
        colecao = re.match(r"^/(setores|categorias|usuarios|chamados)$", caminho)
        alteracoes: dict[str, dict[str, Any]] | None = None

        if (
            metodo == "POST"
            and colecao
            and isinstance(resultado, dict)
            and resultado.get("id") is not None
        ):
            tipo = tipos[colecao.group(1)]
            self.estados[(tipo, str(resultado["id"]))] = json.loads(
                json.dumps(resultado, ensure_ascii=False)
            )

        if metodo in ("PUT", "PATCH") and item and isinstance(resultado, dict):
            tipo = tipos[item.group(1)]
            chave = (tipo, item.group(2))
            antes = self.estados.get(chave)
            depois = resultado
            if isinstance(antes, dict):
                alteracoes = {}
                for campo in sorted(set(antes) | set(depois)):
                    valor_antes = self._normalizar_para_diff(antes.get(campo))
                    valor_depois = self._normalizar_para_diff(depois.get(campo))
                    if valor_antes != valor_depois:
                        alteracoes[campo] = {
                            "antes": antes.get(campo),
                            "depois": depois.get(campo),
                        }
                if not alteracoes:
                    alteracoes = None
            self.estados[chave] = json.loads(json.dumps(resultado, ensure_ascii=False))

        return alteracoes

    def _montar_url(self, caminho: str, params: dict[str, Any] | None) -> str:
        if not caminho.startswith("/"):
            caminho = "/" + caminho
        url = self.base_url + caminho
        if params:
            filtrados = {k: v for k, v in params.items() if v is not None}
            if filtrados:
                url += "?" + urllib.parse.urlencode(filtrados)
        return url

    def chamar(
        self,
        titulo: str,
        metodo: str,
        caminho: str,
        *,
        token: str | None = None,
        corpo: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        esperado: int | tuple[int, ...] = 200,
    ) -> Any:
        self.acao += 1
        esperados = (esperado,) if isinstance(esperado, int) else tuple(esperado)
        url = self._montar_url(caminho, params)
        url_exibida = url.replace(self.base_url, "", 1)
        grupo, explicacao = GUIA_ACOES.get(
            titulo,
            ("Outras ações", "Etapa executada durante o caminho feliz."),
        )
        corpo_registrado = redigir_senhas(corpo) if corpo is not None else None

        print(f"\n{self.cores.cor(SEPARADOR, CINZA)}")
        print(self.cores.titulo(self.acao, titulo))
        print(self.cores.cor(SEPARADOR, CINZA))
        print(
            f"{self.cores.cor('→', NEGRITO, CIANO)} "
            f"{self.cores.cor('Requisição:', NEGRITO)} "
            f"{self.cores.metodo(metodo)} {self.cores.cor(url_exibida, NEGRITO)}"
        )
        if corpo is not None:
            corpo_texto = json.dumps(redigir_senhas(corpo), ensure_ascii=False)
            print(f"  {self.cores.cor('Corpo:', CINZA)} {self.cores.json(corpo_texto)}")

        headers = {"Accept": "application/json"}
        dados = None
        if corpo is not None:
            headers["Content-Type"] = "application/json"
            dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        if token:
            headers["Authorization"] = f"Bearer {token}"

        requisicao = urllib.request.Request(url, data=dados, headers=headers, method=metodo)

        try:
            with urllib.request.urlopen(requisicao, timeout=self.timeout) as resposta:
                status = resposta.status
                bruto = resposta.read().decode("utf-8")
        except urllib.error.HTTPError as erro:
            status = erro.code
            bruto = erro.read().decode("utf-8", errors="replace")
        except urllib.error.URLError as erro:
            raise ConnectionError(
                f"Não foi possível conectar à API em {self.base_url} ({erro.reason}).\n"
                "Verifique se o ambiente está no ar com: docker compose up --build -d"
            ) from erro

        if not bruto:
            resultado: Any = None
        else:
            try:
                resultado = json.loads(bruto)
            except json.JSONDecodeError:
                resultado = bruto

        try:
            frase = HTTPStatus(status).phrase
        except ValueError:
            frase = ""

        executor_papel, executor_detalhe = self._resolver_identidade(token, titulo)
        alteracoes = (
            self._registrar_alteracoes(metodo, url_exibida, resultado)
            if status in esperados
            else None
        )

        self.acoes.append(
            Acao(
                numero=self.acao,
                grupo=grupo,
                titulo=titulo,
                explicacao=explicacao,
                metodo=metodo,
                url=url_exibida,
                corpo=corpo_registrado,
                status=status,
                frase_status=frase,
                resposta=resultado,
                sucesso=status in esperados,
                regras=REGRAS_POR_ACAO.get(titulo, []),
                entidades=self._entidades_da_acao(grupo, titulo),
                executor_papel=executor_papel,
                executor_detalhe=executor_detalhe,
                alteracoes=alteracoes,
                timeline=TIMELINE_POR_ACAO.get(titulo),
            )
        )

        if status not in esperados:
            raise ApiError(metodo, url_exibida, status, resultado)

        linha_status = (
            f"{self.cores.cor('←', NEGRITO, CIANO)} "
            f"{self.cores.cor('Resultado:', NEGRITO)} "
            f"{self.cores.cor('HTTP', CINZA)} {self.cores.status(status)}"
        )
        if frase:
            linha_status += f" {self.cores.cor(frase, VERDE if 200 <= status < 300 else AMARELO)}"
        print(linha_status)
        if resultado is None:
            print(f"  {self.cores.cor('(sem corpo na resposta)', CINZA)}")
        else:
            saida_json = json.dumps(resultado, ensure_ascii=False, indent=2)
            print(self.cores.json(saida_json))

        return resultado


def exigir(condicao: bool, mensagem: str) -> None:
    if not condicao:
        raise RuntimeError(f"Verificação do caminho feliz falhou: {mensagem}")


CSS_RELATORIO = """
:root {
  --bg: #f3f6fb;
  --surface: #ffffff;
  --text: #172033;
  --muted: #5b677a;
  --border: #dfe6f0;
  --primary: #1d4ed8;
  --primary-soft: #e8efff;
  --green: #15803d;
  --green-soft: #dcfce7;
  --amber: #b45309;
  --amber-soft: #fef3c7;
  --red: #b91c1c;
  --red-soft: #fee2e2;
  --purple: #6d28d9;
  --purple-soft: #ede9fe;
  --cyan: #0e7490;
  --cyan-soft: #cffafe;
  --radius: 16px;
  --shadow: 0 10px 30px rgba(15, 23, 42, 0.07);
  --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
  --sans: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: var(--sans);
  line-height: 1.55;
}
code, pre { font-family: var(--mono); }
.container { width: min(1160px, calc(100% - 32px)); margin: 0 auto; }
.hero {
  background: linear-gradient(135deg, #0f172a 0%, #1e40af 58%, #0ea5e9 100%);
  color: #fff;
  padding: 42px 0 70px;
}
.hero-tag {
  display: inline-block;
  font-size: 0.78rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  background: rgba(255, 255, 255, 0.15);
  border: 1px solid rgba(255, 255, 255, 0.25);
  border-radius: 999px;
  padding: 5px 12px;
  margin-bottom: 14px;
}
.hero h1 { margin: 0 0 10px; font-size: clamp(1.7rem, 4vw, 2.6rem); line-height: 1.15; }
.hero-sub { margin: 0; max-width: 820px; font-size: 1.05rem; color: #dbeafe; }
.hero-meta { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 20px; }
.hero-meta span {
  background: rgba(15, 23, 42, 0.28);
  border: 1px solid rgba(255, 255, 255, 0.18);
  border-radius: 10px;
  padding: 6px 11px;
  font-size: 0.86rem;
}
.hero-meta code { color: #e0f2fe; }
.indice {
  position: sticky;
  top: 0;
  z-index: 20;
  background: rgba(255, 255, 255, 0.94);
  backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--border);
  box-shadow: 0 4px 16px rgba(15, 23, 42, 0.05);
}
.nav-inner { display: flex; gap: 6px; overflow-x: auto; padding: 10px 0; }
.nav-inner a {
  flex: 0 0 auto;
  color: var(--text);
  text-decoration: none;
  font-size: 0.88rem;
  font-weight: 600;
  padding: 7px 12px;
  border-radius: 999px;
}
.nav-inner a:hover { background: var(--primary-soft); color: var(--primary); }
main { padding: 26px 0 48px; }
.bloco { margin-bottom: 34px; scroll-margin-top: 70px; }
.stats-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
  gap: 14px;
  margin-top: -42px;
  margin-bottom: 18px;
}
.stat {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  padding: 18px 18px 16px;
}
.stat .valor { display: block; font-size: 1.9rem; font-weight: 800; line-height: 1.1; color: var(--primary); }
.stat .rotulo { display: block; font-size: 0.84rem; font-weight: 700; color: var(--text); margin-top: 4px; }
.stat .detalhe { display: block; font-size: 0.78rem; color: var(--muted); margin-top: 2px; }
.painel {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  padding: 22px 24px;
}
.painel h2 { margin: 0 0 8px; font-size: 1.2rem; }
.painel p { margin: 0 0 10px; color: var(--muted); }
.toolbar { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
.toolbar button {
  border: 1px solid #c7d4ea;
  background: #fff;
  color: var(--primary);
  font: inherit;
  font-size: 0.86rem;
  font-weight: 700;
  padding: 8px 12px;
  border-radius: 10px;
  cursor: pointer;
}
.toolbar button:hover { background: var(--primary-soft); }
.legenda { display: flex; flex-wrap: wrap; gap: 10px 18px; margin-top: 10px; align-items: center; color: var(--muted); font-size: 0.85rem; }
.ciclo-grade { display: grid; grid-template-columns: 1.25fr 1fr; gap: 16px; }
.fluxo { display: flex; flex-direction: column; gap: 14px; padding: 6px 0; }
.fluxo-linha { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.status-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-family: var(--mono);
  font-size: 0.82rem;
  font-weight: 800;
  border: 1px solid;
  border-radius: 999px;
  padding: 5px 11px;
}
.s-aberto { background: var(--amber-soft); color: var(--amber); border-color: #f59e0b; }
.s-atendimento { background: var(--primary-soft); color: var(--primary); border-color: #60a5fa; }
.s-resolvido { background: var(--green-soft); color: var(--green); border-color: #4ade80; }
.s-cancelado { background: var(--red-soft); color: var(--red); border-color: #f87171; }
.seta { color: var(--muted); font-size: 0.82rem; font-weight: 700; }
.regras { margin: 0; padding-left: 20px; color: var(--muted); font-size: 0.9rem; }
.regras li { margin-bottom: 6px; }
.grupo-cabecalho {
  background: var(--surface);
  border: 1px solid var(--border);
  border-left: 6px solid var(--primary);
  border-radius: var(--radius);
  padding: 18px 22px;
  box-shadow: var(--shadow);
  margin-bottom: 16px;
}
.grupo-indice {
  display: inline-block;
  font-size: 0.74rem;
  font-weight: 800;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: var(--primary);
  background: var(--primary-soft);
  border-radius: 999px;
  padding: 4px 9px;
  margin-bottom: 8px;
}
.grupo-cabecalho h2 { margin: 0 0 6px; font-size: 1.35rem; }
.grupo-cabecalho p { margin: 0; color: var(--muted); font-size: 0.94rem; }
.acoes { display: flex; flex-direction: column; gap: 14px; }
.acao {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: 0 4px 16px rgba(15, 23, 42, 0.04);
  padding: 18px 20px;
  scroll-margin-top: 64px;
}
.acao-topo { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 10px; }
.numero {
  width: 34px;
  height: 34px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: #0f172a;
  color: #fff;
  font-family: var(--mono);
  font-size: 0.82rem;
  font-weight: 800;
  flex: 0 0 auto;
}
.acao h3 { margin: 0; font-size: 1.02rem; flex: 1 1 300px; line-height: 1.35; }
.badge {
  display: inline-flex;
  align-items: center;
  font-family: var(--mono);
  font-size: 0.76rem;
  font-weight: 800;
  border-radius: 8px;
  padding: 4px 8px;
  white-space: nowrap;
}
.m-get { background: var(--cyan-soft); color: var(--cyan); }
.m-post { background: var(--green-soft); color: var(--green); }
.m-put { background: var(--amber-soft); color: var(--amber); }
.m-patch { background: var(--purple-soft); color: var(--purple); }
.m-delete { background: var(--red-soft); color: var(--red); }
.status-ok { background: var(--green-soft); color: var(--green); }
.status-erro { background: var(--red-soft); color: var(--red); }
.rota { margin: 10px 0 12px; }
.rota code {
  display: inline-block;
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  color: #334155;
  border-radius: 8px;
  padding: 4px 8px;
  font-size: 0.82rem;
  overflow-wrap: anywhere;
}
.explicacao {
  background: #f8fbff;
  border: 1px solid #dbe7fb;
  border-left: 4px solid var(--primary);
  border-radius: 10px;
  padding: 10px 13px;
  margin-bottom: 10px;
}
.explicacao-rotulo {
  display: block;
  font-size: 0.72rem;
  font-weight: 800;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--primary);
  margin-bottom: 3px;
}
.explicacao p { margin: 0; font-size: 0.92rem; color: #334155; }
details.json-box { border-top: 1px dashed var(--border); padding-top: 10px; }
details.json-box summary {
  cursor: pointer;
  color: var(--primary);
  font-size: 0.86rem;
  font-weight: 700;
  user-select: none;
}
details.json-box summary:hover { text-decoration: underline; }
.json-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 12px; margin-top: 10px; }
.json-painel { min-width: 0; }
.json-painel h4 { margin: 0 0 5px; font-size: 0.78rem; color: var(--muted); font-weight: 700; }
pre.json {
  margin: 0;
  background: #0f172a;
  color: #e2e8f0;
  border-radius: 10px;
  padding: 12px 14px;
  font-size: 0.78rem;
  line-height: 1.45;
  overflow: auto;
  max-height: 420px;
  white-space: pre;
  tab-size: 2;
}
pre.json.vazio { color: #94a3b8; font-style: italic; white-space: normal; }
.json-key { color: #93c5fd; font-weight: 600; }
.json-string { color: #86efac; }
.json-number { color: #fcd34d; }
.json-literal { color: #c4b5fd; font-weight: 600; }
.tabela-recursos { width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 0.9rem; }
.tabela-recursos th, .tabela-recursos td { text-align: left; border-bottom: 1px solid var(--border); padding: 9px 8px; vertical-align: top; }
.tabela-recursos th { color: var(--muted); font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.04em; }
.aviso {
  margin-top: 16px;
  background: var(--amber-soft);
  border: 1px solid #fcd34d;
  color: #78350f;
  border-radius: 12px;
  padding: 12px 14px;
  font-size: 0.88rem;
}
.aviso code { background: rgba(255, 255, 255, 0.65); padding: 1px 5px; border-radius: 5px; }
footer { color: var(--muted); font-size: 0.82rem; text-align: center; padding: 0 16px 30px; }

/* ---------- Layout com barra lateral fixa + scroll-spy ---------- */
.layout {
  display: grid;
  grid-template-columns: 300px minmax(0, 1fr);
  align-items: start;
  max-width: 1540px;
  margin: 0 auto;
}
.sidebar {
  position: sticky;
  top: 0;
  height: 100vh;
  overflow-y: auto;
  background: var(--surface);
  border-right: 1px solid var(--border);
  box-shadow: 4px 0 18px rgba(15, 23, 42, 0.04);
  padding: 18px 14px 24px;
}
.sidebar-topo { padding: 0 6px 8px; }
.sidebar-selo {
  display: inline-block;
  font-size: 0.68rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--primary);
  background: var(--primary-soft);
  border-radius: 999px;
  padding: 3px 8px;
  margin-bottom: 7px;
}
.sidebar-topo h2 { margin: 0; font-size: 1.05rem; line-height: 1.2; }
.sidebar-topo p { margin: 3px 0 0; font-size: 0.78rem; color: var(--muted); }
.acao-atual {
  background: var(--primary-soft);
  border: 1px solid #cadcff;
  border-radius: 12px;
  padding: 9px 11px;
  margin: 10px 0 12px;
}
.acao-atual-rotulo {
  display: block;
  font-size: 0.66rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.07em;
  color: var(--primary);
  margin-bottom: 2px;
}
.acao-atual strong { display: block; font-size: 0.78rem; line-height: 1.35; color: #1e3a8a; overflow-wrap: anywhere; }
.sidebar-nav { display: flex; flex-direction: column; gap: 2px; }
.sidebar-nav a { text-decoration: none; color: var(--text); border-radius: 8px; }
.sidebar-nav a.nav-secao,
.sidebar-nav a.nav-grupo {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 6px;
  padding: 7px 9px;
  font-size: 0.83rem;
  font-weight: 700;
}
.sidebar-nav a.nav-secao:hover,
.sidebar-nav a.nav-grupo:hover { background: var(--primary-soft); color: var(--primary); }
.sidebar-nav a.ativo { background: var(--primary-soft); color: var(--primary); font-weight: 800; }
.nav-count {
  font-family: var(--mono);
  font-size: 0.68rem;
  color: var(--muted);
  background: #f1f5f9;
  border-radius: 999px;
  padding: 1px 6px;
  flex: 0 0 auto;
}
.nav-grupo-bloco { margin: 3px 0 6px; }
.nav-acoes {
  display: flex;
  flex-direction: column;
  gap: 1px;
  margin: 2px 0 4px 10px;
  padding-left: 8px;
  border-left: 2px solid var(--border);
}
.nav-acao {
  display: flex;
  align-items: baseline;
  gap: 6px;
  padding: 4px 7px;
  font-size: 0.75rem;
  color: var(--muted) !important;
  min-width: 0;
}
.nav-acao .nav-num { font-family: var(--mono); font-size: 0.67rem; font-weight: 700; color: var(--muted); flex: 0 0 auto; }
.nav-acao .nav-acao-titulo { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.nav-acao:hover { background: #f1f5f9; color: var(--text) !important; }
.nav-acao.ativo { background: var(--primary-soft); color: var(--primary) !important; font-weight: 700; }
.nav-acao.ativo .nav-num { color: var(--primary); }
.conteudo { min-width: 0; max-width: 1160px; padding: 24px 28px 48px; }
.bloco { scroll-margin-top: 18px; }
.acao { scroll-margin-top: 18px; }
.stats-grid { margin-top: 0; }

/* ---------- Chips de identidade, regras e mini-mapa ---------- */
.acao-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 8px; }
.chip-identidade {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  border-radius: 999px;
  padding: 4px 9px;
  font-size: 0.75rem;
  font-weight: 600;
  border: 1px solid;
}
.chip-identidade .chip-papel { font-weight: 800; letter-spacing: 0.03em; }
.id-admin { background: #e0e7ff; color: #3730a3; border-color: #c7d2fe; }
.id-tecnico { background: var(--purple-soft); color: var(--purple); border-color: #ddd6fe; }
.id-solicitante { background: var(--green-soft); color: var(--green); border-color: #bbf7d0; }
.id-publico { background: #f1f5f9; color: #475569; border-color: #cbd5e1; }
.badge-regra {
  display: inline-flex;
  align-items: center;
  background: #fff1f2;
  color: #be123c;
  border: 1px solid #fecdd3;
  border-radius: 7px;
  padding: 3px 8px;
  font-family: var(--mono);
  font-size: 0.7rem;
  font-weight: 800;
}
.mini-mapa {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
  margin: 2px 0 10px;
  font-size: 0.72rem;
  color: var(--muted);
}
.mini-rotulo { font-weight: 700; margin-right: 2px; }
.mini-no {
  border: 1px solid var(--border);
  background: #f8fafc;
  border-radius: 7px;
  padding: 2px 7px;
  font-weight: 600;
  color: #64748b;
  transition: background 0.2s ease, color 0.2s ease, box-shadow 0.2s ease;
}
.mini-no.ativo { background: var(--primary); border-color: var(--primary); color: #fff; box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.15); }
.mini-no.mini-usuario.ativo { background: var(--purple); border-color: var(--purple); box-shadow: 0 0 0 3px rgba(109, 40, 217, 0.15); }
.mini-seta { color: #94a3b8; font-weight: 700; }
.mini-sep { color: #cbd5e1; }
.mini-sem-entidade { font-style: italic; color: var(--muted); }

/* ---------- Antes/depois ---------- */
.diff-box {
  background: #fcfcfd;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 10px 12px;
  margin: 10px 0;
}
.diff-rotulo {
  display: block;
  font-size: 0.7rem;
  font-weight: 800;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: #475569;
  margin-bottom: 6px;
}
.diff-tabela { width: 100%; border-collapse: collapse; font-size: 0.78rem; }
.diff-tabela th,
.diff-tabela td { text-align: left; border-bottom: 1px solid var(--border); padding: 5px 7px; vertical-align: top; }
.diff-tabela th { color: var(--muted); font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.03em; }
.diff-tabela tr:last-child td { border-bottom: none; }
.diff-tabela td.diff-antes { background: #fff7ed; color: #9a3412; }
.diff-tabela td.diff-depois { background: #f0fdf4; color: #166534; font-weight: 600; }
.diff-valor { font-family: var(--mono); font-size: 0.76rem; overflow-wrap: anywhere; white-space: pre-wrap; }
.valor-nulo { color: #94a3b8; font-style: italic; }

/* ---------- Por que isso importa? e resumo por seção ---------- */
.grupo-apoio {
  display: grid;
  grid-template-columns: 1fr 1.3fr;
  gap: 12px;
  margin-bottom: 16px;
}
.card-apoio {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 14px 16px;
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.04);
}
.card-apoio.por-que { border-left: 4px solid var(--purple); background: #faf8ff; }
.card-apoio.resumo { border-left: 4px solid var(--cyan); background: #f7fdff; }
.rotulo-apoio {
  display: block;
  font-size: 0.7rem;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  font-weight: 800;
  margin-bottom: 4px;
}
.por-que .rotulo-apoio { color: var(--purple); }
.resumo .rotulo-apoio { color: var(--cyan); }
.card-apoio p { margin: 0 0 6px; font-size: 0.86rem; color: #475569; }
.card-apoio p:last-child { margin-bottom: 0; }
.endpoints-lista { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 4px; }
.endpoint-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 7px;
  padding: 2px 6px;
  font-family: var(--mono);
  font-size: 0.7rem;
  color: #334155;
}
.endpoint-chip .badge { padding: 1px 4px; font-size: 0.63rem; border-radius: 4px; }

/* ---------- Mapa visual de entidades ---------- */
.mapa-entidades { margin: 16px 0 8px; }
.mapa-linha {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: center;
  gap: 10px;
}
.mapa-linha + .mapa-linha { margin-top: 12px; padding-top: 12px; border-top: 1px dashed var(--border); }
.mapa-no {
  min-width: 140px;
  max-width: 190px;
  background: #fff;
  border: 2px solid var(--border);
  border-radius: 14px;
  padding: 10px 12px;
  text-align: center;
  transition: transform 0.25s ease, border-color 0.25s ease, box-shadow 0.25s ease, opacity 0.25s ease, background 0.25s ease;
}
.mapa-no .no-sigla {
  display: inline-flex;
  width: 30px;
  height: 30px;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  background: var(--primary-soft);
  color: var(--primary);
  font-weight: 800;
  font-family: var(--mono);
  margin-bottom: 4px;
}
.mapa-no strong { display: block; font-size: 0.86rem; }
.mapa-no small { display: block; font-size: 0.69rem; color: var(--muted); line-height: 1.3; margin-top: 2px; }
.mapa-seta { color: var(--primary); font-size: 1.35rem; font-weight: 800; }
.mapa-linha-usuario { justify-content: center; }
.mapa-nota { font-size: 0.78rem; color: var(--muted); }
.mapa-entidades.tem-ativo .mapa-no:not(.ativo) { opacity: 0.35; }
.mapa-no.ativo {
  border-color: var(--primary);
  background: #eff6ff;
  box-shadow: 0 0 0 4px rgba(37, 99, 235, 0.15), 0 10px 24px rgba(37, 99, 235, 0.16);
  transform: translateY(-2px);
}
.mapa-no[data-entidade="Usuario"].ativo {
  border-color: var(--purple);
  background: #f5f3ff;
  box-shadow: 0 0 0 4px rgba(109, 40, 217, 0.14), 0 10px 24px rgba(109, 40, 217, 0.14);
}
.mapa-no[data-entidade="Interacao"].ativo {
  border-color: var(--green);
  background: #f0fdf4;
  box-shadow: 0 0 0 4px rgba(22, 163, 74, 0.14), 0 10px 24px rgba(22, 163, 74, 0.14);
}
.mapa-legenda { margin: 8px 0 0; font-size: 0.78rem; color: var(--muted); text-align: center; }

/* ---------- Linha do tempo animada do chamado ---------- */
.timeline { display: flex; flex-direction: column; gap: 14px; margin-top: 14px; }
.timeline-trilha {
  background: #f8fafc;
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 12px 14px;
}
.timeline-trilha[data-trilha="cancelado"] { background: #fffafa; }
.timeline-titulo {
  display: block;
  font-size: 0.74rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--muted);
  margin-bottom: 8px;
}
.timeline-passos { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.timeline-passo {
  appearance: none;
  background: #fff;
  border: 2px solid var(--border);
  border-radius: 12px;
  padding: 8px 11px;
  display: flex;
  align-items: center;
  gap: 8px;
  text-align: left;
  cursor: pointer;
  font: inherit;
  color: inherit;
  transition: transform 0.2s ease, border-color 0.2s ease, box-shadow 0.2s ease, background 0.2s ease, opacity 0.2s ease;
}
.timeline-passo:hover { border-color: #93c5fd; transform: translateY(-1px); }
.timeline-ponto {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: #cbd5e1;
  flex: 0 0 auto;
  transition: background 0.2s ease, box-shadow 0.2s ease;
}
.timeline-texto strong { display: block; font-family: var(--mono); font-size: 0.76rem; }
.timeline-texto small { display: block; font-size: 0.67rem; color: var(--muted); }
.timeline-seta { color: #94a3b8; font-size: 0.76rem; font-weight: 700; }
.timeline-passo.done { border-color: #86efac; background: #f0fdf4; }
.timeline-passo.done .timeline-ponto { background: #22c55e; }
.timeline-passo.current {
  border-color: var(--primary);
  background: #eff6ff;
  box-shadow: 0 0 0 4px rgba(37, 99, 235, 0.14);
}
.timeline-passo.current .timeline-ponto { background: var(--primary); animation: pulsar 1.4s ease-in-out infinite; }
.timeline-passo.current .timeline-texto strong { color: var(--primary); }
.timeline-passo.pending { opacity: 0.62; }
.timeline-trilha[data-trilha="cancelado"] .timeline-passo.done { border-color: #fca5a5; background: #fef2f2; }
.timeline-trilha[data-trilha="cancelado"] .timeline-passo.done .timeline-ponto { background: #ef4444; }
.timeline-trilha[data-trilha="cancelado"] .timeline-passo.current {
  border-color: var(--red);
  background: #fef2f2;
  box-shadow: 0 0 0 4px rgba(220, 38, 38, 0.14);
}
.timeline-trilha[data-trilha="cancelado"] .timeline-passo.current .timeline-ponto { background: var(--red); }
.timeline-trilha[data-trilha="cancelado"] .timeline-passo.current .timeline-texto strong { color: var(--red); }
@keyframes pulsar {
  0%, 100% { box-shadow: 0 0 0 0 rgba(37, 99, 235, 0.45); }
  50% { box-shadow: 0 0 0 7px rgba(37, 99, 235, 0); }
}
.timeline-descricao { margin: 12px 0 0; font-size: 0.86rem; color: #475569; min-height: 1.4em; }
.timeline-dica { margin: 4px 0 0; font-size: 0.78rem; color: var(--muted); }

@media (max-width: 1080px) {
  .layout { display: block; }
  .sidebar {
    position: static;
    height: auto;
    border-right: none;
    border-bottom: 1px solid var(--border);
    padding: 14px 16px;
  }
  .sidebar-nav { max-height: 260px; overflow-y: auto; }
  .conteudo { padding: 20px 16px 40px; }
  .grupo-apoio { grid-template-columns: 1fr; }
}
@media (max-width: 860px) {
  .ciclo-grade { grid-template-columns: 1fr; }
}
@media print {
  .indice, .sidebar, .toolbar { display: none !important; }
  .layout { display: block; }
  .conteudo { padding: 0; max-width: none; }
  body { background: #fff; }
  .hero { padding-bottom: 30px; }
  .stats-grid { margin-top: 0; }
  .acao, .painel, .grupo-cabecalho, .stat { box-shadow: none; break-inside: avoid; }
  pre.json { max-height: none; }
}
"""


def mascarar_tokens_relatorio(valor: Any) -> Any:
    """Abrevia tokens JWT no HTML para o relatório ficar legível e não expor credenciais longas."""
    if isinstance(valor, dict):
        saida: dict[str, Any] = {}
        for chave, item in valor.items():
            if chave.lower() == "token" and isinstance(item, str) and len(item) > 24:
                saida[chave] = f"{item[:18]}…{item[-8:]} (JWT abreviado)"
            else:
                saida[chave] = mascarar_tokens_relatorio(item)
        return saida
    if isinstance(valor, list):
        return [mascarar_tokens_relatorio(item) for item in valor]
    return valor


def json_para_html(valor: Any) -> str:
    """Converte um valor em JSON formatado com destaque de sintaxe em HTML seguro."""
    texto = json.dumps(mascarar_tokens_relatorio(valor), ensure_ascii=False, indent=2)
    partes: list[str] = []
    posicao = 0
    for match in PADRAO_JSON.finditer(texto):
        partes.append(html_lib.escape(texto[posicao:match.start()]))
        chave, dois_pontos, booleano_ou_null, numero = match.groups()
        if chave is not None:
            classe = "json-key" if dois_pontos is not None else "json-string"
            partes.append(f'<span class="{classe}">{html_lib.escape(chave)}</span>')
            if dois_pontos is not None:
                partes.append(html_lib.escape(dois_pontos))
        elif booleano_ou_null is not None:
            partes.append(f'<span class="json-literal">{html_lib.escape(booleano_ou_null)}</span>')
        else:
            partes.append(f'<span class="json-number">{html_lib.escape(numero)}</span>')
        posicao = match.end()
    partes.append(html_lib.escape(texto[posicao:]))
    return "".join(partes)


def normalizar_endpoint(metodo: str, url: str) -> str:
    """Normaliza a rota para agrupar endpoints (ex.: /setores/12 -> /setores/{id})."""
    caminho = url.split("?", 1)[0]
    caminho = re.sub(r"/\d+(?=/|$)", "/{id}", caminho)
    return f"{metodo} {caminho}"


def formatar_valor_diff(valor: Any) -> str:
    """Formata um valor da tabela antes/depois no HTML."""
    if valor is None:
        return '<span class="valor-nulo">null</span>'
    texto = json.dumps(valor, ensure_ascii=False)
    return f'<span class="diff-valor">{html_lib.escape(texto)}</span>'


def _mini_mapa_html(entidades: list[str]) -> str:
    ativos = set(entidades)
    rotulos = [("Setor", "Setor"), ("Categoria", "Categoria"), ("Chamado", "Chamado"), ("Interacao", "Interação")]
    partes: list[str] = []
    for indice, (chave, rotulo) in enumerate(rotulos):
        if indice:
            partes.append('<span class="mini-seta">→</span>')
        classe = "mini-no ativo" if chave in ativos else "mini-no"
        partes.append(f'<span class="{classe}">{rotulo}</span>')
    if "Usuario" in ativos:
        partes.append(
            '<span class="mini-sep">·</span>'
            '<span class="mini-no mini-usuario ativo">Usuário</span>'
        )
    elif not ativos:
        partes.append('<span class="mini-sem-entidade">nenhuma entidade alterada</span>')
    return (
        '<div class="mini-mapa">'
        '<span class="mini-rotulo">Recurso afetado:</span>'
        + "".join(partes)
        + "</div>"
    )


def _chip_identidade_html(acao: Acao) -> str:
    classes = {
        "ADMIN": "id-admin",
        "TECNICO": "id-tecnico",
        "SOLICITANTE": "id-solicitante",
        "PÚBLICO": "id-publico",
    }
    classe = classes.get(acao.executor_papel, "id-publico")
    return (
        f'<span class="chip-identidade {classe}" title="Quem executou esta ação">'
        f'<span class="chip-papel">{html_lib.escape(acao.executor_papel)}</span>'
        f' · {html_lib.escape(acao.executor_detalhe)}</span>'
    )


def _diff_html(acao: Acao) -> str:
    if not acao.alteracoes:
        return ""
    linhas: list[str] = []
    for campo, valores in acao.alteracoes.items():
        linhas.append(
            "<tr>"
            f"<td><code>{html_lib.escape(campo)}</code></td>"
            f'<td class="diff-antes">{formatar_valor_diff(valores["antes"])}</td>'
            f'<td class="diff-depois">{formatar_valor_diff(valores["depois"])}</td>'
            "</tr>"
        )
    return (
        '<div class="diff-box">'
        '<span class="diff-rotulo">Antes → Depois (somente campos alterados)</span>'
        '<table class="diff-tabela">'
        "<thead><tr><th>Campo</th><th>Antes</th><th>Depois</th></tr></thead>"
        f"<tbody>{''.join(linhas)}</tbody></table></div>"
    )


def _card_acao(acao: Acao) -> str:
    metodo_classe = f"m-{acao.metodo.lower()}"
    status_classe = "status-ok" if acao.sucesso else "status-erro"
    titulo = html_lib.escape(acao.titulo)
    explicacao = html_lib.escape(acao.explicacao)
    url = html_lib.escape(acao.url)
    metodo = html_lib.escape(acao.metodo)
    frase = html_lib.escape(acao.frase_status)
    identidade = _chip_identidade_html(acao)
    regras = "".join(
        f'<span class="badge-regra">{html_lib.escape(regra)}</span>'
        for regra in acao.regras
    )
    mini_mapa = _mini_mapa_html(acao.entidades)
    diff = _diff_html(acao)
    entidades_attr = html_lib.escape(",".join(acao.entidades), quote=True)
    timeline_attr = html_lib.escape(acao.timeline or "", quote=True)
    titulo_attr = html_lib.escape(acao.titulo, quote=True)

    paineis: list[str] = []
    if acao.corpo is not None:
        paineis.append(
            '<div class="json-painel">'
            "<h4>Corpo da requisição (senhas ocultadas)</h4>"
            f'<pre class="json">{json_para_html(acao.corpo)}</pre>'
            "</div>"
        )
    if acao.resposta is None:
        resposta_html = (
            f'<pre class="json vazio">Sem corpo na resposta — HTTP {acao.status} {frase}</pre>'
        )
    else:
        resposta_html = f'<pre class="json">{json_para_html(acao.resposta)}</pre>'
    paineis.append(
        '<div class="json-painel">'
        f"<h4>Resposta HTTP {acao.status} {frase} (token JWT abreviado, se houver)</h4>"
        f"{resposta_html}"
        "</div>"
    )

    return f"""
    <article class="acao" id="acao-{acao.numero:02d}"
             data-titulo="{titulo_attr}"
             data-entidades="{entidades_attr}"
             data-timeline="{timeline_attr}">
      <div class="acao-topo">
        <span class="numero">{acao.numero:02d}</span>
        <h3>{titulo}</h3>
        <span class="badge {metodo_classe}">{metodo}</span>
        <span class="badge {status_classe}">HTTP {acao.status}</span>
      </div>
      <div class="acao-meta">
        {identidade}
        {regras}
      </div>
      <div class="rota"><code>{metodo} {url}</code></div>
      {mini_mapa}
      <div class="explicacao">
        <span class="explicacao-rotulo">O que acontece nesta etapa</span>
        <p>{explicacao}</p>
      </div>
      {diff}
      <details class="json-box">
        <summary>Ver requisição e resposta JSON</summary>
        <div class="json-grid">
          {''.join(paineis)}
        </div>
      </details>
    </article>"""


JS_RELATORIO = """
    function definirTodos(abrir) {
      document.querySelectorAll('details.json-box').forEach(function (item) {
        item.open = abrir;
      });
    }
    window.addEventListener('beforeprint', function () { definirTodos(true); });

    (function () {
      const cards = Array.from(document.querySelectorAll('article.acao'));
      const secoes = Array.from(document.querySelectorAll('main section.bloco[id]'));
      const linksSecao = Array.from(document.querySelectorAll('.sidebar-nav a[data-secao]'));
      const linksAcao = Array.from(document.querySelectorAll('.sidebar-nav a[data-acao]'));
      const mapa = document.getElementById('mapa-principal');
      const mapaNos = mapa ? Array.from(mapa.querySelectorAll('.mapa-no')) : [];
      const passosTimeline = Array.from(document.querySelectorAll('.timeline-passo'));
      const descricaoTimeline = document.getElementById('timeline-descricao');
      const acaoAtualEl = document.getElementById('acao-atual');
      const descricoesTimeline = {
        'resolvido:0': 'Chamado #5 criado: status ABERTO, prioridade MEDIA e dataAbertura preenchida.',
        'resolvido:1': 'Chamado #5 assumido pelo técnico Carlos: status EM_ATENDIMENTO e interações registradas.',
        'resolvido:2': 'Chamado #5 resolvido: status RESOLVIDO com solução e dataFechamento.',
        'cancelado:0': 'Segundo chamado criado com prioridade ALTA: status ABERTO.',
        'cancelado:1': 'Segundo chamado cancelado pelo próprio solicitante: status CANCELADO.'
      };

      function atualizarMapa(entidades) {
        if (!mapa) return;
        const conjunto = new Set(entidades.filter(Boolean));
        mapa.classList.toggle('tem-ativo', conjunto.size > 0);
        mapaNos.forEach(function (no) {
          no.classList.toggle('ativo', conjunto.has(no.dataset.entidade));
        });
      }

      function atualizarTimeline(estado) {
        passosTimeline.forEach(function (passo) {
          passo.classList.remove('done', 'current', 'pending');
          const trilha = passo.dataset.trilha;
          const indice = parseInt(passo.dataset.passo, 10);
          if (!estado) {
            passo.classList.add('pending');
            return;
          }
          const partes = estado.split(':');
          const estadoTrilha = partes[0];
          const estadoPasso = parseInt(partes[1], 10);
          if (trilha === 'resolvido') {
            if (estadoTrilha === 'resolvido') {
              if (indice < estadoPasso) passo.classList.add('done');
              else if (indice === estadoPasso) passo.classList.add('current');
              else passo.classList.add('pending');
            } else if (estadoTrilha === 'cancelado') {
              passo.classList.add('done');
            } else {
              passo.classList.add('pending');
            }
          } else {
            if (estadoTrilha === 'cancelado') {
              if (indice < estadoPasso) passo.classList.add('done');
              else if (indice === estadoPasso) passo.classList.add('current');
              else passo.classList.add('pending');
            } else {
              passo.classList.add('pending');
            }
          }
        });
        if (descricaoTimeline) {
          descricaoTimeline.textContent = estado && descricoesTimeline[estado]
            ? descricoesTimeline[estado]
            : 'A linha do tempo acompanha a ação em foco conforme você rola pelas ações de chamados.';
        }
      }

      function atualizar() {
        const limite = 180;
        let secaoAtual = secoes[0] || null;
        secoes.forEach(function (secao) {
          if (secao.getBoundingClientRect().top <= limite) secaoAtual = secao;
        });
        let acaoAtual = null;
        if (secaoAtual && secaoAtual.id.indexOf('grupo-') === 0) {
          Array.from(secaoAtual.querySelectorAll('article.acao')).forEach(function (card) {
            if (card.getBoundingClientRect().top <= limite + 30) acaoAtual = card;
          });
        }
        linksSecao.forEach(function (link) {
          link.classList.toggle('ativo', !!secaoAtual && link.dataset.secao === secaoAtual.id);
        });
        linksAcao.forEach(function (link) {
          link.classList.toggle('ativo', !!acaoAtual && link.dataset.acao === acaoAtual.id);
        });
        if (acaoAtual) {
          if (acaoAtualEl) {
            acaoAtualEl.textContent = '#' + acaoAtual.id.replace('acao-', '') + ' · ' + (acaoAtual.dataset.titulo || '');
          }
          atualizarMapa((acaoAtual.dataset.entidades || '').split(',').filter(Boolean));
          atualizarTimeline(acaoAtual.dataset.timeline || '');
        } else {
          if (acaoAtualEl) {
            const tituloSecao = secaoAtual ? (secaoAtual.dataset.titulo || 'Visão geral') : 'Visão geral';
            acaoAtualEl.textContent = tituloSecao;
          }
          atualizarMapa([]);
          atualizarTimeline('');
        }
      }

      passosTimeline.forEach(function (passo) {
        passo.addEventListener('click', function () {
          const alvo = document.getElementById(passo.dataset.alvo || '');
          if (alvo) alvo.scrollIntoView({ behavior: 'smooth', block: 'start' });
        });
      });

      let rafPendente = false;
      function agendarAtualizacao() {
        if (rafPendente) return;
        rafPendente = true;
        window.requestAnimationFrame(function () {
          rafPendente = false;
          atualizar();
        });
      }
      window.addEventListener('scroll', agendarAtualizacao, { passive: true });
      window.addEventListener('resize', agendarAtualizacao);
      atualizar();
    })();
"""


def gerar_relatorio_html(
    acoes: list[Acao],
    caminho: Path,
    base_url: str,
    resumo: dict[str, Any],
) -> Path:
    """Gera um relatório HTML autocontido (sem rede) com todas as ações do caminho feliz."""
    total = len(acoes)
    sucessos = sum(1 for acao in acoes if acao.sucesso)

    def total_de(titulo: str) -> Any:
        for acao in acoes:
            if acao.titulo == titulo and isinstance(acao.resposta, dict):
                return acao.resposta.get("totalElements", "—")
        return "—"

    total_usuarios = total_de("Listar todos os usuários (paginado, ADMIN)")
    total_chamados = total_de(
        "Listar chamados (ADMIN): visão geral paginada de todos os chamados"
    )
    total_interacoes = sum(
        1
        for acao in acoes
        if acao.metodo == "POST" and "/interacoes" in acao.url and acao.sucesso
    )
    gerado_em = datetime.now().strftime("%d/%m/%Y %H:%M:%S")

    grupos_acoes: dict[str, list[Acao]] = {}
    for acao in acoes:
        grupos_acoes.setdefault(acao.grupo, []).append(acao)

    indice_por_titulo = {acao.titulo: acao.numero for acao in acoes}

    def alvo(titulo: str) -> str:
        numero = indice_por_titulo.get(titulo)
        return f"acao-{numero:02d}" if numero is not None else ""

    # ---------------------------------------------------------------- grupos/seções
    grupos_por_nome = {grupo.nome: grupo for grupo in GRUPOS_INFO}
    grupos_ordenados: list[GrupoInfo] = [g for g in GRUPOS_INFO if g.nome in grupos_acoes]
    for nome_grupo in grupos_acoes:
        if nome_grupo not in grupos_por_nome:
            indice_extra = len(grupos_ordenados) + 1
            grupos_ordenados.append(
                GrupoInfo(
                    nome=nome_grupo,
                    slug=f"extra-{indice_extra}",
                    intro="Ações complementares executadas no caminho feliz.",
                    por_que="Esta seção reúne ações complementares do fluxo.",
                    resumo_feito="executou ações complementares.",
                    resumo_aprendido="os conceitos aplicados nas ações desta seção.",
                )
            )

    sidebar_partes: list[str] = [
        '<a class="nav-secao" href="#visao-geral" data-secao="visao-geral">Visão geral</a>',
        '<a class="nav-secao" href="#mapa-entidades" data-secao="mapa-entidades">Mapa de entidades</a>',
        '<a class="nav-secao" href="#linha-do-tempo" data-secao="linha-do-tempo">Linha do tempo</a>',
    ]
    secoes_grupos: list[str] = []

    for indice_grupo, grupo in enumerate(grupos_ordenados, start=1):
        anchor = f"grupo-{grupo.slug}"
        acoes_grupo = grupos_acoes[grupo.nome]

        sidebar_partes.append(
            '<div class="nav-grupo-bloco">'
            f'<a class="nav-grupo" href="#{anchor}" data-secao="{anchor}">'
            f'{html_lib.escape(grupo.nome)}<span class="nav-count">{len(acoes_grupo)}</span></a>'
            '<div class="nav-acoes">'
        )
        for acao in acoes_grupo:
            sidebar_partes.append(
                f'<a class="nav-acao" href="#acao-{acao.numero:02d}" data-acao="acao-{acao.numero:02d}" '
                f'title="{html_lib.escape(acao.titulo, quote=True)}">'
                f'<span class="nav-num">{acao.numero:02d}</span>'
                f'<span class="nav-acao-titulo">{html_lib.escape(acao.titulo)}</span></a>'
            )
        sidebar_partes.append("</div></div>")

        endpoints: list[str] = []
        for acao in acoes_grupo:
            endpoint = normalizar_endpoint(acao.metodo, acao.url)
            if endpoint not in endpoints:
                endpoints.append(endpoint)
        endpoints_html = "".join(
            f'<span class="endpoint-chip"><span class="badge m-{endpoint.split(" ", 1)[0].lower()}">'
            f'{endpoint.split(" ", 1)[0]}</span> {html_lib.escape(endpoint.split(" ", 1)[1])}</span>'
            for endpoint in endpoints
        )
        cards = "\n".join(_card_acao(acao) for acao in acoes_grupo)
        secoes_grupos.append(
            f"""
    <section class="bloco" id="{anchor}" data-titulo="{html_lib.escape(grupo.nome, quote=True)}">
      <div class="grupo-cabecalho">
        <span class="grupo-indice">Etapa {indice_grupo} de {len(grupos_ordenados)} · {len(acoes_grupo)} ações</span>
        <h2>{html_lib.escape(grupo.nome)}</h2>
        <p>{html_lib.escape(grupo.intro)}</p>
      </div>
      <div class="grupo-apoio">
        <div class="card-apoio por-que">
          <span class="rotulo-apoio">Por que isso importa?</span>
          <p>{html_lib.escape(grupo.por_que)}</p>
        </div>
        <div class="card-apoio resumo">
          <span class="rotulo-apoio">Resumo da seção</span>
          <p><strong>Nesta etapa, o sistema fez:</strong> {html_lib.escape(grupo.resumo_feito)}</p>
          <p><strong>O que se aprendeu:</strong> {html_lib.escape(grupo.resumo_aprendido)}</p>
          <p><strong>Endpoints usados:</strong></p>
          <div class="endpoints-lista">{endpoints_html}</div>
        </div>
      </div>
      <div class="acoes">
        {cards}
      </div>
    </section>"""
        )

    sidebar_partes.append(
        '<a class="nav-secao" href="#resumo-final" data-secao="resumo-final">Resumo final</a>'
    )

    # ---------------------------------------------------------------- mapa de entidades
    mapa_html = """
      <div class="mapa-entidades" id="mapa-principal">
        <div class="mapa-linha">
          <div class="mapa-no" data-entidade="Setor">
            <span class="no-sigla">S</span>
            <strong>Setor</strong>
            <small>responsável pelo atendimento</small>
          </div>
          <span class="mapa-seta">→</span>
          <div class="mapa-no" data-entidade="Categoria">
            <span class="no-sigla">C</span>
            <strong>Categoria</strong>
            <small>define o setor do chamado</small>
          </div>
          <span class="mapa-seta">→</span>
          <div class="mapa-no" data-entidade="Chamado">
            <span class="no-sigla">Ch</span>
            <strong>Chamado</strong>
            <small>ciclo de vida e atendimento</small>
          </div>
          <span class="mapa-seta">→</span>
          <div class="mapa-no" data-entidade="Interacao">
            <span class="no-sigla">I</span>
            <strong>Interação</strong>
            <small>histórico do chamado</small>
          </div>
        </div>
        <div class="mapa-linha mapa-linha-usuario">
          <div class="mapa-no" data-entidade="Usuario">
            <span class="no-sigla">U</span>
            <strong>Usuário</strong>
            <small>ADMIN · SOLICITANTE · TECNICO</small>
          </div>
          <span class="mapa-nota">solicita o chamado, assume/resolve como técnico ou assina a interação</span>
        </div>
      </div>
      <p class="mapa-legenda">O nó destacado acompanha a ação em foco conforme você rola pela página.</p>"""

    # ---------------------------------------------------------------- linha do tempo
    def passo_timeline(trilha: str, passo: int, rotulo: str, detalhe: str, titulo_acao: str) -> str:
        return (
            f'<button type="button" class="timeline-passo pending" data-trilha="{trilha}" '
            f'data-passo="{passo}" data-alvo="{alvo(titulo_acao)}" '
            f'title="Ir para a ação correspondente">'
            f'<span class="timeline-ponto"></span>'
            f'<span class="timeline-texto"><strong>{rotulo}</strong><small>{detalhe}</small></span>'
            f"</button>"
        )

    timeline_html = f"""
      <div class="timeline" id="timeline-chamado">
        <div class="timeline-trilha" data-trilha="resolvido">
          <span class="timeline-titulo">Trilha 1 · Chamado resolvido (id={resumo['chamado_resolvido_id']})</span>
          <div class="timeline-passos">
            {passo_timeline("resolvido", 0, "ABERTO", "aberto pelo solicitante", "Abrir chamado como SOLICITANTE (sem informar prioridade -> padrão MEDIA)")}
            <span class="timeline-seta">→ assumir →</span>
            {passo_timeline("resolvido", 1, "EM_ATENDIMENTO", "técnico da COTIC assume", "Técnico da COTIC assume o chamado")}
            <span class="timeline-seta">→ resolver →</span>
            {passo_timeline("resolvido", 2, "RESOLVIDO", "solução + dataFechamento", "Técnico atribuído resolve o chamado informando a solução")}
          </div>
        </div>
        <div class="timeline-trilha" data-trilha="cancelado">
          <span class="timeline-titulo">Trilha 2 · Chamado cancelado (id={resumo['chamado_cancelado_id']})</span>
          <div class="timeline-passos">
            {passo_timeline("cancelado", 0, "ABERTO", "segundo chamado criado", "Abrir segundo chamado com prioridade ALTA (para demonstrar cancelamento)")}
            <span class="timeline-seta">→ cancelar →</span>
            {passo_timeline("cancelado", 1, "CANCELADO", "pelo próprio solicitante", "Próprio solicitante cancela o chamado enquanto está ABERTO")}
          </div>
        </div>
      </div>
      <p class="timeline-descricao" id="timeline-descricao">A linha do tempo acompanha a ação em foco conforme você rola pelas ações de chamados.</p>
      <p class="timeline-dica">Clique em uma etapa da linha do tempo para ir até a ação correspondente.</p>"""

    sidebar_html = (
        '<aside class="sidebar" id="sidebar">'
        '<div class="sidebar-topo">'
        '<span class="sidebar-selo">Caminho Feliz</span>'
        "<h2>Sistema de Chamados</h2>"
        "<p>Relatório didático da API</p>"
        "</div>"
        '<div class="acao-atual">'
        '<span class="acao-atual-rotulo">Ação em foco</span>'
        '<strong id="acao-atual">Visão geral</strong>'
        "</div>"
        '<nav class="sidebar-nav" aria-label="Índice do relatório">'
        + "".join(sidebar_partes)
        + "</nav></aside>"
    )

    resumo_tabela = f"""
        <table class="tabela-recursos">
          <thead>
            <tr><th>Recurso</th><th>Identificação</th><th>Detalhe</th></tr>
          </thead>
          <tbody>
            <tr>
              <td>Novo SOLICITANTE</td>
              <td><code>id={resumo['solicitante_id']}</code></td>
              <td><code>{html_lib.escape(resumo['solicitante_email'])}</code> — criado em <code>POST /auth/registrar</code></td>
            </tr>
            <tr>
              <td>TÉCNICO temporário</td>
              <td><code>id={resumo['tecnico_demo_id']}</code></td>
              <td>Criado na COTIC, editado e desativado ao final</td>
            </tr>
            <tr>
              <td>Chamado resolvido</td>
              <td><code>id={resumo['chamado_resolvido_id']}</code></td>
              <td>Aberto pelo novo solicitante, assumido e resolvido pelo técnico Carlos (COTIC)</td>
            </tr>
            <tr>
              <td>Chamado cancelado</td>
              <td><code>id={resumo['chamado_cancelado_id']}</code></td>
              <td>Aberto com prioridade ALTA e cancelado pelo próprio solicitante</td>
            </tr>
            <tr>
              <td>Setor e categoria do seed</td>
              <td><code>setor id={resumo['setor_cotic_id']}</code></td>
              <td>COTIC · categoria usada no chamado: <code>id={resumo['categoria_id']}</code></td>
            </tr>
          </tbody>
        </table>"""

    html_final = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Caminho Feliz — Sistema de Chamados do IFRN</title>
  <style>{CSS_RELATORIO}</style>
</head>
<body>
  <header class="hero">
    <div class="container">
      <span class="hero-tag">Relatório didático gerado automaticamente</span>
      <h1>Caminho Feliz — Sistema de Chamados do IFRN</h1>
      <p class="hero-sub">
        Este relatório mostra, passo a passo, o que aconteceu quando o script
        <code>scripts/demo_caminho_feliz.py</code> executou o fluxo completo de sucesso da API:
        cadastro e login, CRUD de setores/categorias/usuários, abertura de chamados, atendimento,
        interações, resolução, cancelamento e consultas com filtros e paginação.
      </p>
      <div class="hero-meta">
        <span>API: <code>{html_lib.escape(base_url)}</code></span>
        <span>Gerado em: {gerado_em}</span>
        <span>{total} ações em sequência</span>
      </div>
    </div>
  </header>

  <div class="layout">
    {sidebar_html}

    <main class="conteudo">
      <section class="bloco" id="visao-geral" data-titulo="Visão geral">
        <div class="stats-grid">
          <div class="stat">
            <span class="valor">{total}</span>
            <span class="rotulo">Ações executadas</span>
            <span class="detalhe">Requisições HTTP do caminho feliz</span>
          </div>
          <div class="stat">
            <span class="valor">{sucessos}</span>
            <span class="rotulo">Respostas de sucesso</span>
            <span class="detalhe">Todas com status 2xx (200/201/204)</span>
          </div>
          <div class="stat">
            <span class="valor">{total_usuarios}</span>
            <span class="rotulo">Usuários no banco</span>
            <span class="detalhe">Inclui os 8 do seed + os criados pelo script (2 por execução)</span>
          </div>
          <div class="stat">
            <span class="valor">{total_chamados}</span>
            <span class="rotulo">Chamados no banco</span>
            <span class="detalhe">Inclui os 4 do seed + os criados pelo script (2 por execução)</span>
          </div>
          <div class="stat">
            <span class="valor">{total_interacoes}</span>
            <span class="rotulo">Interações registradas</span>
            <span class="detalhe">Uma do solicitante e uma do técnico</span>
          </div>
        </div>

        <div class="painel">
          <h2>Como ler este relatório</h2>
          <p>
            As ações aparecem na mesma ordem em que foram executadas e agrupadas por assunto.
            A barra lateral acompanha a rolagem e destaca a ação em foco; o mapa de entidades e
            a linha do tempo do chamado evoluem junto com você. Cada card tem uma explicação
            didática, o recurso afetado, as regras de negócio envolvidas, a identidade de quem
            executou, comparação antes/depois quando há alteração e um bloco expansível com o
            JSON enviado na requisição e devolvido pela API. Senhas são ocultadas no relatório e
            tokens JWT são abreviados.
          </p>
          <div class="legenda">
            <span><span class="badge m-get">GET</span> consulta</span>
            <span><span class="badge m-post">POST</span> criação</span>
            <span><span class="badge m-put">PUT</span> atualização</span>
            <span><span class="badge m-patch">PATCH</span> transição de estado</span>
            <span><span class="badge m-delete">DELETE</span> exclusão</span>
            <span><span class="badge status-ok">HTTP 2xx</span> sucesso</span>
            <span><span class="badge-regra">Regra N</span> regra de negócio</span>
          </div>
          <div class="toolbar">
            <button type="button" onclick="definirTodos(true)">Expandir todos os JSONs</button>
            <button type="button" onclick="definirTodos(false)">Recolher todos os JSONs</button>
            <button type="button" onclick="window.print()">Imprimir / salvar PDF</button>
          </div>
        </div>
      </section>

      <section class="bloco" id="mapa-entidades" data-titulo="Mapa de entidades">
        <div class="painel">
          <h2>Mapa visual das entidades</h2>
          <p>
            O domínio segue a cadeia <strong>Setor → Categoria → Chamado → Interação</strong>:
            o chamado pertence a uma categoria, a categoria pertence a um setor e as interações
            pertencem ao chamado. O usuário participa como solicitante, técnico ou autor da interação.
          </p>
          {mapa_html}
        </div>
      </section>

      <section class="bloco" id="linha-do-tempo" data-titulo="Linha do tempo do chamado">
        <div class="painel">
          <h2>Linha do tempo animada do chamado</h2>
          <p>
            Role a página pelas ações de chamados: os estados <strong>ABERTO → EM_ATENDIMENTO →
            RESOLVIDO</strong> e <strong>ABERTO → CANCELADO</strong> são destacados conforme o
            passo em foco. As etapas concluídas ficam verdes (ou vermelhas no cancelamento) e a
            etapa atual pulsa.
          </p>
          {timeline_html}
          <ul class="regras" style="margin-top:14px">
            <li>Todo chamado nasce <strong>ABERTO</strong>, com <code>dataAbertura</code> do sistema e prioridade <code>MEDIA</code> se não informada.</li>
            <li>Só <strong>SOLICITANTE</strong> abre chamado; só <strong>TÉCNICO</strong> do setor da categoria assume; só o técnico atribuído resolve, com solução obrigatória.</li>
            <li>Só o próprio solicitante cancela enquanto <code>ABERTO</code>; chamados encerrados não aceitam novas interações.</li>
            <li>Apenas o solicitante e o técnico atribuído registram interações; a identidade vem do JWT, nunca do corpo.</li>
          </ul>
        </div>
      </section>

      {''.join(secoes_grupos)}

      <section class="bloco" id="resumo-final" data-titulo="Resumo final">
        <div class="painel">
          <h2>Resumo final do que foi criado</h2>
          <p>Estes são os recursos usados ou criados durante a execução:</p>
          {resumo_tabela}
          <div class="aviso">
            <strong>Importante:</strong> os dados criados permanecem no banco após a execução.
            Para voltar ao estado inicial do seed, execute
            <code>docker compose down -v</code> e suba a API novamente com
            <code>docker compose up -d</code>.
          </div>
        </div>
      </section>
    </main>
  </div>

  <footer>
    Gerado por <code>scripts/demo_caminho_feliz.py</code> · Sistema de Chamados do IFRN · Spring Boot 4 + JWT + PostgreSQL + Flyway
  </footer>

  <script>{JS_RELATORIO}</script>
</body>
</html>
"""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(html_final, encoding="utf-8")
    return caminho


def aguardar_api(base_url: str, espera: float, cores: Cores) -> None:
    """Espera a API responder antes de começar (o container leva alguns segundos para subir)."""
    url = base_url.rstrip("/") + "/"
    limite = time.monotonic() + espera
    print(
        cores.cor(f"Aguardando a API responder em {base_url} ", NEGRITO, CIANO),
        end="",
        flush=True,
    )
    ultimo_erro: Exception | None = None

    while time.monotonic() < limite:
        try:
            with urllib.request.urlopen(url, timeout=3) as resposta:
                resposta.read()
            print(cores.cor("pronta!", NEGRITO, VERDE))
            return
        except urllib.error.HTTPError as erro:
            # Qualquer resposta HTTP (ex.: 401 na rota protegida) indica que a API já está no ar.
            try:
                erro.read()
            except Exception:
                pass
            print(cores.cor("pronta!", NEGRITO, VERDE))
            return
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as erro:
            ultimo_erro = erro
            print(cores.cor(".", AMARELO), end="", flush=True)
            time.sleep(1)

    print()
    raise ConnectionError(
        f"A API em {base_url} não respondeu em {espera:.0f}s (último erro: {ultimo_erro}).\n"
        "Verifique os logs com: docker compose logs api"
    )


def executar(base_url: str, espera: float, cores: Cores, caminho_html: Path) -> int:
    aguardar_api(base_url, espera, cores)
    api = Api(base_url, cores)

    admin_email = os.getenv("DEMO_ADMIN_EMAIL", ADMIN_EMAIL_PADRAO)
    admin_senha = os.getenv("DEMO_ADMIN_SENHA", ADMIN_SENHA_PADRAO)
    tecnico_email = os.getenv("DEMO_TECNICO_EMAIL", TECNICO_EMAIL_PADRAO)
    tecnico_senha = os.getenv("DEMO_TECNICO_SENHA", TECNICO_SENHA_PADRAO)

    sufixo = f"{datetime.now().strftime('%H%M%S')}{secrets.token_hex(2).upper()}"

    # ------------------------------------------------------------------ AUTENTICAÇÃO
    login_admin = api.chamar(
        "Login do ADMIN (usuário do seed)",
        "POST",
        "/auth/login",
        corpo={"email": admin_email, "senha": admin_senha},
    )
    exigir(login_admin["perfil"] == "ADMIN", "login do seed deveria ter perfil ADMIN")
    token_admin = login_admin["token"]
    api.definir_identidade(token_admin, "ADMIN", "Administrador · seed")

    login_tecnico = api.chamar(
        "Login do TÉCNICO do seed (Carlos, setor COTIC)",
        "POST",
        "/auth/login",
        corpo={"email": tecnico_email, "senha": tecnico_senha},
    )
    exigir(login_tecnico["perfil"] == "TECNICO", "login do técnico deveria ter perfil TECNICO")
    token_tecnico = login_tecnico["token"]
    tecnico_id = login_tecnico["usuarioId"]
    api.definir_identidade(token_tecnico, "TECNICO", "Carlos · COTIC")

    api.chamar(
        "Índice da API: visão geral dos recursos disponíveis",
        "GET",
        "/",
        token=token_admin,
    )

    email_solicitante = f"demo.{sufixo.lower()}@ifrn.edu.br"
    senha_demo = "Demo@1234"

    solicitante = api.chamar(
        "Cadastro público de um novo SOLICITANTE",
        "POST",
        "/auth/registrar",
        corpo={
            "nome": f"Solicitante Demo {sufixo}",
            "email": email_solicitante,
            "senha": senha_demo,
            "matricula": f"DEMO{sufixo}",
        },
        esperado=201,
    )
    exigir(solicitante["tipo"] == "SOLICITANTE", "cadastro público deve criar SOLICITANTE")
    solicitante_id = solicitante["id"]

    login_solicitante = api.chamar(
        "Login do novo SOLICITANTE",
        "POST",
        "/auth/login",
        corpo={"email": email_solicitante, "senha": senha_demo},
    )
    exigir(
        login_solicitante["perfil"] == "SOLICITANTE",
        "novo usuário deveria autenticar como SOLICITANTE",
    )
    token_solicitante = login_solicitante["token"]
    api.definir_identidade(token_solicitante, "SOLICITANTE", "novo")

    # ---------------------------------------------------------- SETORES E CATEGORIAS
    setores = api.chamar(
        "Listar setores (paginado e ordenado por nome)",
        "GET",
        "/setores",
        token=token_admin,
        params={"page": 0, "size": 50, "sort": "nome,asc"},
    )
    setor_cotic = next((s for s in setores["content"] if s["sigla"] == "COTIC"), None)
    exigir(setor_cotic is not None, "setor COTIC do seed não encontrado")
    setor_cotic_id = setor_cotic["id"]

    api.chamar(
        "Filtrar setores por nome (contém, sem diferenciar maiúsculas)",
        "GET",
        "/setores",
        token=token_solicitante,
        params={"nome": "manuten", "page": 0, "size": 10, "sort": "nome,asc"},
    )

    api.chamar(
        "Detalhar o setor COTIC",
        "GET",
        f"/setores/{setor_cotic_id}",
        token=token_solicitante,
    )

    categorias_cotic = api.chamar(
        "Listar as categorias do setor COTIC",
        "GET",
        f"/setores/{setor_cotic_id}/categorias",
        token=token_solicitante,
        params={"page": 0, "size": 50, "sort": "nome,asc"},
    )
    categoria_chamado = next(
        (c for c in categorias_cotic["content"] if c["nome"] == "Equipamentos de Informática"),
        None,
    )
    if categoria_chamado is None and categorias_cotic["content"]:
        categoria_chamado = categorias_cotic["content"][0]
    exigir(categoria_chamado is not None, "nenhuma categoria encontrada no setor COTIC")
    categoria_chamado_id = categoria_chamado["id"]

    # CRUD completo com um setor e uma categoria temporários (sem chamados vinculados)
    sigla_demo = f"DEMO{sufixo[-10:]}"
    setor_temp = api.chamar(
        "Criar setor temporário (ADMIN)",
        "POST",
        "/setores",
        token=token_admin,
        corpo={"nome": f"Setor de Demonstração {sufixo}", "sigla": sigla_demo},
        esperado=201,
    )
    setor_temp_id = setor_temp["id"]

    api.chamar(
        "Atualizar o setor temporário (ADMIN)",
        "PUT",
        f"/setores/{setor_temp_id}",
        token=token_admin,
        corpo={"nome": f"Setor de Demonstração Atualizado {sufixo}", "sigla": sigla_demo},
    )

    categoria_temp = api.chamar(
        "Criar categoria temporária vinculada ao setor temporário (ADMIN)",
        "POST",
        "/categorias",
        token=token_admin,
        corpo={
            "nome": f"Categoria Demo {sufixo}",
            "descricao": "Categoria criada pelo script de demonstração do caminho feliz.",
            "setorId": setor_temp_id,
        },
        esperado=201,
    )
    categoria_temp_id = categoria_temp["id"]
    exigir(
        categoria_temp["setorId"] == setor_temp_id,
        "categoria deveria estar vinculada ao setor temporário",
    )

    api.chamar(
        "Atualizar a categoria temporária (ADMIN)",
        "PUT",
        f"/categorias/{categoria_temp_id}",
        token=token_admin,
        corpo={
            "nome": f"Categoria Demo Atualizada {sufixo}",
            "descricao": "Categoria atualizada pelo script de demonstração.",
            "setorId": setor_temp_id,
        },
    )

    api.chamar(
        "Detalhar a categoria temporária (relacionamento com setor achatado no DTO)",
        "GET",
        f"/categorias/{categoria_temp_id}",
        token=token_solicitante,
    )

    api.chamar(
        "Listar categorias filtrando por nome e setor",
        "GET",
        "/categorias",
        token=token_solicitante,
        params={
            "nome": "Categoria Demo",
            "setorId": setor_temp_id,
            "page": 0,
            "size": 10,
            "sort": "nome,asc",
        },
    )

    api.chamar(
        "Listar as categorias do setor temporário",
        "GET",
        f"/setores/{setor_temp_id}/categorias",
        token=token_solicitante,
        params={"page": 0, "size": 10, "sort": "nome,asc"},
    )

    api.chamar(
        "Excluir a categoria temporária (ADMIN)",
        "DELETE",
        f"/categorias/{categoria_temp_id}",
        token=token_admin,
        esperado=204,
    )

    api.chamar(
        "Excluir o setor temporário, já sem vínculos (ADMIN)",
        "DELETE",
        f"/setores/{setor_temp_id}",
        token=token_admin,
        esperado=204,
    )

    api.chamar(
        "Listar categorias com filtros de nome e setor (COTIC)",
        "GET",
        "/categorias",
        token=token_solicitante,
        params={
            "nome": "Equipamentos",
            "setorId": setor_cotic_id,
            "page": 0,
            "size": 10,
            "sort": "nome,asc",
        },
    )

    api.chamar(
        "Detalhar a categoria que será usada no chamado",
        "GET",
        f"/categorias/{categoria_chamado_id}",
        token=token_solicitante,
    )

    # --------------------------------------------------------------------- USUÁRIOS
    email_tecnico_demo = f"tecnico.demo.{sufixo.lower()}@ifrn.edu.br"
    nome_tecnico_demo = f"Técnico Demo {sufixo}"

    tecnico_demo = api.chamar(
        "Cadastrar um TÉCNICO temporário vinculado à COTIC (ADMIN)",
        "POST",
        "/usuarios",
        token=token_admin,
        corpo={
            "nome": nome_tecnico_demo,
            "email": email_tecnico_demo,
            "matricula": f"TEC{sufixo}",
            "senha": senha_demo,
            "tipo": "TECNICO",
            "setorId": setor_cotic_id,
        },
        esperado=201,
    )
    tecnico_demo_id = tecnico_demo["id"]
    exigir("senha" not in tecnico_demo, "a resposta de usuário não deve conter senha")

    api.chamar(
        "Atualizar o técnico temporário (ADMIN)",
        "PUT",
        f"/usuarios/{tecnico_demo_id}",
        token=token_admin,
        corpo={
            "nome": f"{nome_tecnico_demo} Atualizado",
            "email": email_tecnico_demo,
            "matricula": f"TEC{sufixo}",
            "tipo": "TECNICO",
            "setorId": setor_cotic_id,
        },
    )

    api.chamar(
        "Detalhar o técnico temporário (ADMIN)",
        "GET",
        f"/usuarios/{tecnico_demo_id}",
        token=token_admin,
    )

    api.chamar(
        "Listar usuários filtrando por nome, tipo e setor (ADMIN)",
        "GET",
        "/usuarios",
        token=token_admin,
        params={
            "nome": f"Técnico Demo {sufixo}",
            "tipo": "TECNICO",
            "setorId": setor_cotic_id,
            "page": 0,
            "size": 10,
            "sort": "nome,asc",
        },
    )

    api.chamar(
        "Listar todos os usuários (paginado, ADMIN)",
        "GET",
        "/usuarios",
        token=token_admin,
        params={"page": 0, "size": 10, "sort": "nome,asc"},
    )

    api.chamar(
        "Desativar o técnico temporário (ADMIN)",
        "PATCH",
        f"/usuarios/{tecnico_demo_id}/desativar",
        token=token_admin,
    )

    # --------------------------------------------------------------------- CHAMADOS
    chamado = api.chamar(
        "Abrir chamado como SOLICITANTE (sem informar prioridade -> padrão MEDIA)",
        "POST",
        "/chamados",
        token=token_solicitante,
        corpo={
            "titulo": f"Notebook não liga - Demo {sufixo}",
            "descricao": "Chamado criado pelo script de demonstração do caminho feliz.",
            "local": "Laboratório de Informática - Bloco B",
            "categoriaId": categoria_chamado_id,
        },
        esperado=201,
    )
    chamado_id = chamado["id"]
    exigir(chamado["status"] == "ABERTO", "chamado novo deve nascer ABERTO")
    exigir(chamado["prioridade"] == "MEDIA", "prioridade padrão deve ser MEDIA")
    exigir(chamado["solicitanteId"] == solicitante_id, "solicitante deve ser o usuário do token")
    exigir(chamado["dataAbertura"] is not None, "dataAbertura deve ser preenchida pelo sistema")

    api.chamar(
        "Detalhar o chamado recém-aberto",
        "GET",
        f"/chamados/{chamado_id}",
        token=token_solicitante,
    )

    api.chamar(
        "Listar os chamados do SOLICITANTE (ele vê apenas os próprios)",
        "GET",
        "/chamados",
        token=token_solicitante,
        params={"page": 0, "size": 10, "sort": "dataAbertura,desc"},
    )

    api.chamar(
        "Listar chamados do usuário com filtro de status",
        "GET",
        f"/usuarios/{solicitante_id}/chamados",
        token=token_solicitante,
        params={"status": "ABERTO", "page": 0, "size": 10, "sort": "dataAbertura,desc"},
    )

    data_inicio = (date.today() - timedelta(days=1)).isoformat()
    data_fim = (date.today() + timedelta(days=1)).isoformat()

    filtros_aberto = {
        "status": "ABERTO",
        "prioridade": "MEDIA",
        "setorId": setor_cotic_id,
        "categoriaId": categoria_chamado_id,
        "solicitanteId": solicitante_id,
        "dataInicio": data_inicio,
        "dataFim": data_fim,
        "page": 0,
        "size": 10,
        "sort": "dataAbertura,desc",
    }
    api.chamar(
        "Filtrar chamados (ADMIN): status, prioridade, setor, categoria, solicitante e período",
        "GET",
        "/chamados",
        token=token_admin,
        params=filtros_aberto,
    )

    assumido = api.chamar(
        "Técnico da COTIC assume o chamado",
        "PATCH",
        f"/chamados/{chamado_id}/assumir",
        token=token_tecnico,
    )
    exigir(assumido["status"] == "EM_ATENDIMENTO", "chamado assumido deve ficar EM_ATENDIMENTO")
    exigir(assumido["tecnicoId"] == tecnico_id, "técnico autenticado deve ser o atribuído")

    api.chamar(
        "Filtrar chamados (ADMIN) incluindo o técnico atribuído",
        "GET",
        "/chamados",
        token=token_admin,
        params={
            **filtros_aberto,
            "status": "EM_ATENDIMENTO",
            "tecnicoId": tecnico_id,
        },
    )

    api.chamar(
        "Solicitante registra uma interação no chamado",
        "POST",
        f"/chamados/{chamado_id}/interacoes",
        token=token_solicitante,
        corpo={"texto": "O equipamento não liga mesmo com o carregador conectado."},
        esperado=201,
    )

    api.chamar(
        "Técnico atribuído registra uma interação no chamado",
        "POST",
        f"/chamados/{chamado_id}/interacoes",
        token=token_tecnico,
        corpo={"texto": "Fonte de alimentação testada; vou substituir a fonte."},
        esperado=201,
    )

    detalhe = api.chamar(
        "Detalhar o chamado com o histórico de interações",
        "GET",
        f"/chamados/{chamado_id}",
        token=token_solicitante,
    )
    exigir(len(detalhe["interacoes"]) == 2, "o chamado deveria ter duas interações registradas")

    resolvido = api.chamar(
        "Técnico atribuído resolve o chamado informando a solução",
        "PATCH",
        f"/chamados/{chamado_id}/resolver",
        token=token_tecnico,
        corpo={"solucao": "Fonte substituída e equipamento testado com sucesso."},
    )
    exigir(resolvido["status"] == "RESOLVIDO", "chamado resolvido deve ficar RESOLVIDO")
    exigir(resolvido["solucao"] is not None, "solução deve ser gravada")
    exigir(resolvido["dataFechamento"] is not None, "dataFechamento deve ser preenchida")

    api.chamar(
        "Listar chamados do solicitante com status RESOLVIDO",
        "GET",
        f"/usuarios/{solicitante_id}/chamados",
        token=token_solicitante,
        params={"status": "RESOLVIDO", "page": 0, "size": 10, "sort": "dataAbertura,desc"},
    )

    chamado_cancelar = api.chamar(
        "Abrir segundo chamado com prioridade ALTA (para demonstrar cancelamento)",
        "POST",
        "/chamados",
        token=token_solicitante,
        corpo={
            "titulo": f"Projetor sem imagem - Demo {sufixo}",
            "descricao": "Segundo chamado criado para demonstrar o caminho ABERTO -> CANCELADO.",
            "local": "Sala de Aula 10 - Bloco A",
            "prioridade": "ALTA",
            "categoriaId": categoria_chamado_id,
        },
        esperado=201,
    )
    chamado_cancelar_id = chamado_cancelar["id"]
    exigir(chamado_cancelar["prioridade"] == "ALTA", "prioridade informada deveria ser ALTA")

    cancelado = api.chamar(
        "Próprio solicitante cancela o chamado enquanto está ABERTO",
        "PATCH",
        f"/chamados/{chamado_cancelar_id}/cancelar",
        token=token_solicitante,
    )
    exigir(cancelado["status"] == "CANCELADO", "chamado cancelado deve ficar CANCELADO")
    exigir(cancelado["dataFechamento"] is not None, "dataFechamento deve ser preenchida no cancelamento")

    api.chamar(
        "Listar chamados (ADMIN): visão geral paginada de todos os chamados",
        "GET",
        "/chamados",
        token=token_admin,
        params={"page": 0, "size": 10, "sort": "dataAbertura,desc"},
    )

    # ---------------------------------------------------------------------- RESUMO
    caminho_gerado = gerar_relatorio_html(
        api.acoes,
        caminho_html,
        base_url,
        {
            "solicitante_id": solicitante_id,
            "solicitante_email": email_solicitante,
            "tecnico_demo_id": tecnico_demo_id,
            "chamado_resolvido_id": chamado_id,
            "chamado_cancelado_id": chamado_cancelar_id,
            "setor_cotic_id": setor_cotic_id,
            "categoria_id": categoria_chamado_id,
        },
    )

    print(f"\n{cores.cor(SEPARADOR, CINZA)}")
    print(cores.cor("CAMINHO FELIZ CONCLUÍDO COM SUCESSO", NEGRITO, VERDE))
    print(cores.cor(SEPARADOR, CINZA))
    print(f"{cores.cor('Ações executadas com sucesso:', NEGRITO)} {cores.cor(str(api.acao), VERDE)}")
    print(
        f"{cores.cor('Novo solicitante .......', CIANO)} id={solicitante_id}  "
        f"email={email_solicitante}  perfil=SOLICITANTE"
    )
    print(f"{cores.cor('Técnico temporário .....', CIANO)} id={tecnico_demo_id}  (desativado ao final)")
    print(
        f"{cores.cor('Chamado resolvido ......', CIANO)} id={chamado_id}  "
        f"status={cores.cor('RESOLVIDO', NEGRITO, VERDE)}"
    )
    print(
        f"{cores.cor('Chamado cancelado ......', CIANO)} id={chamado_cancelar_id}  "
        f"status={cores.cor('CANCELADO', NEGRITO, AMARELO)}"
    )
    print(
        f"{cores.cor('Recursos usados ........', CIANO)} setor COTIC (id={setor_cotic_id}), "
        f"categoria id={categoria_chamado_id}"
    )
    print(
        f"{cores.cor('Relatório HTML .........', CIANO)} "
        f"{cores.cor(str(caminho_gerado), NEGRITO, VERDE)}"
    )
    print(
        "\n"
        + cores.cor(
            "Dica: para voltar ao estado inicial do seed, rode `docker compose down -v` e suba de novo.",
            CINZA,
        )
    )
    return 0


def modo_cor(modo: str) -> bool:
    if modo == "sempre":
        return True
    if modo == "nunca":
        return False
    if os.getenv("NO_COLOR") is not None:
        return False
    return sys.stdout.isatty()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Executa e mostra o caminho feliz completo da API do Sistema de Chamados do IFRN.",
    )
    parser.add_argument(
        "--base-url",
        default=os.getenv("API_URL", "http://localhost:8080"),
        help="URL base da API (padrão: http://localhost:8080 ou variável API_URL)",
    )
    parser.add_argument(
        "--espera",
        type=float,
        default=float(os.getenv("DEMO_ESPERA_API", "60")),
        help="Segundos máximos para aguardar a API subir (padrão: 60)",
    )
    parser.add_argument(
        "--cor",
        choices=("auto", "sempre", "nunca"),
        default="auto",
        help="Colorir a saída: auto (só em terminal), sempre ou nunca (padrão: auto)",
    )
    parser.add_argument(
        "--html",
        default=None,
        help=(
            "Caminho do relatório HTML didático "
            "(padrão: demo_caminho_feliz.html na raiz do projeto)"
        ),
    )
    args = parser.parse_args()

    cores = Cores(modo_cor(args.cor))
    caminho_html = (
        Path(args.html).expanduser()
        if args.html
        else Path(__file__).resolve().parent.parent / "demo_caminho_feliz.html"
    )

    try:
        return executar(args.base_url, args.espera, cores, caminho_html)
    except ConnectionError as erro:
        print(cores.cor(f"\nERRO DE CONEXÃO: {erro}", NEGRITO, VERMELHO), file=sys.stderr)
        return 1
    except ApiError as erro:
        print(cores.cor(f"\nERRO: {erro}", NEGRITO, VERMELHO), file=sys.stderr)
        return 1
    except RuntimeError as erro:
        print(cores.cor(f"\nERRO: {erro}", NEGRITO, VERMELHO), file=sys.stderr)
        return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
