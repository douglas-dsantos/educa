# EDUCA — Plano de migração PostgreSQL e multi-instituição

**Status:** primeira fundação PostgreSQL criada na v9.0 alpha. A aplicação principal ainda utiliza SQLite.

## Entregue na v9.0 alpha

- Schema normalizado em `postgres/migrations/001_initial_schema.sql`.
- Tabelas de instituições, perfis, vínculos e permissões.
- Catálogo de etapas e 12 séries escolares.
- Estrutura curricular, habilidades, unidades, tópicos e aulas versionadas.
- Banco de questões com versões, alternativas, gabarito separado, dicas e feedback por alternativa.
- Avaliações, aplicações por turma e versões de questões congeladas em snapshots.
- Três modos de registro de resultados: agregado, distribuição por alternativa e individual pseudonimizado.
- Intervenções pedagógicas e relação entre avaliação diagnóstica e acompanhamento.
- Políticas iniciais de Row Level Security (RLS) por instituição, com restrições específicas para memberships, escopos, assignments, revisões e gabaritos.
- Separação de tabelas sensíveis e criação de papel de runtime `educa_app` sem superusuário.
- Runner de migrations com checksum e lock consultivo.
- Funções `SECURITY DEFINER` para gravação/validação de gabaritos sem `SELECT` direto para o papel de runtime.
- Regras iniciais para revisão/publicação, série da turma e snapshots imutáveis de questões.

## Ainda não entregue

- Integração das rotas atuais com PostgreSQL.
- Importador SQLite → PostgreSQL.
- Gestão de identidade institucional integrada ao login da aplicação.
- Verificação em PostgreSQL real nesta execução.
- Escopo RLS completo por professor/turma/disciplina.
- Integração das funções protegidas de gabarito com a camada de serviços HTTP.
- Reconciliação dos dados legados, inclusive JSONs e IDs numéricos.
- Backup/restauração automatizados e testados.

## Próximas fases

1. Executar migrations em PostgreSQL local e corrigir erros de sintaxe/constraints.
2. Validar RLS com duas instituições, dois professores e usuários sem contexto.
3. Implementar `set_config(..., true)` por transação no serviço de autenticação e no repositório.
4. Separar repositórios por domínio: instituição, currículo, questões, avaliações, resultados e intervenções.
5. Construir importador somente leitura na origem SQLite, com dry-run e relatório de registros ignorados.
6. Migrar uma cópia dos dados fictícios da v8.2.0 e reconciliar contagens e relacionamentos.
7. Migrar rotas por módulo, mantendo SQLite como fallback temporário.
8. Executar testes de regressão e testes negativos de tenant/turma/permissão.
9. Planejar backup, restauração, observabilidade, privacidade e corte com rollback.
10. Somente após revisão independente, autorização da escola e validação LGPD, considerar piloto com dados reais.

## Princípios de integridade

- IDs UUID no novo modelo.
- Toda entidade institucional possui `institution_id`.
- Identidade de pessoa separada de membership institucional.
- Questões publicadas são imutáveis; correções geram nova versão.
- Itens de avaliações aplicadas são congelados.
- Gabaritos são armazenados separadamente de alternativas públicas.
- Os modos de resultado são mutuamente exclusivos por aplicação.
- O roster individual guarda código pseudonimizado; a escola conserva a chave de identificação.
- Dados de crianças e adolescentes exigem finalidade, base legal, transparência e controles documentados.

## Observação sobre RLS

As policies fornecidas na alpha oferecem uma primeira barreira de isolamento por `institution_id`, com tabelas sensíveis mais restritas. Elas não substituem a autorização no backend e ainda não implementam a matriz completa de acesso por turma e por disciplina. O servidor deve validar a membership e definir as variáveis de contexto dentro de uma transação, sem confiar em valores enviados pelo navegador.
