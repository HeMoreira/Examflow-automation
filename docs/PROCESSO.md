# Fluxo interno do Examflow

Este documento acompanha a execução pelos módulos e arquivos. Os nomes de nós abaixo descrevem o fluxo implementado; detalhes de recuperação e persistência estão no README.

## 1. Entrada e configuração da prova

1. `exams/<prova>.yaml` define `nome`, `materia`, `nivel` e `observacoes`.
2. `examflow/cli.py` interpreta `run`, resolve configuração e carrega o YAML por `examflow/config.py` (`load_exam_file`). O `slug` derivado do nome identifica a prova no SQLite.
3. `examflow/app.py` monta dependências reais ou simuladas: `DB`, `Human`, `PromptStore`, `QuotaManager`, `BrowserManager`/`ChatPool`, `GeminiAPI` e cliente Forms.
4. `examflow/runner.py` registra/atualiza metadados da prova e cria os grafos LangGraph com bancos de checkpoint separados.
5. Antes do plano, `PromptStore.check_plan` verifica o prompt do nível. O prompt é escolhido pelo registro de níveis (`examflow/levels.py`) e pelos arquivos em `prompts/plan_*.md`.

O banco `data/state.db` guarda o estado de domínio. Checkpoints dos grafos ficam em `data/checkpoints_plan.db` e `data/checkpoints_questions.db`, permitindo retomar nós interrompidos.

## 2. Planejamento: do YAML ao plano persistido

### Arquivos envolvidos
- `exams/<prova>.yaml`: metadados e observações de entrada.
- `examflow/runner.py`: `ensure_plan` inicia ou retoma o grafo de planejamento.
- `examflow/graph_plan.py`: grafo `ask_plan → parse_plan → persist_plan`, além de `apply_resolution`.
- `examflow/prompts.py`: carrega e monta o prompt.
- `examflow/levels.py`: relaciona nível e prompt.
- `prompts/plan_basico.md`, `prompts/plan_intermediario.md` (ou prompt configurado): instruções de planejamento.
- `examflow/browser.py`: abre conversa no perfil Claude e extrai resposta.
- `examflow/jsonx.py`: extração/parse tolerante de JSON e continuação.
- `examflow/models.py`: normaliza estrutura, tipos, títulos, temas e observações; valida e achata plano.
- `examflow/db.py`: persiste plano, metadados e itens de questão.

### Etapas
1. **ask_plan:** prepara o prompt com matéria, nível e observações; envia ao Claude. Se a resposta estiver incompleta e o marcador `fim_do_plano` não aparecer, o fluxo pode solicitar continuação conforme `flow.plan_max_continuations`. Por padrão, continuação é manual para economizar cota.
2. **parse_plan:** extrai JSON e aplica `parse_plan`. Campos alternativos são normalizados; se a estrutura não puder ser interpretada, abre incidente para intervenção.
3. **persist_plan:** valida que o plano contém seções/questões utilizáveis, converte itens em IDs sequenciais (`q001`, `q002`...) e persiste as seções e especificações. O plano passa a `DONE`.

A questão planejada contém tipo, tema, observações e especificações; ainda não contém enunciado nem alternativas. O planejamento concluído não é regenerado automaticamente em execuções seguintes.

## 3. Preparação do Google Forms

- `runner.ensure_form` usa o formulário já registrado ou cria uma cópia do modelo, conforme `forms_client.py`.
- `examflow/forms_client.py` gerencia autenticação, criação/cópia, seções, marcadores e inserção de itens.
- `config.yaml` fornece `forms.template_id`, nome e, opcionalmente, pasta de destino.
- O ID e URL do formulário são armazenados no registro da prova.

A seção inicial usa marcador de texto e seções posteriores page breaks. A inserção calcula posição pelos marcadores e IDs anteriores para preservar ordem planejada, mesmo quando questões são concluídas fora de ordem. Antes de inserir, o cliente verifica se os IDs dos itens da questão já estão presentes para evitar duplicação após retomada.

## 4. Ciclo de uma questão

### Arquivos envolvidos
- `runner.py`: seleciona questão pendente, prepara estado/thread e coordena pausas.
- `graph_question.py`: grafo principal do ciclo.
- `prompts.py` e `prompts/types/*.md`: prompt por tipo, normas comuns e observações.
- `compose.py`: normalização/sanitização e representação para revisão.
- `parsing.py` e `jsonx.py`: leitura da resposta e veredito.
- `models.py`: modelo canônico `QuestionData`.
- `lint.py`: regras locais de conteúdo/estrutura.
- `flow_common.py`: pausas, incidentes, cotas e retentativas.
- `browser.py`: conversa ChatGPT e Gemini web.
- `db.py`: grava tentativas, versão final, status, item IDs e eventos.

### Grafo

`ask_generate → parse_question → lint → ask_validate → parse_verdict → (approved → format_forms → publish) | (rejected → revise → ask_generate)`

Os desvios incluem reparo de formato, resgate Gemini, incidente humano e pausa temporizada.

