# Histórico de versões

## 9.0.0-alpha — Fundação PostgreSQL e arquitetura institucional

- Adicionado schema PostgreSQL normalizado para instituições, perfis, memberships, currículo, aulas, questões versionadas, avaliações, três modos de resultados e intervenções pedagógicas.
- Adicionadas migrations SQL numeradas com controle de checksum e advisory lock.
- Adicionadas políticas iniciais de RLS com isolamento por instituição e regras mais restritas para memberships, configurações, auditoria e gabaritos.
- Adicionados gatilhos de integridade para modos de resultado, vínculo da questão com a aplicação, distribuição das alternativas e imutabilidade de questões publicadas/avaliações aplicadas.
- Adicionado Compose local, dependência opcional psycopg, criação de papel de runtime e verificador do schema.
- A aplicação web continua em Python/SQLite v8.2.0; esta alpha não faz cutover nem importa dados.
- Documentado o contexto transacional necessário para a futura integração RLS.


## 8.2.0 — Segredos externos e base para institucionalização

- Removido o envio de chaves de IA pelo painel web.
- A API de configuração rejeita payloads que contenham `api_key`.
- Geração de IA utiliza exclusivamente variáveis de ambiente; não lê chaves do SQLite.
- Chaves legadas são migradas para arquivo local com permissão restrita e removidas de `app_settings` quando a migração é concluída.
- Adicionado utilitário local para configurar chaves de provedores.
- Interface informa apenas a presença e a origem da configuração, sem mascarar ou retornar partes do segredo.
- Atualizados testes e documentação de segurança.


## 8.1.1 — Correções e endurecimento

- Removidas credenciais e códigos de acesso das respostas de listagem da API.
- Autenticação de equipe migrada para cookie HttpOnly e token de sessão armazenado como hash.
- Chaves docentes armazenadas com PBKDF2-HMAC-SHA256 e salt aleatório individual.
- Adicionados expiração de sessão, rate limit básico de login e verificação de origem para operações de escrita.
- Reforçadas as permissões para operações de coordenação, incluindo gestão de turmas, estudantes e configuração global de IA.
- Desativados o portal estudantil legado e os endpoints de autoatendimento que aceitavam IDs de estudantes enviados pelo navegador.
- Protegidas rotas de arquivos estáticos contra path traversal e adicionados cabeçalhos de segurança.
- Restringidas as permissões POSIX do banco SQLite e de seu diretório.
- Separado o banco do modo de demonstração do banco de uso normal, inclusive no launcher do módulo servidor.
- Adicionados testes de segurança e instalador de atalho para Linux.

## 8.0 — Protótipo original

- Estúdio IA, aulas, banco manual de questões, provas A4, correção de turma, turmas/BNCC, relatórios e ambientes visuais temáticos.
