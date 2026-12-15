# Sistema de Chamados de Suporte do IFRN — API REST (v2)

> Projeto da disciplina **Desenvolvimento de Sistemas Corporativos** (TADS — IFRN Campus Pau dos Ferros, 2026.2).
> API REST em **Java 21 + Spring Boot 4 + Spring Data JPA + PostgreSQL**, com **DTOs/MapStruct**, **Spring Security + JWT**, esquema versionado por **Flyway**, entrega em **Docker** e script de demonstração ponta a ponta.

Quando um projetor para de funcionar ou o Wi-Fi do laboratório cai, o solicitante avisa o setor responsável por WhatsApp, e-mail ou pessoalmente — sem registro, prioridade ou histórico. Esta API centraliza esses pedidos: o solicitante abre um chamado informando o problema, o local e a categoria; o chamado vai para o setor responsável pela categoria (por exemplo, COTIC para TI ou Manutenção para infraestrutura); um técnico do setor assume, registra o andamento e encerra com a solução; um administrador mantém setores, categorias e usuários. O solicitante acompanha tudo pelo histórico e pode cancelar o chamado enquanto ainda está aberto.

A **versão 2** acrescenta à versão 1:

- **DTOs em toda a borda da API** (nenhuma entidade JPA é recebida ou devolvida por controller), com **MapStruct** gerando os mappers em tempo de compilação;
- **Spring Security com JWT**: login, senha BCrypt, perfis `ADMIN`, `SOLICITANTE` e `TECNICO`, autorização por URL, por método (`@PreAuthorize`) e por dono/setor do recurso;
- **Usuário ADMIN** criado por seed, com credenciais documentadas abaixo;
- **Script Python de demonstração** que executa o caminho feliz completo (41 ações) e gera um relatório HTML didático.

---

## Sumário

