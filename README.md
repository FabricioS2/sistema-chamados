# Sistema de Chamados de Suporte do IFRN — API REST (v2)

> Projeto da disciplina **Desenvolvimento de Sistemas Corporativos** (TADS — IFRN Campus Pau dos Ferros, 2026.2).
> API REST em **Java 21 + Spring Boot 4 + Spring Data JPA + PostgreSQL**, com **DTOs/MapStruct**, **Spring Security + JWT**, esquema versionado por **Flyway** e entrega em **Docker**.

Quando um projetor para de funcionar ou o Wi-Fi do laboratório cai, o servidor ou aluno avisa o setor responsável por WhatsApp, e-mail ou pessoalmente — sem registro, sem prioridade e sem histórico. Esta API centraliza esses pedidos: o solicitante abre um chamado informando o problema, o local e a categoria; o chamado vai para o setor responsável (COTIC para TI, Manutenção para infraestrutura), onde um técnico o assume, registra o andamento e o encerra. Um administrador mantém setores, categorias e técnicos. O solicitante acompanha tudo pelo histórico.

A **versão 2** acrescenta:

- **DTOs em toda a borda da API** (nenhuma entidade JPA é recebida ou devolvida por controller), com **MapStruct** gerando os mappers;
- **Spring Security com JWT**: login, senha BCrypt, perfis `ADMIN`, `SOLICITANTE` e `TECNICO`, autorização por URL, por método (`@PreAuthorize`) e por dono do recurso;
- **Usuário ADMIN** criado por seed, com credenciais documentadas abaixo.

---

## Sumário

