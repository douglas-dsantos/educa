# EDUCA v9.0 alpha — Notas de segurança

## Escopo desta revisão

Esta versão recebeu uma revisão de código e testes automatizados focados nos pontos encontrados durante a inspeção do pacote v8.0. Foram executados testes de API, autenticação, autorização, migração de credenciais, proteção de arquivos estáticos e permissões locais do SQLite.

Isto **não é um teste de invasão independente, auditoria externa, certificação ou garantia de segurança**.

## Controles incluídos até a v8.2.0

- Sessão de equipe em cookie `HttpOnly` e `SameSite=Strict`, com validade de oito horas.
- Token de sessão aleatório; somente o hash do token é armazenado no SQLite.
- Sessões locais são invalidadas ao reiniciar o servidor.
- Chaves docentes armazenadas com PBKDF2-HMAC-SHA256 e salt aleatório individual.
- Migração de `key_hint` legado para hash e remoção do texto simples.
- Respostas de listagem não retornam hashes, dicas de chave ou códigos de acesso de estudante.
- Rotas de dados exigem autenticação; operações administrativas sensíveis exigem coordenação.
- Limitação básica de tentativas de login por IP.
- Verificação de origem em operações de escrita.
- Limite de tamanho para corpos JSON.
- Bloqueio de traversal no servidor de arquivos estáticos e cabeçalhos HTTP de segurança.
- SQLite e diretório de dados com permissões restritas em sistemas POSIX.
- Modo de demonstração separado do banco normal.
- Chaves de IA não são mais aceitas pela API de configuração nem lidas de `app_settings`.
- Migração automática de `ai_api_key` legado para `data/ai-provider.env` (ou diretório do banco configurado), com permissões POSIX 0600 e remoção do valor do SQLite quando a migração conclui.
- Status da chave informa apenas se há segredo e qual variável foi detectada; nunca devolve valor ou trecho da chave.
- Ferramenta local `scripts/configure_ai_secret.py` para alterar/remover chaves sem enviá-las pelo navegador.
- Modo de demonstração não carrega o arquivo local de segredos do modo normal.
- Portal estudantil legado e endpoints de autoatendimento que aceitavam identificadores fornecidos pelo navegador desativados no piloto docente.

## Limitações ainda existentes — não usar como sistema escolar de produção

1. **Aplicação local de processo único:** o servidor foi mantido como aplicação local com SQLite. Não é uma arquitetura institucional multiusuário distribuída nem uma implantação multi-instituição isolada.
2. **Sem HTTPS nativo:** o servidor não fornece TLS. O padrão é escutar apenas em loopback (`127.0.0.1`). Não habilite acesso de rede sem proxy HTTPS confiável, firewall, configuração de cookies `Secure` e revisão de segurança.
3. **Chaves de provedores de IA:** novas chaves não são armazenadas no SQLite. Uma chave legada é migrada para `ai-provider.env`, com permissões POSIX 0600 e diretório 0700. O arquivo é texto simples e **não é criptografado**. Para uso institucional, utilize variáveis protegidas do serviço ou gerenciador de segredos.
4. **Limitação de login em memória:** o rate limit é mantido no processo e por IP. Não substitui proteção distribuída, persistente ou controles de borda.
5. **Escopo docente:** o protótipo limita dados por disciplina e série em várias rotas, mas ainda não tem um modelo robusto de atribuição por turma equivalente ao desenho multi-institucional planejado. Não inserir dados identificáveis de estudantes.
6. **Dados estudantis legados:** tabelas e rotinas de dados de estudantes permanecem no código para compatibilidade com o protótipo, embora o portal estudantil e rotas de autoatendimento estejam desativados. A implantação deve usar dados fictícios até que o modelo de privacidade, acesso por turma e retenção seja revisto.
7. **Backups:** a exportação manual pode conter registros escolares e deve ser tratada como dado sensível. Não armazene backups em locais públicos ou repositórios.
8. **Conteúdo gerado por IA:** textos, questões, fontes e gabaritos gerados precisam de revisão docente. A aplicação não comprova, sozinha, a correção pedagógica ou factual do material.
9. **Operação e continuidade:** ainda não há monitoramento, backup automático testado, plano de recuperação, gestão formal de incidentes ou política de retenção institucional.
10. **Dados pessoais de menores:** não inserir dados reais de crianças ou adolescentes antes de a escola definir responsabilidades, finalidade, base legal, controles de acesso, transparência e prazos de retenção em conformidade com a LGPD e orientações aplicáveis da ANPD.

## Antes de qualquer piloto com dados reais

- Obter autorização formal da escola e orientação da instituição de ensino superior.
- Definir controlador, operador, finalidade, base legal e responsabilidades pelo tratamento de dados.
- Implementar autenticação e autorização por instituição, turma e função, com testes negativos.
- Migrar para infraestrutura gerenciada adequada, com TLS, segredos fora do banco, backups protegidos e monitoramento.
- Revisar o fluxo de exportação/restauração e a retenção de dados.
- Realizar teste de segurança independente e corrigir os achados.
- Validar conteúdo e diagnósticos com professores/coordenadores.

## Demonstração

O modo `--demo` usa contas e dados fictícios com chaves conhecidas. Deve permanecer restrito ao computador local e nunca ser usado com informações reais ou exposto à rede.


## Fundação PostgreSQL adicionada na v9.0 alpha

- Schema `educa` com entidades vinculadas a `institution_id`.
- RLS habilitada e forçada para tabelas tenant-scoped.
- `answer_keys` separada das alternativas e sem SELECT direto concedido ao papel `educa_app` pelo script de criação.
- `memberships`, configurações de IA, escopos e logs de auditoria receberam políticas mais restritas.
- Triggers impedem alterações em versões de questões publicadas e itens de avaliações já aplicadas.
- Triggers validam o modo de registro dos resultados, associação de itens à aplicação, correspondência da alternativa à questão e soma das contagens por alternativa.
- `ai_provider_configs` armazena apenas referência ao segredo; não armazena o valor da chave de API.

**Limite importante:** as migrations PostgreSQL ainda não foram executadas em uma instância PostgreSQL nesta sessão. A aplicação runtime continua utilizando SQLite. A RLS inicial oferece isolamento por instituição, mas a autorização completa por professor/turma/disciplina e o serviço seguro de correção ainda precisam ser integrados e testados. Não considerar a v9.0 alpha pronta para produção.
