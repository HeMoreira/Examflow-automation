# Incidente 9: Plano com estrutura inválida

- Quando: 2026-11-20 07:22:57
- Questão: (plano / geral)
- Serviço: claude
- Mensagem: campo 'secoes' ausente ou vazio

## O que fazer
O plano foi lido, mas tem problemas estruturais (veja a mensagem). Corrija o JSON em resposta.txt e use 'paste', ou use 'retry' para pedir novamente.

## Como resolver
- `python -m examflow resolve 9 --action paste`  → você mesmo obteve a resposta (cole em resposta.txt ou use --file): o sistema segue com ela
- `python -m examflow resolve 9 --action retry`  → tentar novamente a etapa (depois de você corrigir o problema)
- `python -m examflow resolve 9 --action skip`  → pular esta questão (fica registrada como SKIPPED)
- `python -m examflow resolve 9 --action abort`  → interromper toda a execução

Arquivos nesta pasta: resposta_bruta.txt
Para a ação 'paste': escreva a resposta em `resposta.txt` nesta pasta (ou use --file caminho).