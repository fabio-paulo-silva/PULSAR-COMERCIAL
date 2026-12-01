# Publicar o PULSAR (produção e desenvolvimento)

| Ambiente | Branch |
|---|---|
| Produção | `main` |
| Desenvolvimento | `develop` (endereço `/dev/`) |

A cada `push` em `main` ou `develop`, o GitHub Actions monta e publica os dois ambientes.

**Testar uma mudança:** faça a mudança na `develop`, envie e confira em `/dev/` (selo **Desenvolvimento**).

**Levar para produção:** junte a `develop` na `main` e envie.

Configuração, credenciais, integrações e rotina de atualização dos dados ficam documentadas só no computador da equipe, fora do repositório.
