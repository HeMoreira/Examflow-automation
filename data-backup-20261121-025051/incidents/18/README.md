# Incidente 18: Plano com estrutura inválida

- Quando: 2026-11-20 22:16:31
- Questão: (plano / geral)
- Serviço: claude
- Mensagem: nenhuma questão utilizável no plano

## O que fazer
O plano foi lido, mas tem problemas estruturais (veja a mensagem). Corrija o JSON em resposta.txt e use 'paste', ou use 'retry' para pedir novamente.

## Como resolver
- `python -m examflow resolve 18 --action paste`  → você mesmo obteve a resposta (cole em resposta.txt ou use --file): o sistema segue com ela
- `python -m examflow resolve 18 --action reread`  → reler a última resposta da conversa que ficou aberta no Chrome (depois de você ajustá-la lá, sem gastar cota)
- `python -m examflow resolve 18 --action retry`  → tentar novamente a etapa (depois de você corrigir o problema)
- `python -m examflow resolve 18 --action skip`  → pular esta questão (fica registrada como SKIPPED)
- `python -m examflow resolve 18 --action abort`  → interromper toda a execução

Arquivos nesta pasta: resposta_bruta.txt
Para a ação 'paste': escreva a resposta em `resposta.txt` nesta pasta (ou use --file caminho).