#### 4.1 Geração
`ask_generate` monta prompt do tipo em `prompts/types/`, incorpora normas comuns e especificação do plano e envia ao ChatGPT. O histórico/conversa da questão é reutilizado nas revisões.

#### 4.2 Parse e normalização
`parse_question` tenta extrair JSON tolerante e convertê-lo ao formato canônico. Se falhar, tenta reparo local e, quando disponível, API Gemini (`prompts/repair_json.md`, cache em SQLite). Se ainda falhar, pede reformatar ao chat; após limite, abre incidente `JSON_UNPARSEABLE`.

`models.py` reconhece aliases de campos e tipos. `compose.py` sanitiza/normaliza a questão sem substituir o conteúdo pedagógico.

#### 4.3 Lint local
`lint.py` verifica regras determinísticas. Falhas retornam feedback ao ChatGPT e voltam à geração; essa etapa não consome o revisor Gemini web. Avisos não bloqueantes são enviados ao prompt de revisão.

#### 4.4 Revisão pelo Gemini web
`ask_validate` monta prompt usando `prompts/validator.md`, normas do tipo e alertas. O Gemini web avalia precisão, ambiguidade, pistas, regras e escrita.
`parse_verdict` lê veredito:
- **Aprovado:** segue para formatação e publicação.
- **Reprovado:** feedback volta ao ChatGPT para nova versão.
- **Veredito ilegível:** tenta novamente; persistindo, abre incidente.

#### 4.5 Revisões, escalonamento e resgate
`revise` limita versões, detecta feedback repetido e avalia quando acionar resgate. Se configurado e disponível, `gemini_rescue` usa API Gemini para reescrever uma vez após reprovações; a versão só é aceita se parsear e passar no lint local, e ainda retorna ao revisor web. O resgate não aprova sozinho. Se os limites forem atingidos, `escalate` salva a versão em `NEEDS_REVIEW` e abre incidente `LOOP_EXCEEDED`; a prova pode continuar com outras questões.

## 5. Formatação e integração

1. `format_forms` converte `QuestionData` em itens por `forms_build.py`, sanitiza textos e aplica opções, embaralhamento, pontuação e feedback conforme configuração.
2. `forms_lint` verifica problemas locais de formatação. Se houver, Gemini API pode propor correção mínima; a saída é revalidada. Se persistir, abre incidente `FORMS_FORMAT`.
3. `publish` chama `FormsBase/GoogleFormsClient.publish`, criando ou encontrando seção e inserindo os itens no formulário.
4. A publicação grava `PUBLISHED`, versão final, `item_ids` e observações. Avisos de fallback são apresentados no terminal.

### Tipos e particularidades
- Múltipla escolha e seleção múltipla são itens de escolha.
- Verdadeiro/falso é representado como escolha com opções.
- Relacionar colunas usa grade quando disponível; limitações da API podem remover pontuação da grade e emitir aviso.
- Ordenar elementos é incompatível com o formato suportado atualmente; recebe aviso e não é publicada como questão convencional.

`forms_build.py` é uma transformação sem rede; `forms_client.py` realiza as operações remotas.

## 6. Falhas, incidentes e retomada

### Falhas web
`flow_common.web_failure` classifica login, captcha, seletor, timeout e limites:
- limites de uso: grava bloqueio e pausa até o horário estimado;
- timeout/seletor: pode fazer retentativas automáticas limitadas;
- falha persistente: cria incidente com prompt, resposta bruta e screenshot e interrompe o nó até resolução.

### Resposta/JSON
Parser tolerante, reparo local e Gemini API são tentados antes de solicitar intervenção. Incidentes incluem artefatos para correção manual; `paste` injeta resposta corrigida, `retry` reenviará prompt e `skip` registra questão pulada.

### Revisão excedida
A questão é salva em `NEEDS_REVIEW`. `review --accept` aceita a versão atual e inicia a etapa de Forms; `--retry` reinicia a questão; `--skip` encerra como ignorada.

### Forms
Falhas de autorização, rejeição ou indisponibilidade criam incidente ou pausa. Ao retomar, o cliente confere itens existentes antes de inserir, evitando duplicação quando a operação já foi concluída.

## 7. Persistência e artefatos

| Arquivo/diretório | Conteúdo |
|---|---|
| `data/state.db` | Provas, questões, status, versões, incidentes, cache Gemini, cotas, tokens e eventos |
| `data/checkpoints_plan.db` | Checkpoints do grafo de planejamento |
| `data/checkpoints_questions.db` | Checkpoints do ciclo de questões |
| `data/profiles/<perfil>/` | Sessões dos Chromes dedicados |
| `data/incidents/<id>/` | README de orientação, prompts, respostas, versões e capturas associadas |
| `data/shots/` | Capturas de diagnóstico e probe |
| `data/<slug>/export.json` | Exportação criada pelo comando `export` |

Os dados de prova e checkpoints são complementares. Backups e restauração devem preservar os arquivos de estado juntos, com a automação parada. Consulte o README para os comandos operacionais e recomendações de manutenção.
