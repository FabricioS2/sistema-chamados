-- =====================================================================================
-- V4__adicionar_senha_e_perfil_admin.sql
-- Evolucao da versao 1 para a versao 2:
--   * todo usuario passa a ter senha (hash BCrypt) e um indicador de ativo/inativo;
--   * o tipo passa a aceitar ADMIN, alem de SOLICITANTE e TECNICO.
--
-- Os usuarios criados pela V2 recebem a senha inicial "ifrn@2026" (hash BCrypt abaixo),
-- documentada no README apenas para fins de demonstracao academica.
-- =====================================================================================

alter table usuarios add column senha varchar(100);
alter table usuarios add column ativo boolean not null default true;

update usuarios
   set senha = '$2a$10$tv.byO3cwsJZELyZklRuj.sEPB7aISii84RVJk7WnQR6.Vgy/ARhS'
 where senha is null;

alter table usuarios alter column senha set not null;

alter table usuarios drop constraint ck_usuarios_tipo;
alter table usuarios add constraint ck_usuarios_tipo
    check (tipo in ('ADMIN', 'SOLICITANTE', 'TECNICO'));

create index idx_usuarios_ativo on usuarios (ativo);
