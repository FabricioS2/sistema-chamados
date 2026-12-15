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

GRUPOS_INFO: list[tuple[str, str, str]] = [
    (
        "Autenticação e visão geral",
        "autenticacao",
        "Tudo começa com autenticação. A API é stateless: o login devolve um JWT assinado que "
        "identifica o usuário e seu perfil (ADMIN, SOLICITANTE ou TECNICO), e esse token é enviado "
        "no cabeçalho Authorization: Bearer em todas as chamadas seguintes. O cadastro público "
        "sempre cria um SOLICITANTE.",
    ),
    (
        "Setores e categorias",
        "setores-categorias",
        "Setores organizam o atendimento (ex.: COTIC, Manutenção) e cada categoria pertence a um "
        "setor — é o setor da categoria que define para onde o chamado vai. O ADMIN demonstra o "
        "CRUD completo com um setor e uma categoria temporários, que são excluídos ao final; "
        "depois usamos uma categoria do seed para o fluxo de chamados.",
    ),
    (
        "Usuários",
        "usuarios",
        "O ADMIN mantém o cadastro de usuários. Para ser TÉCNICO é obrigatório estar vinculado a "
        "um setor. Criamos um técnico temporário, editamos seus dados, listamos com filtros e o "
        "desativamos. A senha é gravada com BCrypt e nunca aparece nas respostas.",
    ),
    (
        "Chamados",
        "chamados",
        "Aqui acontece o ciclo de vida completo. Um SOLICITANTE abre chamados, um TÉCNICO do "
        "setor da categoria assume e registra o andamento, o solicitante também interage e o "
        "técnico encerra com a solução. Também mostramos o cancelamento pelo próprio solicitante "
        "e as consultas com paginação, filtros e controle de visibilidade por perfil.",
    ),
]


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
@media (max-width: 860px) {
  .ciclo-grade { grid-template-columns: 1fr; }
}
@media print {
  .indice, .toolbar { display: none !important; }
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


def _card_acao(acao: Acao) -> str:
    metodo_classe = f"m-{acao.metodo.lower()}"
    status_classe = "status-ok" if acao.sucesso else "status-erro"
    titulo = html_lib.escape(acao.titulo)
    explicacao = html_lib.escape(acao.explicacao)
    url = html_lib.escape(acao.url)
    metodo = html_lib.escape(acao.metodo)
    frase = html_lib.escape(acao.frase_status)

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
    <article class="acao" id="acao-{acao.numero:02d}">
      <div class="acao-topo">
        <span class="numero">{acao.numero:02d}</span>
        <h3>{titulo}</h3>
        <span class="badge {metodo_classe}">{metodo}</span>
        <span class="badge {status_classe}">HTTP {acao.status}</span>
      </div>
      <div class="rota"><code>{metodo} {url}</code></div>
      <div class="explicacao">
        <span class="explicacao-rotulo">O que acontece nesta etapa</span>
        <p>{explicacao}</p>
      </div>
      <details class="json-box">
        <summary>Ver requisição e resposta JSON</summary>
        <div class="json-grid">
          {''.join(paineis)}
        </div>
      </details>
    </article>"""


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

    nav_links: list[str] = [
        '<a href="#visao-geral">Visão geral</a>',
        '<a href="#ciclo-vida">Ciclo de vida</a>',
    ]
    secoes_grupos: list[str] = []
    indice_grupo = 0

    grupos_ordenados = [(nome, slug, intro) for nome, slug, intro in GRUPOS_INFO if nome in grupos_acoes]
    for nome_grupo in grupos_acoes:
        if not any(nome == nome_grupo for nome, _, _ in GRUPOS_INFO):
            grupos_ordenados.append(
                (nome_grupo, f"grupo-{indice_grupo}", "Ações complementares executadas no caminho feliz.")
            )

    for nome, slug, intro in grupos_ordenados:
        indice_grupo += 1
        anchor = f"grupo-{slug}"
        acoes_grupo = grupos_acoes[nome]
        nav_links.append(f'<a href="#{anchor}">{html_lib.escape(nome)} ({len(acoes_grupo)})</a>')
        cards = "\n".join(_card_acao(acao) for acao in acoes_grupo)
        secoes_grupos.append(
            f"""
    <section class="bloco" id="{anchor}">
      <div class="grupo-cabecalho">
        <span class="grupo-indice">Etapa {indice_grupo} de {len(grupos_ordenados)} · {len(acoes_grupo)} ações</span>
        <h2>{html_lib.escape(nome)}</h2>
        <p>{html_lib.escape(intro)}</p>
      </div>
      <div class="acoes">
        {cards}
      </div>
    </section>"""
        )

    nav_links.append('<a href="#resumo-final">Resumo final</a>')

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

  <nav class="indice" aria-label="Seções do relatório">
    <div class="container nav-inner">
      {''.join(nav_links)}
    </div>
  </nav>

  <main class="container">
    <section class="bloco" id="visao-geral">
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
          Cada card tem uma explicação didática e um bloco expansível com o JSON enviado na
          requisição e devolvido pela API. Senhas são ocultadas no relatório e tokens JWT são
          abreviados para manter a leitura confortável.
        </p>
        <div class="legenda">
          <span><span class="badge m-get">GET</span> consulta</span>
          <span><span class="badge m-post">POST</span> criação</span>
          <span><span class="badge m-put">PUT</span> atualização</span>
          <span><span class="badge m-patch">PATCH</span> transição de estado</span>
          <span><span class="badge m-delete">DELETE</span> exclusão</span>
          <span><span class="badge status-ok">HTTP 2xx</span> sucesso</span>
        </div>
        <div class="toolbar">
          <button type="button" onclick="definirTodos(true)">Expandir todos os JSONs</button>
          <button type="button" onclick="definirTodos(false)">Recolher todos os JSONs</button>
          <button type="button" onclick="window.print()">Imprimir / salvar PDF</button>
        </div>
      </div>
    </section>

    <section class="bloco" id="ciclo-vida">
      <div class="painel">
        <h2>Ciclo de vida do chamado</h2>
        <p>O script percorre as duas transições principais do domínio:</p>
        <div class="ciclo-grade">
          <div class="fluxo">
            <div class="fluxo-linha">
              <span class="status-pill s-aberto">ABERTO</span>
              <span class="seta">→ PATCH /assumir (técnico do setor) →</span>
              <span class="status-pill s-atendimento">EM_ATENDIMENTO</span>
              <span class="seta">→ PATCH /resolver (técnico atribuído) →</span>
              <span class="status-pill s-resolvido">RESOLVIDO</span>
            </div>
            <div class="fluxo-linha">
              <span class="status-pill s-aberto">ABERTO</span>
              <span class="seta">→ PATCH /cancelar (próprio solicitante) →</span>
              <span class="status-pill s-cancelado">CANCELADO</span>
            </div>
          </div>
          <ul class="regras">
            <li>Todo chamado nasce <strong>ABERTO</strong>, com <code>dataAbertura</code> do sistema e prioridade <code>MEDIA</code> se não informada.</li>
            <li>Só <strong>SOLICITANTE</strong> abre chamado; só <strong>TÉCNICO</strong> do setor da categoria assume; só o técnico atribuído resolve, com solução obrigatória.</li>
            <li>Só o próprio solicitante cancela enquanto <code>ABERTO</code>; chamados encerrados não aceitam novas interações.</li>
            <li>Apenas o solicitante e o técnico atribuído registram interações; a identidade vem do JWT, nunca do corpo.</li>
          </ul>
        </div>
      </div>
    </section>

    {''.join(secoes_grupos)}

    <section class="bloco" id="resumo-final">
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

  <footer>
    Gerado por <code>scripts/demo_caminho_feliz.py</code> · Sistema de Chamados do IFRN · Spring Boot 4 + JWT + PostgreSQL + Flyway
  </footer>

  <script>
    function definirTodos(abrir) {{
      document.querySelectorAll('details.json-box').forEach(function (item) {{
        item.open = abrir;
      }});
    }}
    window.addEventListener('beforeprint', function () {{ definirTodos(true); }});
  </script>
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

    login_tecnico = api.chamar(
        "Login do TÉCNICO do seed (Carlos, setor COTIC)",
        "POST",
        "/auth/login",
        corpo={"email": tecnico_email, "senha": tecnico_senha},
    )
    exigir(login_tecnico["perfil"] == "TECNICO", "login do técnico deveria ter perfil TECNICO")
    token_tecnico = login_tecnico["token"]
    tecnico_id = login_tecnico["usuarioId"]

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
