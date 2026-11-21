# Incidente 27: Não encontrei um elemento da página

- Quando: 2026-11-20 23:11:22
- Questão: q001
- Serviço: gemini
- Mensagem: campo de texto não encontrado em gemini (seletor: rich-textarea div[contenteditable="true"], div.ql-editor[contenteditable="true"])

## O que fazer
A interface do site mudou ou a página não carregou. Opções:
- Veja o screenshot desta pasta. Se a página está normal, atualize os seletores em config.yaml (seção services) e use 'retry'.
- Para não parar: copie o prompt (prompt.txt), cole no chat manualmente, copie a resposta para resposta.txt e use 'paste'.
Dica: rode `python -m examflow doctor` para testar os seletores.

## Como resolver
- `python -m examflow resolve 27 --action retry`  → tentar novamente a etapa (depois de você corrigir o problema)
- `python -m examflow resolve 27 --action paste`  → você mesmo obteve a resposta (cole em resposta.txt ou use --file): o sistema segue com ela
- `python -m examflow resolve 27 --action skip`  → pular esta questão (fica registrada como SKIPPED)
- `python -m examflow resolve 27 --action abort`  → interromper toda a execução

Arquivos nesta pasta: prompt.txt, screenshot.png
Para a ação 'paste': escreva a resposta em `resposta.txt` nesta pasta (ou use --file caminho).