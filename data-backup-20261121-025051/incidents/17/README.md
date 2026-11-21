# Incidente 17: O Google Forms recusou a questão

- Quando: 2026-11-20 08:03:47
- Questão: q001
- Serviço: forms
- Mensagem: HTTP 400: Displayed text cannot contain newlines

## O que fazer
A API do Forms retornou um erro (veja a mensagem). Corrija a causa (permissão, template, limite) e use 'retry', ou use 'skip' para pular.

## Como resolver
- `python -m examflow resolve 17 --action retry`  → tentar novamente a etapa (depois de você corrigir o problema)
- `python -m examflow resolve 17 --action skip`  → pular esta questão (fica registrada como SKIPPED)
- `python -m examflow resolve 17 --action abort`  → interromper toda a execução

Arquivos nesta pasta: 
Para a ação 'paste': escreva a resposta em `resposta.txt` nesta pasta (ou use --file caminho).