- [Visão geral e funcionalidades](#visão-geral-e-funcionalidades)
- [Stack tecnológica](#stack-tecnológica)
- [Como executar](#como-executar)
- [Credenciais de demonstração](#credenciais-de-demonstração)
- [Autenticação e autorização](#autenticação-e-autorização)
- [Arquitetura em camadas e decisões](#arquitetura-em-camadas-e-decisões)
- [DTOs e MapStruct](#dtos-e-mapstruct)
- [Modelo de dados](#modelo-de-dados)
- [Ciclo de vida e regras de negócio](#ciclo-de-vida-e-regras-de-negócio)
- [Endpoints](#endpoints)
- [Paginação e filtros](#paginação-e-filtros)
- [Formato padronizado de erro](#formato-padronizado-de-erro)
- [Fluxo completo de exemplo](#fluxo-completo-de-exemplo)
- [Dados iniciais](#dados-iniciais)
- [Flyway: migrations, checksum e por que não usar `ddl-auto=update`](#flyway-migrations-checksum-e-por-que-não-usar-ddl-autoupdate)
- [Testes](#testes)
- [Script de demonstração e relatório HTML](#script-de-demonstração-e-relatório-html)
- [Coleções de requisições](#coleções-de-requisições)
- [Decisões de projeto e pontos de atenção](#decisões-de-projeto-e-pontos-de-atenção)

---

## Visão geral e funcionalidades

- **Cadastros**: setores, categorias (vinculadas a um setor), usuários com perfis `ADMIN`, `SOLICITANTE` e `TECNICO`, com senha BCrypt e controle de usuário ativo/inativo.
- **Chamados**: abertura, consulta paginada com filtros, detalhamento com histórico de interações, atribuição a técnico, registro de andamento, resolução com solução e cancelamento pelo solicitante.
- **Regras de negócio 1 a 8** centralizadas na camada de `service` (ver seção específica).
- **Segurança**: autenticação stateless com JWT, endpoints públicos restritos, autorização por perfil, por URL, por `@PreAuthorize`, por setor e por dono do recurso.
- **Persistência**: PostgreSQL com esquema criado e versionado por migrations Flyway; Hibernate apenas valida o esquema (`ddl-auto=validate`).
- **Validação e erros**: Bean Validation nos DTOs e `@RestControllerAdvice` devolvendo JSON padronizado com `timestamp`, `status`, `mensagem`, `caminho` e detalhes por campo.
- **Paginação e filtros** em todas as listagens, com `Pageable` (padrão 10, máximo 50).
- **Operação**: `docker compose up --build -d` sobe a API e o PostgreSQL sem passo manual, com healthcheck, volume nomeado e migrations automáticas.
- **Demonstração**: script Python executa 41 ações de caminho feliz contra a API e gera um relatório HTML.

---

## Stack tecnológica

| Camada / finalidade | Tecnologia |
| --- | --- |
| Linguagem | Java 21 (records, `switch` expressions, text blocks) |
| Framework web | Spring Boot 4.1.2 (Spring Framework 7, Spring MVC, Tomcat 11 embutido) |
| Persistência | Spring Data JPA + Hibernate ORM 7 |
| Banco de dados | PostgreSQL 17 (`postgres:17-alpine` no Docker Compose) |
| Migrations | Flyway (`spring-boot-starter-flyway` + `flyway-database-postgresql`) |
| Segurança | Spring Security 7 + JWT (JJWT 0.12.6) + BCrypt |
| DTOs / mapeamento | MapStruct 1.6.3 (implementações geradas em tempo de compilação) + records |
| Validação | Jakarta Bean Validation |
| Build | Maven 3.9 (`maven-compiler-plugin` + `spring-boot-maven-plugin`) |
| Boilerplate | Lombok (somente nas entidades) |
| Testes | JUnit Jupiter, Mockito, AssertJ, MockMvc, Spring Security Test |
| Container | Dockerfile multi-stage (build com Maven/JDK 21; runtime JRE 21 non-root) + Docker Compose |
| Demonstração | Python 3 (somente biblioteca padrão) |
| Coleções de requisição | Postman Collection v2.1 (44 requisições) e arquivo `.http` |

---

## Como executar

### Com Docker (recomendado — não exige nada além do Docker)

```bash
git clone https://github.com/FabricioS2/sistema-chamados.git
cd sistema-chamados
docker compose up --build -d
```

A API responde em **http://localhost:8080** e o PostgreSQL em `localhost:5432`. Não há passo manual:

1. o compose sobe o PostgreSQL e aguarda o `healthcheck` (`pg_isready`);
2. a API inicia somente quando o banco está saudável (`depends_on: condition: service_healthy`);
3. o Flyway aplica as migrations `V1` a `V5` (esquema + dados iniciais + ADMIN);
4. o Hibernate apenas valida o esquema (`spring.jpa.hibernate.ddl-auto=validate`).

Comandos úteis:

```bash
docker compose ps                 # status dos containers
docker compose logs api --tail=50 # logs da API
docker compose down               # para os containers, mantém o volume de dados
docker compose down -v            # para e apaga o volume (recria o seed na próxima subida)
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

> O `JWT_SECRET` não tem valor fixo no `application.properties`: a aplicação lê a variável de ambiente e falha na inicialização se o segredo tiver menos de 32 bytes. O valor padrão existe apenas no `docker-compose.yml`/`.env.example` para demonstração acadêmica.

### Sem Docker (Java 21 + Maven + PostgreSQL local)

É necessário ter um PostgreSQL com o banco criado; as migrations são aplicadas pelo Flyway na inicialização.

```bash
export DB_URL=jdbc:postgresql://localhost:5432/chamados
export DB_USERNAME=chamados
export DB_PASSWORD=sua-senha          # obrigatória
export JWT_SECRET=uma-chave-com-pelo-menos-32-bytes
export JWT_EXPIRATION=3600000         # opcional

mvn spring-boot:run
mvn test                              # 112 testes, não precisam de banco
```

### Demonstração ponta a ponta

Com a API no ar:

```bash
python3 scripts/demo_caminho_feliz.py
```

O script aguarda a API ficar pronta, executa as 41 ações do caminho feliz e gera `demo_caminho_feliz.html`. Opções:

```bash
python3 scripts/demo_caminho_feliz.py --base-url http://localhost:8080
python3 scripts/demo_caminho_feliz.py --html /tmp/relatorio.html
python3 scripts/demo_caminho_feliz.py --cor nunca
```

> O script cria dados reais no banco (um usuário SOLICITANTE, um técnico temporário, um setor/categoria temporários que são excluídos e dois chamados). Para voltar ao seed limpo use `docker compose down -v` e suba novamente.

---

## Credenciais de demonstração

Criadas por migration (`V5__inserir_usuario_admin.sql` e senha inicial dos usuários da `V2`):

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

As senhas são hashes **BCrypt**; a senha em texto puro existe apenas nesta documentação. Usuários criados em runtime pelo cadastro público (`POST /auth/registrar`) recebem perfil `SOLICITANTE`. O ADMIN cadastra técnicos em `POST /usuarios` e os desativa em `PATCH /usuarios/{id}/desativar`.

---

## Autenticação e autorização

### Endpoints públicos e token Bearer

Apenas `POST /auth/registrar` (cria **sempre** um `SOLICITANTE`) e `POST /auth/login` são públicos. A rota interna `/error` também é liberada para o dispatch de erros. **Todos os demais endpoints exigem:**

```http
Authorization: Bearer <token>
```

Sem token ou com token inválido/expirado/usuário desativado, a resposta é **401** com JSON padronizado. Autenticado sem permissão de perfil, setor ou recurso de outro usuário → **403** (ou **409** quando a violação é tratada como regra de negócio no service, como técnico de outro setor).

### Registrar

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

Retorna `201 Created`, o usuário criado sem senha e `Location: /usuarios/{id}`. E-mail já existente retorna `409`.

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

O token JWT é assinado com HS256 usando `JWT_SECRET` e contém `sub` (e-mail), `perfil`, `nome`, `iat` e `exp`. A API é stateless (`SessionCreationPolicy.STATELESS`, CSRF desabilitado); o `JwtAuthenticationFilter` valida o Bearer a cada requisição, recarrega o usuário do banco e popula o `SecurityContext`. O claim `perfil` documenta o token, mas as authorities (`ROLE_ADMIN`, `ROLE_SOLICITANTE`, `ROLE_TECNICO`) são recalculadas da entidade.

### Usar o token

```bash
TOKEN=$(curl -s -X POST http://localhost:8080/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"maria.silva@ifrn.edu.br","senha":"ifrn@2026"}' | jq -r .token)

curl -H "Authorization: Bearer $TOKEN" http://localhost:8080/chamados
```

### Perfis e permissões

| Perfil | Pode fazer |
| --- | --- |
| **ADMIN** | CRUD de setores e categorias; cadastrar, editar, listar e desativar usuários/técnicos; listar e consultar todos os chamados |
| **SOLICITANTE** | Abrir chamado; listar/consultar apenas os próprios chamados; cancelar o próprio chamado enquanto `ABERTO`; registrar interação nos próprios chamados |
| **TECNICO** | Listar/consultar chamados do seu setor; assumir chamado `ABERTO` do seu setor; registrar interação; resolver chamado atribuído a ele |
| **Autenticado (qualquer perfil)** | Consultar setores e categorias; consultar os próprios chamados em `/usuarios/{id}/chamados` |

A autorização é aplicada em três níveis:

1. **Por URL** no `SecurityFilterChain` (`SecurityConfig`): `POST/PUT/DELETE` em `/setores/**` e `/categorias/**` exigem `ADMIN`; `/usuarios/**` exige `ADMIN`, exceto `GET /usuarios/*/chamados` que exige autenticação; demais rotas exigem autenticação;
2. **Por método** com `@EnableMethodSecurity` e `@PreAuthorize` nos controllers de chamados e usuários;
3. **Por posse/setor/visibilidade** nos services: `UsuarioAutenticadoService` obtém o e-mail do `SecurityContext` e recarrega o usuário do banco; `ChamadoService` valida dono, setor e visibilidade, e força o filtro de segurança nas listagens.

Ao desativar um técnico (`PATCH /usuarios/{id}/desativar`), ele passa a `ativo=false`: o login retorna 401 e tokens já emitidos deixam de autenticar imediatamente, porque o filtro recarrega o usuário e verifica `isEnabled()` em cada requisição.

---

## Arquitetura em camadas e decisões

```text
src/main/java/br/edu/ifrn/chamados/
├── SistemaChamadosApplication.java
├── controller/    # 6 controllers: Auth, ApiIndex, Setor, Categoria, Usuario, Chamado
├── service/       # AuthService, UsuarioAutenticadoService, UsuarioService,
│                  # SetorService, CategoriaService, ChamadoService
├── repository/    # 5 interfaces JpaRepository com métodos derivados e @Query
├── model/         # entidades JPA e enums (Prioridade, StatusChamado, TipoUsuario)
├── dto/           # records de entrada, saída, filtro e página (PageResponse)
├── mapper/        # 5 interfaces MapStruct (Setor, Categoria, Usuario, Chamado, Interacao)
├── security/      # SecurityConfig, JwtService, JwtAuthenticationFilter,
│                  # UsuarioDetailsService, RestAuthenticationEntryPoint, RestAccessDeniedHandler
└── exception/     # exceções próprias, ErroResponse e GlobalExceptionHandler
```

**Decisões aplicadas:**

- **Controller sem regra de negócio**: apenas recebe a requisição, valida o DTO com `@Valid`, chama o service e devolve DTO/`ResponseEntity`/`Location`. `@PreAuthorize` é usado como barreira de autorização.
- **Service concentra regras e transações**: regras 1 a 8, posse, setor, visibilidade e exceções próprias (`RegraNegocioException` 409, `RecursoNaoEncontradoException` 404, `DadosInvalidosException` 400, `AcessoNegadoException` 403). Escritas usam `@Transactional`; leituras usam `readOnly = true`.
- **Injeção de dependência por construtor** em todos os beans, sem `@Autowired` em atributo.
- **Repository estende `JpaRepository`**, com métodos derivados e `@Query` JPQL para filtros combináveis, joins explícitos e parâmetros opcionais.
- **`open-in-view=false`**: a conversão entidade → DTO ocorre dentro da transação do service, evitando consultas LAZY inesperadas na serialização.
- **DTOs + MapStruct** em toda a borda: nenhuma entidade JPA atravessa o controller; senha nunca é mapeada para resposta.
- **JWT/BCrypt stateless**: sem sessão HTTP; segredo e expiração vêm do ambiente; chave mínima de 32 bytes.
- **Flyway + `ddl-auto=validate`**: o esquema é versionado em `src/main/resources/db/migration`; o Hibernate não cria nem altera tabelas.
- **Docker multi-stage**: estágio de build com Maven/JDK 21 e cache de dependências; estágio final com JRE 21 non-root, `JAVA_OPTS` de memória/timezone `America/Fortaleza`.
- **UUID não utilizado**: o projeto usa ids `Long` com `GenerationType.IDENTITY` e sequences reposicionadas nas migrations de seed.

### Tratamento de exceções

- `GlobalExceptionHandler` (`@RestControllerAdvice`) trata exceções de controllers/services e Bean Validation, devolvendo `ErroResponse` com `timestamp`, `status`, `mensagem`, `caminho` e, em validação, `erros` com `campo`/`mensagem`.
- Erros no filtro JWT (sem token, token inválido/expirado) e acessos negados de segurança são tratados por `RestAuthenticationEntryPoint` (401) e `RestAccessDeniedHandler` (403), também devolvendo JSON padronizado.
- `DataIntegrityViolationException` (e-mail/sigla duplicados em corrida ou violação de FK) retorna 409 como fallback.

---

## DTOs e MapStruct

Todos os controllers recebem `*Request` e devolvem `*Response`/`PageResponse` (records com Bean Validation na entrada). As conversões ficam em 5 mappers MapStruct com `@Mapper(componentModel = "spring")`, injetados por construtor nos services:

| Mapper | Conversões principais |
| --- | --- |
| `SetorMapper` | `toResponse`, `toResponseList`, `toEntity`, `updateEntity(@MappingTarget)` |
| `CategoriaMapper` | setor achatado em `setorId`/`setorNome`/`setorSigla`; lista; `@MappingTarget` |
| `UsuarioMapper` | setor achatado; senha sempre ignorada; lista; `toEntity` para cadastro público e administrativo; `toLoginResponse`; `@MappingTarget` |
| `ChamadoMapper` | solicitante, técnico, categoria e setor achatados; lista; `toResponseComInteracoes`; `toEntity` ignorando id/status/datas/solução/relacionamentos |
| `InteracaoMapper` | autor achatado em `autorId`/`autorNome`/`autorTipo`; lista; `toEntity` |

Requisitos atendidos no conjunto do projeto:

- **Conversão de listas** (`toResponseList`), usada no histórico de interações do detalhe do chamado;
- **Relacionamento achatado**: `categoria.nome → categoriaNome`, `solicitante.nome → solicitanteNome`, `autor.nome → autorNome` etc.;
- **Campos que o cliente não define ignorados**: `id`, `senha`, `ativo`, `status`, `dataAbertura`, `dataFechamento`, `solucao` e relacionamentos;
- **Atualização parcial** nos `PUT` de setor, categoria e usuário com `@MappingTarget`;
- **Senha nunca aparece em resposta**: não existe campo `senha` em `UsuarioResponse`, o mapper não mapeia e `Usuario.senha` tem `@JsonIgnore`.

As implementações são geradas em `target/generated-sources/annotations/br/edu/ifrn/chamados/mapper/*MapperImpl.java` durante o build e viram beans Spring.

---

## Modelo de dados

| Entidade | Atributos | Relacionamentos |
| --- | --- | --- |
| `Setor` | id, nome, **sigla (única)** | várias categorias e vários técnicos |
| `Categoria` | id, nome, descrição | pertence a um setor |
| `Usuario` | id, nome, **email (único, login)**, **senha (BCrypt)**, matrícula, tipo (`ADMIN`/`SOLICITANTE`/`TECNICO`), **ativo** | técnico pertence a um setor |
| `Chamado` | id, título, descrição, local, prioridade, status, dataAbertura, dataFechamento, solução | solicitante, categoria, técnico opcional e várias interações |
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
```

- Relacionamentos `@ManyToOne(fetch = LAZY)` e `@OneToMany(mappedBy = ..., fetch = LAZY)`; `Chamado.interacoes` usa `@OrderBy("dataHora ASC")`.
- Enums com `@Enumerated(EnumType.STRING)`: prioridade `BAIXA`/`MEDIA`/`ALTA`, status `ABERTO`/`EM_ATENDIMENTO`/`RESOLVIDO`/`CANCELADO`, tipo `ADMIN`/`SOLICITANTE`/`TECNICO`.
- O setor responsável pelo chamado é derivado de `chamado.categoria.setor` (`Chamado.getSetorResponsavel()`); não existe coluna `setor_id` em `chamados`.
- `Usuario` implementa `UserDetails` (`ROLE_<tipo>`, `isEnabled()` = `ativo`, username = email, password = hash).

---

## Ciclo de vida e regras de negócio

```text
ABERTO ──assumir──► EM_ATENDIMENTO ──resolver──► RESOLVIDO
   │
   └──cancelar───► CANCELADO
```

A máquina de estados está em `StatusChamado.permiteTransicaoPara(...)`/`isEncerrado()` e é aplicada por `ChamadoService.exigirTransicao(...)`. Nenhuma outra transição é permitida.

| # | Regra | Implementação | HTTP se violar |
| --- | --- | --- | --- |
| 1 | Chamado nasce `ABERTO`, `dataAbertura` do sistema e prioridade `MEDIA` quando omitida | `ChamadoService.abrir` | — |
| 2 | Apenas `SOLICITANTE` abre chamado | `ChamadoService.abrir` + `@PreAuthorize("hasRole('SOLICITANTE')")` | 403 / 409 |
| 3 | Técnico só assume chamado `ABERTO` de categoria do seu setor; vira `EM_ATENDIMENTO` | `ChamadoService.assumir` | 409 |
| 4 | Só o técnico atribuído resolve, com solução obrigatória; preenche `dataFechamento` | `ChamadoService.resolver` + `@NotBlank` no DTO + validação no service | 409 / 400 |
| 5 | Só o próprio solicitante cancela enquanto `ABERTO` | `ChamadoService.cancelar` | 409 |
| 6 | `RESOLVIDO`/`CANCELADO` não aceitam alterações nem interações | `StatusChamado.isEncerrado`, `exigirTransicao`, `registrarInteracao` | 409 |
| 7 | Só solicitante e técnico atribuído registram interações | `ChamadoService.registrarInteracao` | 409 |
| 8 | Não excluir setor ou categoria com chamados vinculados | `SetorService.excluir` / `CategoriaService.excluir` | 409 |

Observações:

- `SetorService.excluir` também bloqueia setor com categorias ou técnicos vinculados (proteção das FKs);
- o autor de cada ação vem do JWT via `UsuarioAutenticadoService`; não há `solicitanteId`, `tecnicoId` ou `autorId` no corpo;
- ao assumir, `tecnico` é atribuído ao chamado; ao resolver, somente esse técnico (e do setor da categoria) pode concluir;
- não há endpoint para editar chamado nem `DELETE /usuarios` (histórico preservado; técnicos são desativados).

---

## Endpoints

### Autenticação — `/auth` (públicos)

| Método e rota | O que faz | Sucesso |
| --- | --- | --- |
| `POST /auth/registrar` | cadastra um SOLICITANTE | 201 + `Location` |
| `POST /auth/login` | autentica e devolve o JWT | 200 |

### Índice

| Método e rota | O que faz | Perfil | Sucesso |
| --- | --- | --- | --- |
| `GET /` | índice com descrição e rotas da API | autenticado | 200 |

### Setores — `/setores`

| Método e rota | O que faz | Perfil | Sucesso |
| --- | --- | --- | --- |
| `POST /setores` | cria setor | ADMIN | 201 + `Location` |
| `GET /setores` | lista paginada (filtro `nome`) | autenticado | 200 |
| `GET /setores/{id}` | detalha | autenticado | 200 |
| `PUT /setores/{id}` | atualiza | ADMIN | 200 |
| `DELETE /setores/{id}` | exclui (regra 8) | ADMIN | 204 |
| `GET /setores/{id}/categorias` | categorias do setor, paginadas | autenticado | 200 |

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
| `POST /usuarios` | cadastra usuário/técnico (senha obrigatória; e-mail duplicado = 409) | ADMIN | 201 + `Location` |
| `GET /usuarios` | lista paginada (`nome`, `tipo`, `setorId`) | ADMIN | 200 |
| `GET /usuarios/{id}` | detalha | ADMIN | 200 |
| `PUT /usuarios/{id}` | atualiza (senha nula preserva a atual) | ADMIN | 200 |
| `PATCH /usuarios/{id}/desativar` | desativa técnico (`ativo=false`) | ADMIN | 200 |
| `GET /usuarios/{id}/chamados` | chamados abertos pelo solicitante ou atribuídos ao técnico (filtro `status`) | dono ou ADMIN | 200 |

### Chamados — `/chamados`

| Método e rota | O que faz | Perfil | Sucesso |
| --- | --- | --- | --- |
| `POST /chamados` | abre chamado (solicitante vem do JWT) | SOLICITANTE | 201 + `Location` |
| `GET /chamados` | lista paginada com filtros e recorte por perfil | autenticado | 200 |
| `GET /chamados/{id}` | detalha com histórico de interações; valida dono/setor | dono, setor ou ADMIN | 200 |
| `PATCH /chamados/{id}/assumir` | técnico assume (sem corpo) | TECNICO | 200 |
| `PATCH /chamados/{id}/resolver` | técnico atribuído resolve (corpo `solucao`) | TECNICO | 200 |
| `PATCH /chamados/{id}/cancelar` | solicitante dono cancela (sem corpo) | SOLICITANTE | 200 |
| `POST /chamados/{id}/interacoes` | registra interação (corpo `texto`) | solicitante dono ou técnico atribuído | 201 + `Location` |

---

## Paginação e filtros

Toda listagem usa `Pageable`: `page` (inicia em 0), `size` (padrão **10**, máximo **50**) e `sort`.

```http
GET /chamados?status=ABERTO&setorId=1&prioridade=ALTA&page=0&size=10&sort=dataAbertura,desc
```

Envelope de resposta (`PageResponse`):

```json
{
  "content": [ { "id": 1, "titulo": "Wi-Fi do Laboratório...", "...": "..." } ],
  "page": 0,
  "size": 10,
  "totalElements": 1,
  "totalPages": 1
}
```

Filtros opcionais e combináveis (filtro não informado é ignorado):

| Listagem | Filtros |
| --- | --- |
| `GET /setores` | `nome` (contém, sem diferenciar maiúsculas) |
| `GET /categorias` | `nome`, `setorId` |
| `GET /usuarios` | `nome`, `tipo`, `setorId` |
| `GET /chamados` | `status`, `prioridade`, `setorId`, `categoriaId`, `solicitanteId`, `tecnicoId`, `dataInicio`, `dataFim` |
| `GET /usuarios/{id}/chamados` | `status` |

No `GET /chamados`, o recorte de segurança é aplicado no service: SOLICITANTE tem `solicitanteId` forçado para o próprio id; TECNICO tem `setorId` forçado para o seu setor; ADMIN usa os filtros como enviados. `dataInicio`/`dataFim` são datas `yyyy-MM-dd` convertidas para `00:00:00` e `23:59:59.999999`; o repositório usa flags booleanas `filtrarInicio`/`filtrarFim` e `left join` para preservar chamados sem técnico.

---

## Formato padronizado de erro

Todos os erros devolvem o mesmo JSON (`ErroResponse`), inclusive 401 e 403:

```json
{
  "timestamp": "2026-12-15T17:32:48.000",
  "status": 403,
  "mensagem": "Você só pode consultar os seus próprios chamados.",
  "caminho": "/chamados/2"
}
```

Erros de validação acrescentam `erros` por campo:

```json
{
  "timestamp": "2026-12-15T17:33:10.000",
  "status": 400,
  "mensagem": "Falha de validação: 1 campo(s) inválido(s) na requisição.",
  "caminho": "/setores",
  "erros": [
    { "campo": "nome", "mensagem": "O nome do setor é obrigatório." }
  ]
}
```

| Código | Quando |
| --- | --- |
| 400 | dado inválido: campo vazio, e-mail mal formatado, JSON malformado, enum/parâmetro inválido, solução vazia |
| 401 | sem token, token inválido/expirado, credenciais inválidas, usuário desativado |
| 403 | autenticado sem permissão de perfil ou tentando acessar recurso de outro usuário/setor |
| 404 | recurso ou rota inexistente |
| 405 | método HTTP não suportado |
| 409 | regra de negócio: transição inválida, técnico de outro setor, e-mail/sigla duplicados, exclusão com vínculos, usuário/setor/categoria em uso |
| 415 | `Content-Type` diferente de `application/json` |
| 500 | erro inesperado (logado no servidor, sem vazar detalhe interno) |

---

## Fluxo completo de exemplo

O fluxo abaixo cobre login → abrir chamado → técnico assume → interação → encerramento, além de 401/403. Requer `jq` (opcional; os ids também podem ser copiados manualmente).

```bash
# 1) Login da solicitante Maria (id 1)
TOKEN_MARIA=$(curl -s -X POST http://localhost:8080/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"maria.silva@ifrn.edu.br","senha":"ifrn@2026"}' | jq -r .token)

# 2) Maria abre um chamado na categoria 2 (Equipamentos de Informática / COTIC)
RESPOSTA=$(curl -s -X POST http://localhost:8080/chamados \
  -H "Authorization: Bearer $TOKEN_MARIA" \
  -H 'Content-Type: application/json' \
  -d '{
    "titulo": "Impressora do setor financeiro não imprime",
    "descricao": "A fila de impressão trava e o equipamento fica com o led piscando.",
    "local": "Setor Financeiro - Bloco Administrativo",
    "categoriaId": 2
  }')
CHAMADO_ID=$(echo "$RESPOSTA" | jq -r .id)
# 201 Created; status ABERTO; prioridade MEDIA; dataAbertura preenchida

# 3) Login do técnico Carlos (id 4, COTIC)
TOKEN_CARLOS=$(curl -s -X POST http://localhost:8080/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"carlos.pereira@ifrn.edu.br","senha":"ifrn@2026"}' | jq -r .token)

# 4) Carlos assume o chamado (sem corpo)
curl -X PATCH "http://localhost:8080/chamados/$CHAMADO_ID/assumir" \
  -H "Authorization: Bearer $TOKEN_CARLOS"
# 200; status EM_ATENDIMENTO; tecnicoId 4

# 5) Interação do técnico atribuído
curl -i -X POST "http://localhost:8080/chamados/$CHAMADO_ID/interacoes" \
  -H "Authorization: Bearer $TOKEN_CARLOS" \
  -H 'Content-Type: application/json' \
  -d '{"texto":"Verifiquei a fila no servidor; vou reiniciar o spooler."}'
# 201 Created

# 6) Carlos resolve informando a solução
curl -X PATCH "http://localhost:8080/chamados/$CHAMADO_ID/resolver" \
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

### Casos de erro úteis para a demonstração

| Cenário | Requisição | Resultado |
| --- | --- | --- |
| Sem token | `GET /chamados` | 401 |
| Token inválido | `GET /chamados` com `Bearer abc` | 401 |
| Solicitante vendo chamado de outro | Maria em `GET /chamados/2` | 403 |
| Técnico de outro setor assumindo | José (MANUT) em `PATCH /chamados/1/assumir` | 409 |
| Técnico/admin abrindo chamado | `POST /chamados` com perfil errado | 403 |
| E-mail duplicado no cadastro | `POST /auth/registrar` | 409 |
| Solução vazia | `PATCH /chamados/{id}/resolver` | 400 |
| Chamado já encerrado | assumir/cancelar/interagir | 409 |

Há duas coleções prontas no repositório: `requisicoes.http` e `postman/Sistema-de-Chamados-IFRN.postman_collection.json` (detalhes na seção de coleções).

---

## Dados iniciais

Criados por migrations (não por código Java):

- **Setores:** `1` COTIC · `2` MANUT · `3` BIB
- **Categorias:** `1` Rede e Wi-Fi (COTIC) · `2` Equipamentos de Informática (COTIC) · `3` Sistemas Institucionais (COTIC) · `4` Projetores e Equipamentos de Sala (MANUT) · `5` Elétrica, Hidráulica e Climatização (MANUT) · `6` Acervo e Empréstimos (BIB)
- **Usuários:** `1` Maria, `2` João Pedro, `3` Fernanda (`SOLICITANTE`) · `4` Carlos e `5` Ana Beatriz (`TECNICO`/COTIC) · `6` José Ribamar (`TECNICO`/MANUT) · `7` Patrícia (`TECNICO`/BIB) · `8` Administrador (`ADMIN`, `admin@ifrn.edu.br`)
- **Chamados:** `1` ABERTO, `2` EM_ATENDIMENTO, `3` RESOLVIDO, `4` CANCELADO (um para cada status, com 7 interações de exemplo)

As sequences de `setores`, `categorias`, `usuarios`, `chamados` e `interacoes` são reposicionadas com `setval` nas migrations de seed para que os próximos inserts da API não colidam com os ids fixos.

---

## Flyway: migrations, checksum e por que não usar `ddl-auto=update`

O esquema é versionado em `src/main/resources/db/migration`:

```text
V1__criar_tabelas.sql                  # tabelas, PKs, FKs, uniques, checks e índices
V2__inserir_dados_iniciais.sql         # 3 setores, 6 categorias, 7 usuários
V3__inserir_chamados_de_exemplo.sql    # 4 chamados (um por status) + interações
V4__adicionar_senha_e_perfil_admin.sql # senha BCrypt, ativo, tipo ADMIN e índice
V5__inserir_usuario_admin.sql          # usuário ADMIN do seed
```

`spring.jpa.hibernate.ddl-auto=validate`: o Hibernate **não cria nem altera** tabelas, só confere se o mapeamento das entidades bate com o esquema criado pelo Flyway. Se alguém alterar uma entidade e esquecer a migration, a aplicação **não sobe** — o erro aparece na inicialização.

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

Ao subir, o Flyway compara as migrations do classpath com o histórico, aplica apenas as pendentes em ordem de versão (cada uma em transação) e valida os checksums (`validate-on-migrate=true`).

### O que acontece se o checksum de uma migration aplicada mudar

O `checksum` é um hash do conteúdo do arquivo. Se uma migration **já aplicada** for editada, o hash calculado não bate com o gravado e o Flyway **falha a validação antes de migrar**:

```text
Migration checksum mismatch for migration version 1
-> Applied to database : 1287463291
-> Resolved locally    : 1287499812
```

A aplicação não sobe. A correção **não** é editar a migration antiga: escreve-se uma nova (`V6__...sql`). Em desenvolvimento, sem dados valiosos, pode-se apagar o schema/volume (`docker compose down -v`) e deixar o Flyway recriar tudo; `flyway repair` realinha os checksums do histórico, mas não desfaz mudanças já executadas.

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

**112 testes** em 11 classes, sem necessidade de banco de dados (mocks e slices). A suíte cobre:

- regras 1 a 7 do chamado (abertura, assumir, resolver, cancelar, interações, transições);
- validação da solução obrigatória também na camada de service;
- regra 8 e unicidades;
- recorte de visibilidade por perfil (solicitante vê os próprios; técnico vê o setor; admin vê tudo);
- controle de acesso por dono (403);
- cadeia real do Spring Security com filtros habilitados (`SecurityWebTest`: 401 sem token/inválido, 403 por URL e por `@PreAuthorize`, rotas públicas restritas);
- DTOs/mapeamentos MapStruct, incluindo campos achatados, listas e `@MappingTarget`;
- validação de entrada, envelope de paginação e formato de erro;
- autenticação/login e emissão/validação do JWT (subject, perfil, segredo mínimo, expiração).

**Limitação:** não há testes de integração completos contra PostgreSQL real/Testcontainers; as consultas JPQL e as migrations são exercitadas pelo Docker Compose e pelo script de demonstração.

---

## Script de demonstração e relatório HTML

O arquivo `scripts/demo_caminho_feliz.py` usa apenas a biblioteca padrão do Python 3. Ele:

1. aguarda a API responder (até 60 segundos por padrão);
2. executa **41 ações** de caminho feliz cobrindo autenticação, setores, categorias, usuários e chamados;
3. imprime cada requisição e resultado com cores no terminal;
4. gera um relatório HTML didático em `demo_caminho_feliz.html` (arquivo ignorado pelo Git).

O caminho coberto inclui:

- login ADMIN, login TÉCNICO (Carlos/COTIC), cadastro público e login de um novo SOLICITANTE;
- listagem/filtros/CRUD de setor e categoria temporários com exclusão ao final;
- criação, atualização, listagem com filtros e desativação de técnico temporário;
- abertura de dois chamados (um sem prioridade → `MEDIA`; outro com prioridade `ALTA`);
- técnico assume o primeiro chamado, solicitante e técnico registram interações, técnico resolve;
- solicitante cancela o segundo chamado;
- consultas com filtros, período, paginação e recorte de visibilidade por perfil.

Opções do script: `--base-url` (ou variável `API_URL`), `--espera` (segundos aguardando a API), `--cor auto|sempre|nunca` e `--html` (caminho do relatório). Credenciais do seed podem ser sobrescritas por `DEMO_ADMIN_EMAIL`, `DEMO_ADMIN_SENHA`, `DEMO_TECNICO_EMAIL` e `DEMO_TECNICO_SENHA`.

O HTML gerado é autocontido (sem rede) e traz estatísticas gerais, explicação de como ler o relatório, diagrama estático do ciclo de vida do chamado, ações agrupadas por assunto com método HTTP, status, rota, explicação didática e JSON da requisição/resposta em bloco expansível, além do resumo final dos recursos criados. Ele é um artefato de demonstração/estudo local e está no `.gitignore`.

---

## Coleções de requisições

- **`requisicoes.http`** — para VS Code (REST Client) ou IntelliJ HTTP Client, com login, variáveis de token e blocos numerados por seção, incluindo fluxo completo, cancelamento com sucesso e casos de erro.
- **`postman/Sistema-de-Chamados-IFRN.postman_collection.json`** — coleção Postman/Insomnia com **44 requisições** e scripts de teste, organizada em:
  - `01 - Autenticação (JWT)`;
  - `02 - Cadastros básicos (ADMIN)` — inclui `GET /categorias`, CRUD de setor/categoria, usuários e desativação de técnico;
  - `03 - Chamados (fluxo completo)` — abrir, listar, detalhar, assumir, interagir, resolver, abrir/cancelar chamado e consultas de ADMIN;
  - `04 - Acessos negados e erros` — casos de 400/401/403/409.

Execute as pastas na ordem: os scripts de teste salvam tokens e ids nas variáveis da coleção.

---

## Decisões de projeto e pontos de atenção

- **JWT em vez de sessão**: API stateless, adequada a clientes REST e ao `docker compose up` sem estado no servidor; não há refresh token nem blacklist — o cliente descarta o token e ele vale até expirar, exceto se o usuário for desativado/removido (o filtro recarrega o usuário a cada requisição).
- **Usuário recarregado a cada requisição**: desativar um técnico invalida o token imediatamente, sem lista de revogação.
- **Perfil no token, autoridade no banco**: o claim `perfil` documenta o token, mas as authorities são recalculadas da entidade; um token antigo não mantém um perfil revogado.
- **Dono do recurso no service**: nenhum id de autor vindo do cliente é aceito; isso elimina spoofing trivial e mantém a regra valendo mesmo se chamada fora do controller.
- **Regras no service**: controllers finos, serviços transacionais e exceções próprias; Bean Validation cuida do formato na borda.
- **MapStruct**: mapeamento explícito verificado em compilação, sem reflection em runtime; a senha nunca é mapeada para resposta.
- **PostgreSQL + Flyway + volume nomeado**: `docker compose down` preserva os dados; `down -v` recria o ambiente do zero para a entrevista.
- **Healthcheck do banco + `depends_on: condition: service_healthy`**: evita a API subir antes do PostgreSQL aceitar conexões.
- **Build multi-stage**: Maven/JDK só no estágio de build; a imagem final usa apenas JRE 21 e roda como usuário não-root.
- **Sem `DELETE /usuarios`**: histórico de chamados/interações preservado; técnico é desativado via `PATCH /usuarios/{id}/desativar`.
- **Setor derivado da categoria**: alterar o setor de uma categoria existente (via `PUT /categorias/{id}`) faz os chamados daquela categoria passarem a pertencer ao novo setor; isso é uma consequência do modelo derivado e deve ser usado com cuidado.
- **Sem CI, OpenAPI/Swagger, CORS ou testes de integração com banco real**: documentação de contrato feita por README + Postman + `.http`; a validação ponta a ponta é feita via Docker Compose e script de demonstração. CORS não é necessário enquanto não houver front-end em outra origem.
