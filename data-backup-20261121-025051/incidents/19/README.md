# Incidente 19: A resposta demorou demais

- Quando: 2026-11-20 22:26:28
- Questão: q001
- Serviço: chatgpt
- Mensagem: chatgpt não começou a responder em 90s

## O que fazer
O chat não terminou de responder no tempo limite.
- Se a resposta já apareceu na janela, copie-a para resposta.txt e use 'paste'.
- Se o chat travou, recarregue a página e use 'retry' (o prompt será reenviado).
- Se o limite de uso do plano gratuito acabou, aguarde a janela renovar e use 'retry'.

## Como resolver
- `python -m examflow resolve 19 --action retry`  → tentar novamente a etapa (depois de você corrigir o problema)
- `python -m examflow resolve 19 --action paste`  → você mesmo obteve a resposta (cole em resposta.txt ou use --file): o sistema segue com ela
- `python -m examflow resolve 19 --action skip`  → pular esta questão (fica registrada como SKIPPED)
- `python -m examflow resolve 19 --action abort`  → interromper toda a execução

Arquivos nesta pasta: prompt.txt, screenshot.png
Para a ação 'paste': escreva a resposta em `resposta.txt` nesta pasta (ou use --file caminho).