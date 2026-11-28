# Contexto transacional para RLS do EDUCA

A camada de aplicação ainda não utiliza PostgreSQL. Quando for integrada, todo acesso institucional precisará ocorrer dentro de uma transação que define contexto validado pelo servidor.

Exemplo conceitual com psycopg 3:

```python
with conn.transaction():
    conn.execute("SELECT set_config('educa.institution_id', %s, true)", (str(institution_id),))
    conn.execute("SELECT set_config('educa.profile_id', %s, true)", (str(profile_id),))
    conn.execute("SELECT set_config('educa.membership_id', %s, true)", (str(membership_id),))
    conn.execute("SELECT set_config('educa.membership_role', %s, true)", (verified_role,))
    # Defina somente se a permissão can_publish foi verificada no servidor.
    conn.execute("SELECT set_config('educa.can_publish', %s, true)", ("true" if can_publish else "false",))

    # Todas as consultas tenant-scoped devem ocorrer aqui dentro.
```

Os valores devem ser derivados de uma sessão autenticada e de uma membership validada no banco. `can_publish` só pode ser definido como `true` depois da verificação do escopo de publicação. Não aceite esses valores como autoridade a partir do corpo, query string ou cabeçalhos enviados pelo browser.

O terceiro argumento `true` torna a configuração local à transação. Ao encerrar/rollbackar a transação, o contexto não deve vazar para outra requisição no pool.

Esse exemplo ainda não é um módulo de autenticação implementado. Antes da produção, é necessário testar o comportamento com conexões reutilizadas, exceções, rollback e tentativas de alterar o contexto.
