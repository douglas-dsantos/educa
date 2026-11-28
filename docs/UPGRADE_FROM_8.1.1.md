# Atualização do EDUCA v8.1.1 para v8.2.0

## Antes de começar

1. Encerre completamente o EDUCA v8.1.1.
2. Faça uma cópia de segurança de `data/educa_app.db`.
3. Baixe e extraia a v8.2.0 em uma pasta nova. Não extraia por cima da versão antiga.
4. Copie apenas o banco de dados normal `data/educa_app.db` para a pasta `data/` da v8.2.0. Não copie o banco `educa_demo.db` para uso normal.
5. Inicie a v8.2.0 com `./start.sh`.

## Migração automática de chave de IA

Se o banco copiado contiver a configuração legada `ai_api_key`, a primeira inicialização normal tentará movê-la para `data/ai-provider.env`, restringir suas permissões no Linux e remover a linha de `app_settings`. A migração não imprime nem registra o valor da chave. Se a operação falhar, o segredo legado permanece no banco e o servidor registra apenas um aviso genérico.

Se a configuração antiga usava provedor `auto`, a chave será migrada para `EDUCA_AI_API_KEY`; o padrão de execução é Gemini. Se a chave pertencer a outro provedor compatível, configure `EDUCA_AI_PROVIDER` conforme a documentação antes de gerar conteúdo.

## Verificações após atualizar

- Entre com a chave de coordenação existente.
- Confirme que professores e conteúdos continuam presentes.
- Abra a configuração de IA e confirme que ela mostra apenas a presença/origem da chave, nunca o segredo.
- Execute os testes automatizados em uma cópia de desenvolvimento antes de utilizar a base principal.
- Faça uma nova cópia de segurança após validar a atualização.

## Cuidados

- Não copie banco de demonstração para a instalação normal.
- Não envie o SQLite, `ai-provider.env`, chave de bootstrap ou backups ao GitHub.
- O arquivo `ai-provider.env` possui permissões restritas, mas não é criptografado. Para produção, utilize um gerenciador de segredos ou variáveis protegidas pelo serviço.
- A v8.2.0 continua sendo um protótipo local com SQLite; esta atualização não habilita acesso pela rede nem dados reais de estudantes.
