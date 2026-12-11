-- =====================================================================================
-- V5__inserir_usuario_admin.sql
-- Usuario ADMIN inicial, exigido pela versao 2.
--
-- Credenciais de demonstracao (documentadas no README):
--   e-mail: admin@ifrn.edu.br
--   senha:  Admin@2026   (hash BCrypt abaixo)
--
-- O hash foi gerado com BCryptPasswordEncoder (forca 10); a senha em texto puro
-- existe apenas nesta documentacao, nunca no banco.
--
-- O id e gerado pela identity para nao colidir com usuarios criados manualmente
-- em um banco que ja existia antes da versao 2.
-- =====================================================================================

insert into usuarios (nome, email, matricula, tipo, senha, ativo, setor_id) values
    ('Administrador do Sistema', 'admin@ifrn.edu.br', 'ADMIN0001', 'ADMIN',
     '$2a$10$2Q4IIqWV2l6n5pAEBJZ1aOIhy1ubuh1PjTEik1vU7cNgJR1DDHSku', true, null);
