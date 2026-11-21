# Incidente 32: O Google Forms recusou a questão

- Quando: 2026-11-21 02:34:32
- Questão: q004
- Serviço: forms
- Mensagem: HTTP 400: Invalid requests[0]: Invalid Shuffle, Item type does not support shuffling options.

## O que fazer
A API do Forms retornou um erro (veja a mensagem). Corrija a causa (permissão, template, limite) e use 'retry', ou use 'skip' para pular.

## Como resolver
- `python -m examflow resolve 32 --action retry`  → tentar novamente a etapa (depois de você corrigir o problema)
- `python -m examflow resolve 32 --action skip`  → pular esta questão (fica registrada como SKIPPED)
- `python -m examflow resolve 32 --action abort`  → interromper toda a execução

Arquivos nesta pasta: 
Para a ação 'paste': escreva a resposta em `resposta.txt` nesta pasta (ou use --file caminho).