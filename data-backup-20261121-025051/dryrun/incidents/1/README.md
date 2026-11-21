# Incidente 1: Questão não foi aprovada após várias revisões

- Quando: 2026-11-20 06:52:16
- Questão: q006
- Serviço: chatgpt+gemini
- Mensagem: o mesmo feedback se repetiu: o modelo não está corrigindo o problema

## O que fazer
O ciclo ChatGPT <-> revisor atingiu o limite (ou o revisor repetiu o mesmo feedback).
- Leia última_versao.txt e feedback.txt desta pasta.
- 'accept' publica a versão atual; 'retry' recomeça com o contador zerado; 'skip' descarta.

## Como resolver
- `python -m examflow resolve 1 --action accept`  → aceitar a versão atual como está e seguir
- `python -m examflow resolve 1 --action retry`  → tentar novamente a etapa (depois de você corrigir o problema)
- `python -m examflow resolve 1 --action skip`  → pular esta questão (fica registrada como SKIPPED)
- `python -m examflow resolve 1 --action abort`  → interromper toda a execução

Arquivos nesta pasta: feedback.txt, ultima_versao.txt
Para a ação 'paste': escreva a resposta em `resposta.txt` nesta pasta (ou use --file caminho).