# Incidente 29: Login necessário

- Quando: 2026-11-21 00:07:55
- Questão: q002
- Serviço: chatgpt
- Mensagem: sem sessão ativa em chatgpt (perfil 'chatgpt'): nenhum seletor de 'logado' ficou visível. {"url": "https://chatgpt.com/", "titulo": "ChatGPT", "logged_out": ["[data-testid=\"login-button\"] -> 0 encontrado(s), 0 visível(is)", "[data-testid=\"signup-button\"] -> 0 encontrado(s), 0 visível(is)", "a[href*=\"/auth/login\"] -> 0 encontrado(s), 0 visível(is)"], "logged_in": ["rich-textarea div.ql-editor[contenteditable=\"true\"] -> 0 encontrado(s), 0 visível(is)"], "input": ["rich-textarea div.ql-editor[contenteditable=\"true\"] -> 0 encontrado(s), 0 visível(is)"], "send": ["button[aria-label*=\"Enviar\" i] -> 0 encontrado(s), 0 visível(is)", "button[aria-label*=\"Send\" i] -> 0 encontrado(s), 0 visível(is)", "button.send-button -> 0 encontrado(s), 0 visível(is)"], "stop": ["button[aria-label*=\"Parar\" i] -> 0 encontrado(s), 0 visível(is)", "button[aria-label*=\"Stop\" i] -> 0 encontrado(s), 0 visível(is)"], "assistant": ["[data-response-body] -> 0 encontrado(s), 0 visível(is)", "[data-content-search-unit-key$=\":assistant\"] -> 0 encontrado(s), 0 visível(is)", "div[data-message-author-role=\"assistant\"] -> 0 encontrado(s), 0 visível(is)"]}

## O que fazer
A janela do Chrome do serviço está aberta, mas sem sessão ativa.
1. Vá até a janela do Chrome do perfil indicado e faça login na conta dedicada (inclua verificação em duas etapas, se houver).
2. Confirme que a tela do chat aparece normalmente.
3. Resolva com a ação 'retry'.

## Como resolver
- `python -m examflow resolve 29 --action retry`  → tentar novamente a etapa (depois de você corrigir o problema)
- `python -m examflow resolve 29 --action skip`  → pular esta questão (fica registrada como SKIPPED)
- `python -m examflow resolve 29 --action abort`  → interromper toda a execução

Arquivos nesta pasta: prompt.txt, screenshot.png
Para a ação 'paste': escreva a resposta em `resposta.txt` nesta pasta (ou use --file caminho).