- [Como executar](#como-executar)
- [Credenciais de demonstração](#credenciais-de-demonstração)
- [Autenticação: registrar, login e Bearer](#autenticação-registrar-login-e-bearer)
- [Stack](#stack)
- [Arquitetura em camadas](#arquitetura-em-camadas)
- [DTOs e MapStruct](#dtos-e-mapstruct)
- [Spring Security com JWT](#spring-security-com-jwt)
- [Modelo de dados](#modelo-de-dados)
- [Ciclo de vida e regras de negócio](#ciclo-de-vida-e-regras-de-negócio)
- [Perfis e autorização](#perfis-e-autorização)
- [Endpoints](#endpoints)
- [Paginação e filtros](#paginação-e-filtros)
- [Formato padronizado de erro](#formato-padronizado-de-erro)
- [Fluxo completo de exemplo](#fluxo-completo-de-exemplo)
- [Dados iniciais](#dados-iniciais)
- [Flyway: migrations, checksum e por que não usar `ddl-auto=update`](#flyway-migrations-checksum-e-por-que-não-usar-ddl-autoupdate)
- [Testes](#testes)
- [Decisões de projeto](#decisões-de-projeto)

---

## Como executar

### Com Docker (recomendado — não exige nada além do Docker)

```bash
git clone https://github.com/FabricioS2/sistema-chamados.git
cd sistema-chamados
docker compose up
```

A API responde em **http://localhost:8080** e o PostgreSQL em `localhost:5432`. Não há passo manual: o compose sobe o banco, espera o `healthcheck` (`pg_isready`), o Flyway aplica as migrations (incluindo o ADMIN do seed) e o Hibernate apenas valida o esquema (`ddl-auto=validate`).

> Na primeira execução o `docker compose up` constrói a imagem automaticamente. Depois de alterar o código, use `docker compose up --build` para reconstruí-la.

```bash
docker compose down        # para os containers, mantém os dados
docker compose down -v     # para e apaga o volume do banco
```

As configurações padrão são de **desenvolvimento** e podem ser sobrescritas por um arquivo `.env` (veja `.env.example`):

| Variável | Padrão | Descrição |
| --- | --- | --- |
| `POSTGRES_DB` | `chamados` | nome do banco |
| `POSTGRES_USER` | `chamados` | usuário do banco |
| `POSTGRES_PASSWORD` | `chamados123` | senha do banco (**troque em produção**) |
| `POSTGRES_PORT` | `5432` | porta do banco publicada no host |
| `API_PORT` | `8080` | porta da API publicada no host |
| `JWT_SECRET` | segredo de desenvolvimento | chave HMAC-SHA256, **mínimo 32 bytes**; troque em produção |
| `JWT_EXPIRATION` | `3600000` | validade do token em milissegundos (1 hora) |

> O `JWT_SECRET` **não** tem valor fixo no `application.properties`; a aplicação lê a variável de ambiente. O valor padrão existe apenas no `docker-compose.yml`/`.env.example` para o ambiente acadêmico de demonstração.

### Sem Docker (Java 21 + Maven + PostgreSQL local)

```bash
export DB_URL=jdbc:postgresql://localhost:5432/chamados
export DB_USERNAME=chamados
export DB_PASSWORD=sua-senha          # obrigatória
export JWT_SECRET=uma-chave-com-pelo-menos-32-bytes
export JWT_EXPIRATION=3600000         # opcional

mvn spring-boot:run
mvn test                              # 109 testes, não precisam de banco
```

---

## Credenciais de demonstração

Criadas por migration (`V5__inserir_usuario_admin.sql` e senha inicial dos usuários da V2):

| Perfil | E-mail | Senha |
| --- | --- | --- |
| **ADMIN** | `admin@ifrn.edu.br` | `Admin@2026` |
| SOLICITANTE (Maria, id 1) | `maria.silva@ifrn.edu.br` | `ifrn@2026` |
| SOLICITANTE (João Pedro, id 2) | `joao.alves@escolar.ifrn.edu.br` | `ifrn@2026` |
| SOLICITANTE (Fernanda, id 3) | `fernanda.lima@ifrn.edu.br` | `ifrn@2026` |
| TECNICO/COTIC (Carlos, id 4) | `carlos.pereira@ifrn.edu.br` | `ifrn@2026` |
| TECNICO/COTIC (Ana, id 5) | `ana.rocha@ifrn.edu.br` | `ifrn@2026` |
| TECNICO/MANUT (José, id 6) | `jose.santos@ifrn.edu.br` | `ifrn@2026` |
| TECNICO/BIB (Patrícia, id 7) | `patricia.ferreira@ifrn.edu.br` | `ifrn@2026` |

As senhas são hashes **BCrypt**; a senha em texto puro existe apenas nesta documentação. O ADMIN pode criar novos técnicos em `POST /usuarios` e desativá-los em `PATCH /usuarios/{id}/desativar`.

---

## Autenticação: registrar, login e Bearer

Os únicos endpoints públicos são `POST /auth/registrar` (cria **sempre** um `SOLICITANTE`) e `POST /auth/login`. Todos os demais exigem:

```http
Authorization: Bearer <token>
```

### Login

```bash
curl -X POST http://localhost:8080/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@ifrn.edu.br","senha":"Admin@2026"}'
```

```json
{
  "token": "eyJhbGciOiJIUzI1NiJ9...",
  "tipo": "Bearer",
  "expiraEm": 3600,
  "usuarioId": 8,
  "nome": "Administrador do Sistema",
  "email": "admin@ifrn.edu.br",
  "perfil": "ADMIN"
}
```

### Cadastro público de solicitante

```bash
curl -i -X POST http://localhost:8080/auth/registrar \
  -H 'Content-Type: application/json' \
  -d '{
    "nome": "Aluno Novo",
    "email": "aluno.novo@ifrn.edu.br",
    "senha": "minhasenha123",
    "matricula": "2026001234"
  }'
```

Retorna `201 Created`, o usuário criado (sem senha) e `Location: /usuarios/{id}`. Tentar cadastrar e-mail já existente retorna `409`.

### Usar o token

```bash
TOKEN=$(curl -s -X POST http://localhost:8080/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"maria.silva@ifrn.edu.br","senha":"ifrn@2026"}' | jq -r .token)

curl -H "Authorization: Bearer $TOKEN" http://localhost:8080/chamados
```

Sem token, ou com token inválido/expirado, a resposta é **401** com JSON padronizado. Autenticado sem permissão (perfil errado ou recurso de outro usuário/setor), **403**.

---

## Stack

| Camada | Tecnologia |
| --- | --- |
| Linguagem | Java 21 (records, `switch` expressions, text blocks) |
| Framework | Spring Boot 4.1.2 (Spring Framework 7, Tomcat 11) |
| Persistência | Spring Data JPA + Hibernate ORM 7 |
| Banco | PostgreSQL 17 (imagem Alpine no compose) |
| Migrations | Flyway (`spring-boot-starter-flyway` + `flyway-database-postgresql`) |
| Segurança | Spring Security 7 + JWT (JJWT 0.12.6) + BCrypt |
| DTOs | MapStruct 1.6.3 (mappers gerados em tempo de compilação) |
| Validação | Jakarta Bean Validation |
| Build | Maven 3.9 |
| Boilerplate | Lombok (somente nas entidades) |
| Testes | JUnit 5, Mockito, AssertJ, MockMvc, Spring Security Test |
| Entrega | Dockerfile multi-stage + `docker-compose.yml` |

---

## Arquitetura em camadas

```
src/main/java/br/edu/ifrn/chamados/
├── SistemaChamadosApplication.java
├── controller/                       # recebe a requisição, chama o service, devolve DTO
│   ├── AuthController.java           # /auth/registrar e /auth/login (públicos)
│   ├── ApiIndexController.java       # GET / (índice de rotas)
│   ├── SetorController.java
│   ├── CategoriaController.java
│   ├── UsuarioController.java
│   └── ChamadoController.java
├── service/                          # TODAS as regras de negócio e transações
│   ├── AuthService.java              # cadastro público e login JWT
│   ├── UsuarioAutenticadoService.java# identidade vem do SecurityContext, nunca do corpo
│   ├── SetorService.java
│   ├── CategoriaService.java
│   ├── UsuarioService.java           # senha BCrypt, perfis, desativação
│   └── ChamadoService.java           # ciclo de vida + recorte por perfil
├── repository/                       # interfaces JpaRepository + @Query
├── model/                            # entidades JPA e enums
├── dto/                              # records de entrada e saída (nunca entidades)
├── mapper/                           # interfaces MapStruct (5 mappers)
├── security/                         # SecurityConfig, JWT, UserDetailsService, 401/403 JSON
└── exception/                        # exceções próprias + @RestControllerAdvice
```

**Regras da arquitetura aplicada:**

- **Controller não tem regra de negócio.** Só faz binding/validação, chama o service e monta `ResponseEntity`/`Location`. `@PreAuthorize` é usado apenas como barreira de autorização; as regras de domínio continuam no service.
- **Service concentra as regras** e lança exceções próprias: `RegraNegocioException` (409), `RecursoNaoEncontradoException` (404), `DadosInvalidosException` (400) e `AcessoNegadoException` (403). Escritas são `@Transactional`; leituras, `@Transactional(readOnly = true)`.
- **Injeção de dependência por construtor** em todos os beans, sem `@Autowired` em atributo. Os mappers MapStruct também são injetados por construtor.
- **Repository estende `JpaRepository`**, com filtros por métodos derivados e `@Query`.
- **`spring.jpa.open-in-view=false`**: a conversão entidade → DTO acontece dentro da transação do service.
- **Nenhuma entidade JPA atravessa a borda HTTP.**

---

## DTOs e MapStruct

Todos os controllers recebem `*Request` e devolvem `*Response`, records com Bean Validation na entrada. As conversões são feitas por cinco mappers MapStruct com `componentModel = "spring"`:

| Mapper | Conversões principais |
| --- | --- |
| `SetorMapper` | `toResponse`, `toResponseList`, `toEntity`, `updateEntity(@MappingTarget)` |
| `CategoriaMapper` | setor achatado em `setorId`/`setorNome`/`setorSigla`; lista; `@MappingTarget` |
| `UsuarioMapper` | setor achatado; senha sempre ignorada; lista; `toEntity` para cadastro público e administrativo; `@MappingTarget` |
| `ChamadoMapper` | solicitante, técnico, categoria e setor achatados; lista; interações no detalhe; `toEntity` ignorando id/status/datas/solução/relacionamentos |
| `InteracaoMapper` | autor achatado em `autorId`/`autorNome`/`autorTipo`; lista; `toEntity` |

Requisitos atendidos no conjunto do projeto:

- **Conversão de listas** (`toResponseList`) usada, por exemplo, no histórico de interações do detalhe do chamado;
- **Relacionamento achatado**: `categoria.nome → categoriaNome`, `solicitante.nome → solicitanteNome`, `autor.nome → autorNome` etc.;
- **Campos que o cliente não define** ignorados: `id`, `senha`, `ativo`, `status`, `dataAbertura`, `dataFechamento`, `solucao` e relacionamentos;
- **Atualização parcial** nos `PUT` de setor, categoria e usuário com `@MappingTarget`;
- **Senha nunca aparece** em resposta: não existe campo `senha` em `UsuarioResponse` e o mapper ignora a origem/destino.

Exemplo real do `ChamadoMapper`:

```java
@Mapper(componentModel = "spring")
public interface ChamadoMapper {

    @Mapping(target = "solicitanteId", source = "solicitante.id")
    @Mapping(target = "solicitanteNome", source = "solicitante.nome")
    @Mapping(target = "categoriaNome", source = "categoria.nome")
    @Mapping(target = "setorSigla", source = "categoria.setor.sigla")
    @Mapping(target = "interacoes", expression = "java(java.util.List.of())")
    ChamadoResponse toResponse(Chamado chamado);

    List<ChamadoResponse> toResponseList(List<Chamado> chamados);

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
```

As implementações são geradas em `target/generated-sources/annotations/.../mapper/*MapperImpl.java` durante o build e viram beans Spring.

---

## Spring Security com JWT

### Autenticação

- `Usuario` implementa `UserDetails`; `UsuarioDetailsService` carrega pelo e-mail (`findByEmailIgnoreCase`).
- Senhas são gravadas com `BCryptPasswordEncoder`; o cadastro público e o administrativo sempre fazem o hash no service.
- `POST /auth/login` usa o `AuthenticationManager` (DaoAuthenticationProvider + BCrypt) e emite o token.
- O JWT leva no `subject` o e-mail, no claim `perfil` o tipo do usuário (`ADMIN`, `SOLICITANTE` ou `TECNICO`), `iat` e `exp`.
- `JwtAuthenticationFilter` valida assinatura/expiração, recarrega o usuário do banco (conta desativada perde o acesso na hora) e popula o `SecurityContext`.
- A API é **stateless**: `SessionCreationPolicy.STATELESS`, CSRF desabilitado, nenhum cookie de sessão.
- O segredo e a expiração vêm de `JWT_SECRET` e `JWT_EXPIRATION` (variáveis de ambiente).
- 401 e 403 são devolvidos com o mesmo JSON padronizado dos demais erros (`RestAuthenticationEntryPoint` e `RestAccessDeniedHandler`).

### Autorização

- Regras por URL no `SecurityFilterChain` (apenas `POST /auth/registrar` e `POST /auth/login` são públicos; escrita de setores/categorias e área de usuários só `ADMIN`; chamados autenticados).
- Segurança em nível de método com `@PreAuthorize` nos controllers de chamados e de usuários.
- **Dono do recurso** verificado no service com o usuário do `SecurityContext`, nunca com um id enviado pelo cliente:
  - `GET /chamados/{id}`: ADMIN vê tudo; SOLICITANTE só os próprios; TECNICO só os do seu setor;
  - `GET /usuarios/{id}/chamados`: o próprio usuário ou ADMIN;
  - `PATCH /chamados/{id}/cancelar`: só o solicitante que abriu;
  - interações: só o solicitante ou o técnico atribuído.
- Técnico não assume nem resolve chamado de outro setor (regra de negócio → 409).

---

## Modelo de dados

| Entidade | Atributos | Relacionamentos |
| --- | --- | --- |
| `Setor` | id, nome, **sigla (única)** | várias categorias e técnicos |
| `Categoria` | id, nome, descrição | pertence a um setor |
| `Usuario` | id, nome, **email (único, login)**, **senha (BCrypt)**, matrícula, tipo (`ADMIN`/`SOLICITANTE`/`TECNICO`), **ativo** | técnico pertence a um setor |
| `Chamado` | id, título, descrição, local, prioridade, status, dataAbertura, dataFechamento, solução | solicitante, categoria e técnico opcional; várias interações |
| `Interacao` | id, texto, dataHora | pertence a um chamado e tem um autor |

```mermaid
erDiagram
    SETOR ||--o{ CATEGORIA : "tem"
    SETOR ||--o{ USUARIO : "lota técnicos"
    CATEGORIA ||--o{ CHAMADO : "classifica"
    USUARIO ||--o{ CHAMADO : "solicita"
    USUARIO |o--o{ CHAMADO : "atende (opcional)"
    CHAMADO ||--o{ INTERACAO : "registra"
    USUARIO ||--o{ INTERACAO : "autora"

    SETOR { bigint id PK  varchar nome  varchar sigla UK }
    CATEGORIA { bigint id PK  varchar nome  varchar descricao  bigint setor_id FK }
    USUARIO { bigint id PK  varchar nome  varchar email UK  varchar matricula  varchar tipo  varchar senha  boolean ativo  bigint setor_id FK }
    CHAMADO { bigint id PK  varchar titulo  varchar descricao  varchar local  varchar prioridade  varchar status  timestamp data_abertura  timestamp data_fechamento  varchar solucao  bigint solicitante_id FK  bigint categoria_id FK  bigint tecnico_id FK }
    INTERACAO { bigint id PK  varchar texto  timestamp data_hora  bigint chamado_id FK  bigint autor_id FK }
```

- `@ManyToOne` para `categoria.setor`, `usuario.setor`, `chamado.solicitante/categoria/tecnico`, `interacao.chamado/autor`; `@OneToMany(mappedBy = ...)` no lado inverso.
- `@Enumerated(EnumType.STRING)` em prioridade, status e tipo.
- `@OrderBy("dataHora ASC")` no histórico.
- Unicidade garantida nas migrations e checada no service para devolver 409 com mensagem clara.

---

## Ciclo de vida e regras de negócio

```
ABERTO ──assumir──► EM_ATENDIMENTO ──resolver──► RESOLVIDO
   │
   └────cancelar───► CANCELADO
```

A máquina de estados fica em `StatusChamado.permiteTransicaoPara(...)` e é aplicada por `ChamadoService.exigirTransicao(...)`.

| # | Regra | Implementação | HTTP se violar |
| --- | --- | --- | --- |
| 1 | Chamado nasce `ABERTO`, `dataAbertura` do sistema e prioridade `MEDIA` quando omitida | `ChamadoService.abrir` | — |
| 2 | Apenas `SOLICITANTE` abre chamado | `ChamadoService.abrir` + `@PreAuthorize` | 403/409 |
| 3 | Técnico só assume chamado `ABERTO` de categoria do seu setor; vira `EM_ATENDIMENTO` | `ChamadoService.assumir` | 409 |
| 4 | Só o técnico atribuído resolve, com solução obrigatória; preenche `dataFechamento` | `ChamadoService.resolver` (valida solução no service) + `@NotBlank` no DTO | 409/400 |
| 5 | Só o próprio solicitante cancela, enquanto `ABERTO` | `ChamadoService.cancelar` | 409 |
| 6 | `RESOLVIDO`/`CANCELADO` não aceitam alterações nem interações | `StatusChamado.isEncerrado` | 409 |
| 7 | Só solicitante e técnico atribuído registram interações | `ChamadoService.registrarInteracao` | 409 |
| 8 | Não excluir setor/categoria com chamados vinculados | `SetorService.excluir` / `CategoriaService.excluir` | 409 |

Na v2 o autor de cada ação vem do **JWT**; não há mais `solicitanteId`, `tecnicoId` ou `autorId` no corpo das requisições.

---

## Perfis e autorização

| Perfil | Pode fazer |
| --- | --- |
| **ADMIN** | CRUD de setores e categorias; cadastrar, editar e desativar técnicos; listar/consultar qualquer chamado; listar/consultar usuários. |
| **SOLICITANTE** | Abrir chamado; listar e consultar apenas os próprios; registrar interação nos próprios; cancelar o próprio chamado enquanto `ABERTO`. |
| **TECNICO** | Listar e consultar chamados do seu setor; assumir chamado `ABERTO` do seu setor; interagir e resolver chamados atribuídos a ele. |
| **Autenticado (qualquer perfil)** | Consultar setores e categorias; consultar os próprios chamados em `/usuarios/{id}/chamados`. |

Além das regras por URL, os services verificam o dono/setor usando `UsuarioAutenticadoService`, que lê o e-mail do token e recarrega o usuário do banco.

---

## Endpoints

### Autenticação — `/auth` (públicos)

| Método e rota | O que faz | Sucesso |
| --- | --- | --- |
| `POST /auth/registrar` | cadastra um SOLICITANTE | 201 + `Location` |
| `POST /auth/login` | autentica e devolve o JWT | 200 |

### Setores — `/setores`

| Método e rota | O que faz | Perfil | Sucesso |
| --- | --- | --- | --- |
| `POST /setores` | cria setor | ADMIN | 201 + `Location` |
| `GET /setores` | lista paginada (filtro `nome`) | autenticado | 200 |
| `GET /setores/{id}` | detalha | autenticado | 200 |
| `PUT /setores/{id}` | atualiza | ADMIN | 200 |
| `DELETE /setores/{id}` | exclui (regra 8) | ADMIN | 204 |
| `GET /setores/{id}/categorias` | categorias do setor | autenticado | 200 |

### Categorias — `/categorias`

| Método e rota | O que faz | Perfil | Sucesso |
| --- | --- | --- | --- |
| `POST /categorias` | cria categoria em um setor | ADMIN | 201 + `Location` |
| `GET /categorias` | lista paginada (`nome`, `setorId`) | autenticado | 200 |
| `GET /categorias/{id}` | detalha | autenticado | 200 |
| `PUT /categorias/{id}` | atualiza | ADMIN | 200 |
| `DELETE /categorias/{id}` | exclui (regra 8) | ADMIN | 204 |

### Usuários — `/usuarios`

| Método e rota | O que faz | Perfil | Sucesso |
| --- | --- | --- | --- |
| `POST /usuarios` | cadastra usuário/técnico (senha obrigatória) | ADMIN | 201 + `Location` |
| `GET /usuarios` | lista paginada (`nome`, `tipo`, `setorId`) | ADMIN | 200 |
| `GET /usuarios/{id}` | detalha | ADMIN | 200 |
| `PUT /usuarios/{id}` | atualiza (senha nula preserva a atual) | ADMIN | 200 |
| `PATCH /usuarios/{id}/desativar` | desativa técnico | ADMIN | 200 |
| `GET /usuarios/{id}/chamados` | chamados do próprio usuário (ou qualquer um, se ADMIN; filtro `status`) | dono ou ADMIN | 200 |

Não há `DELETE /usuarios`: o histórico dos chamados precisa preservar solicitantes e técnicos.

### Chamados — `/chamados`

| Método e rota | O que faz | Perfil | Sucesso |
| --- | --- | --- | --- |
| `POST /chamados` | abre chamado (solicitante vem do JWT) | SOLICITANTE | 201 + `Location` |
| `GET /chamados` | lista paginada; recorte automático por perfil | autenticado | 200 |
| `GET /chamados/{id}` | detalha com interações; valida dono/setor | dono, setor ou ADMIN | 200 |
| `PATCH /chamados/{id}/assumir` | técnico assume (sem corpo) | TECNICO | 200 |
| `PATCH /chamados/{id}/resolver` | técnico atribuído resolve (corpo `solucao`) | TECNICO | 200 |
| `PATCH /chamados/{id}/cancelar` | solicitante dono cancela (sem corpo) | SOLICITANTE | 200 |
| `POST /chamados/{id}/interacoes` | registra interação (corpo `texto`) | solicitante dono ou técnico atribuído | 201 + `Location` |

---

## Paginação e filtros

Toda listagem usa `Pageable`: `page` (inicia em 0), `size` (padrão **10**, máximo **50**) e `sort`.

```
GET /chamados?status=ABERTO&setorId=1&prioridade=ALTA&page=0&size=10&sort=dataAbertura,desc
```

O envelope de resposta:

```json
{
  "content": [ { "id": 1, "titulo": "Wi-Fi do Laboratório...", "...": "..." } ],
  "page": 0,
  "size": 10,
  "totalElements": 1,
  "totalPages": 1
}
```

Filtros combináveis; filtro não informado é ignorado:

| Listagem | Filtros |
| --- | --- |
| `GET /setores` | `nome` (contém, sem diferenciar maiúsculas) |
| `GET /categorias` | `nome`, `setorId` |
| `GET /usuarios` | `nome`, `tipo`, `setorId` |
| `GET /chamados` | `status`, `prioridade`, `setorId`, `categoriaId`, `solicitanteId`, `tecnicoId`, `dataInicio`, `dataFim` |
| `GET /usuarios/{id}/chamados` | `status` |

Na v2, o recorte de segurança é aplicado **depois** dos filtros: SOLICITANTE tem `solicitanteId` forçado para o próprio id; TECNICO tem `setorId` forçado para o seu setor; ADMIN usa os filtros como enviados.

Detalhes técnicos da consulta:

- `cast(:nome as string)` dá tipo ao parâmetro nulo (PostgreSQL não infere `lower(bytea)`).
- O período usa flags booleanas para evitar `timestamp` nulo sem tipo.
- `left join` de categoria/setor/técnico evita sumir chamados sem técnico.
- `dataInicio`/`dataFim` são datas (`yyyy-MM-dd`) e viram `00:00:00` e `23:59:59.999999`.

---

## Formato padronizado de erro

Todos os erros devolvem o mesmo JSON (`ErroResponse`), inclusive 401 e 403:

```json
{
  "timestamp": "2026-12-10T09:14:02.117",
  "status": 403,
  "mensagem": "Você só pode consultar os seus próprios chamados.",
  "caminho": "/chamados/2"
}
```

Erros de validação acrescentam `erros` por campo:

```json
{
  "timestamp": "2026-12-10T09:15:31.904",
  "status": 400,
  "mensagem": "Falha de validação: 2 campo(s) inválido(s) na requisição.",
  "caminho": "/setores",
  "erros": [
    { "campo": "sigla", "mensagem": "A sigla do setor é obrigatória." },
    { "campo": "nome",  "mensagem": "O nome do setor é obrigatório." }
  ]
}
```

| Código | Quando |
| --- | --- |
| 400 | dado inválido: campo vazio, e-mail mal formatado, JSON malformado, enum/id inválido |
| 401 | sem token, token inválido/expirado, credenciais de login inválidas ou conta desativada |
| 403 | autenticado sem permissão de perfil ou tentando acessar recurso de outro usuário/setor |
| 404 | recurso ou rota inexistente |
| 405 | método HTTP não suportado |
| 409 | regra de negócio: transição inválida, técnico de outro setor, e-mail/sigla duplicados, exclusão com vínculos |
| 415 | `Content-Type` diferente de `application/json` |
| 500 | erro inesperado (logado, sem vazar detalhe interno) |

---

## Fluxo completo de exemplo

O fluxo abaixo cobre login → abrir chamado → técnico assume → interação → encerramento, além de 401/403. Use `jq` se quiser extrair o token automaticamente.

```bash
# 1) Login da solicitante Maria (id 1)
TOKEN_MARIA=$(curl -s -X POST http://localhost:8080/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"maria.silva@ifrn.edu.br","senha":"ifrn@2026"}' | jq -r .token)

# 2) Maria abre um chamado na categoria 2 (Equipamentos de Informática / COTIC)
curl -i -X POST http://localhost:8080/chamados \
  -H "Authorization: Bearer $TOKEN_MARIA" \
  -H 'Content-Type: application/json' \
  -d '{
    "titulo": "Impressora do setor financeiro não imprime",
    "descricao": "A fila de impressão trava e o equipamento fica com o led piscando.",
    "local": "Setor Financeiro - Bloco Administrativo",
    "categoriaId": 2
  }'
# 201 Created; status ABERTO; prioridade MEDIA; dataAbertura preenchida

# 3) Login do técnico Carlos (id 4, COTIC)
TOKEN_CARLOS=$(curl -s -X POST http://localhost:8080/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"carlos.pereira@ifrn.edu.br","senha":"ifrn@2026"}' | jq -r .token)

# 4) Carlos assume o chamado 5 (sem corpo)
curl -X PATCH http://localhost:8080/chamados/5/assumir \
  -H "Authorization: Bearer $TOKEN_CARLOS"
# 200; status EM_ATENDIMENTO; tecnicoId 4

# 5) Interação do técnico atribuído
curl -i -X POST http://localhost:8080/chamados/5/interacoes \
  -H "Authorization: Bearer $TOKEN_CARLOS" \
  -H 'Content-Type: application/json' \
  -d '{"texto":"Verifiquei a fila no servidor; vou reiniciar o spooler."}'
# 201 Created

# 6) Carlos resolve informando a solução
curl -X PATCH http://localhost:8080/chamados/5/resolver \
  -H "Authorization: Bearer $TOKEN_CARLOS" \
  -H 'Content-Type: application/json' \
  -d '{"solucao":"Spooler reiniciado e driver atualizado. Impressão de teste validada com o setor."}'
# 200; status RESOLVIDO; dataFechamento preenchida

# 7) Acesso negado por dono: Maria tentando ver o chamado 2 (de Fernanda)
curl -i -H "Authorization: Bearer $TOKEN_MARIA" http://localhost:8080/chamados/2
# 403 com JSON padronizado

# 8) Sem token
curl -i http://localhost:8080/chamados
# 401 com JSON padronizado
```

Exemplo de resposta da abertura (relacionamentos achatados):

```json
{
  "id": 5,
  "titulo": "Impressora do setor financeiro não imprime",
  "descricao": "A fila de impressão trava e o equipamento fica com o led piscando.",
  "local": "Setor Financeiro - Bloco Administrativo",
  "prioridade": "MEDIA",
  "status": "ABERTO",
  "dataAbertura": "2026-12-10T09:20:11.435209",
  "dataFechamento": null,
  "solucao": null,
  "solicitanteId": 1,
  "solicitanteNome": "Maria Silva de Souza",
  "solicitanteEmail": "maria.silva@ifrn.edu.br",
  "tecnicoId": null,
  "tecnicoNome": null,
  "categoriaId": 2,
  "categoriaNome": "Equipamentos de Informática",
  "setorId": 1,
  "setorNome": "Coordenação de Tecnologia da Informação e Comunicação",
  "setorSigla": "COTIC",
  "interacoes": []
}
```

### Casos de erro úteis para a demonstração

| Cenário | Requisição | Resultado |
| --- | --- | --- |
| Sem token | `GET /chamados` | 401 |
| Token inválido | `GET /chamados` com `Bearer abc` | 401 |
| Solicitante vendo chamado de outro | Maria em `GET /chamados/2` | 403 |
| Técnico de outro setor assumindo | José (MANUT) em `PATCH /chamados/1/assumir` | 409 |
| Solicitante abrindo chamado | OK; técnico/admin recebe 403 | 403 |
| E-mail duplicado no cadastro | `POST /auth/registrar` | 409 |
| Solução vazia | `PATCH /chamados/{id}/resolver` | 400 |

Há duas coleções prontas no repositório:

- **`requisicoes.http`** — VS Code (REST Client) ou IntelliJ HTTP Client, com login e variáveis de token;
- **`postman/Sistema-de-Chamados-IFRN.postman_collection.json`** — Postman/Insomnia, com pastas para auth, cadastros, fluxo completo e casos de 401/403/409.

---

## Dados iniciais

Criados por migrations (não por código):

**Setores:** `1` COTIC · `2` MANUT · `3` BIB

**Categorias:** `1` Rede e Wi-Fi (COTIC) · `2` Equipamentos de Informática (COTIC) · `3` Sistemas Institucionais (COTIC) · `4` Projetores e Equipamentos de Sala (MANUT) · `5` Elétrica, Hidráulica e Climatização (MANUT) · `6` Acervo e Empréstimos (BIB)

**Usuários:** `1` Maria, `2` João Pedro, `3` Fernanda — `SOLICITANTE` · `4` Carlos e `5` Ana Beatriz — `TECNICO`/COTIC · `6` José Ribamar — `TECNICO`/MANUT · `7` Patrícia — `TECNICO`/BIB · `8` Administrador — `ADMIN`

**Chamados** (um para cada status, permitindo testar as regras sem criar nada):

| id | título | categoria | solicitante | técnico | status |
| --- | --- | --- | --- | --- | --- |
| 1 | Wi-Fi do Laboratório de Informática 2 fora do ar | 1 (COTIC) | 1 | — | `ABERTO` |
| 2 | Projetor da Sala 12 não liga | 4 (MANUT) | 3 | 6 | `EM_ATENDIMENTO` |
| 3 | SUAP indisponível para lançamento de notas | 3 (COTIC) | 1 | 4 | `RESOLVIDO` |
| 4 | Troca de lâmpadas queimadas na Biblioteca | 5 (MANUT) | 2 | — | `CANCELADO` |

---

## Flyway: migrations, checksum e por que não usar `ddl-auto=update`

O esquema é versionado em `src/main/resources/db/migration`:

```
V1__criar_tabelas.sql                 # tabelas, PKs, FKs, uniques, checks e índices
V2__inserir_dados_iniciais.sql        # 3 setores, 6 categorias, 7 usuários
V3__inserir_chamados_de_exemplo.sql   # 4 chamados (um por status) + interações
V4__adicionar_senha_e_perfil_admin.sql# senha BCrypt, ativo e tipo ADMIN
V5__inserir_usuario_admin.sql         # usuário ADMIN do seed
```

`spring.jpa.hibernate.ddl-auto=validate`: o Hibernate **não cria nem altera** tabelas, só confere se o mapeamento das entidades bate com o esquema criado pelo Flyway. Se alguém alterar uma entidade e esquecer a migration, a aplicação **não sobe** — o erro aparece na inicialização, não no meio de uma requisição em produção.

### Como o Flyway registra as versões

Na primeira execução o Flyway cria a tabela **`flyway_schema_history`**, com uma linha por migration aplicada:

```sql
select installed_rank, version, description, type, checksum, success, installed_on, execution_time
from flyway_schema_history order by installed_rank;
```

| installed_rank | version | description | checksum | success |
| --- | --- | --- | --- | --- |
| 1 | 1 | criar tabelas | 12874… | true |
| 2 | 2 | inserir dados iniciais | 90312… | true |
| 3 | 3 | inserir chamados de exemplo | 55127… | true |
| 4 | 4 | adicionar senha e perfil admin | 77123… | true |
| 5 | 5 | inserir usuario admin | 44018… | true |

Ao subir, o Flyway compara as migrations do classpath com o histórico: aplica apenas as pendentes, em ordem de versão, cada uma em transação. No PostgreSQL, se uma falhar no meio, o rollback desfaz tudo e a migration não é marcada como aplicada.

### O que acontece se o checksum de uma migration aplicada mudar

O `checksum` é um hash do conteúdo do arquivo. Se uma migration **já aplicada** for editada, o hash calculado não bate com o gravado e o Flyway **falha a validação antes de migrar**:

```
Migration checksum mismatch for migration version 1
-> Applied to database : 1287463291
-> Resolved locally    : 1287499812
```

A aplicação não sobe. Isso é proposital: garante que todos os ambientes passaram exatamente pelo mesmo histórico. A correção **não** é editar a migration antiga: escreve-se uma nova (`V6__...sql`). Em desenvolvimento, sem dados valiosos, pode-se apagar o schema/volume e deixar o Flyway recriar tudo; `flyway repair` realinha os checksums do histórico, mas não desfaz mudanças já executadas.

### Por que `ddl-auto=update` não é usado em produção

| Problema do `update` | Consequência |
| --- | --- |
| Não é versionado nem revisável | Ninguém sabe o que mudou no esquema; não há código para revisar |
| Nunca destrói nada | Renomear coluna vira “criar nova + abandonar antiga”, com dados duplicados/perdidos |
| Depende do estado anterior | Dois ambientes podem terminar com esquemas diferentes |
| Não insere dados | Seeds e correções ficariam fora do controle de versão |
| Sem rollback | Não existe “voltar para a versão 3” |
| Risco em runtime | `ALTER TABLE` automático durante o tráfego pode travar tabelas grandes |

Com migrations o esquema é **código**: versionado, revisado, reproduzível do zero e auditável pelo `flyway_schema_history`.

---

## Testes

```bash
mvn test
```

A suíte cobre:

- regras 1 a 7 do chamado (abertura, assumir, resolver, cancelar, interações, transições);
- regra 8 e unicidades;
- recorte de visibilidade por perfil (solicitante vê os próprios; técnico vê o setor; admin vê tudo);
- controle de acesso por dono (403);
- cadeia real do Spring Security com filtros habilitados (401 sem token/inválido, 403 por URL e por `@PreAuthorize`);
- DTOs/mapeamentos MapStruct, incluindo campos achatados, listas e `@MappingTarget`;
- validação de entrada, envelope de paginação e formato de erro;
- autenticação/login e emissão/validação do JWT (subject, perfil, segredo mínimo, expiração).

---

## Decisões de projeto

- **JWT em vez de sessão**: a API é stateless, adequada a clientes REST e ao `docker compose up` sem estado no servidor.
- **Usuário recarregado a cada requisição**: desativar um técnico invalida o token imediatamente, sem lista de revogação.
- **Perfil no token, autoridade no banco**: o claim `perfil` documenta o token, mas as authorities são recalculadas da entidade; um token antigo não mantém um perfil revogado.
- **Dono do recurso no service**: nenhum id de autor vindo do cliente é aceito; isso elimina spoofing trivial.
- **MapStruct**: mapeamento explícito e verificado em compilação, sem reflection em runtime; a senha nunca é mapeada para resposta.
- **PostgreSQL + Flyway + volume nomeado**: `docker compose down` preserva os dados; `down -v` recria o ambiente do zero para a entrevista.
- **Healthcheck do banco + `depends_on: condition: service_healthy`**: evita a API subir antes do PostgreSQL aceitar conexões.
- **Build multi-stage**: Maven/JDK só no estágio de build; a imagem final usa apenas JRE 21 e roda como usuário não-root.
