# Incidente 4: Login necessário

- Quando: 2026-11-20 07:00:54
- Questão: q001
- Serviço: chatgpt
- Mensagem: sem sessão ativa em chatgpt (perfil 'chatgpt')

## O que fazer
A janela do Chrome do serviço está aberta, mas sem sessão ativa.
1. Vá até a janela do Chrome do perfil indicado e faça login na conta dedicada (inclua verificação em duas etapas, se houver).
2. Confirme que a tela do chat aparece normalmente.
3. Resolva com a ação 'retry'.

## Como resolver
- `python -m examflow resolve 4 --action retry`  → tentar novamente a etapa (depois de você corrigir o problema)
- `python -m examflow resolve 4 --action skip`  → pular esta questão (fica registrada como SKIPPED)
- `python -m examflow resolve 4 --action abort`  → interromper toda a execução

Arquivos nesta pasta: prompt.txt, screenshot.png
Para a ação 'paste': escreva a resposta em `resposta.txt` nesta pasta (ou use --file caminho).