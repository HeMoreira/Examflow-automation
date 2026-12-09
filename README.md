# Examflow — automação resiliente de provas de revisão

O Examflow transforma a descrição de uma prova em YAML em um plano de questões, gera e revisa cada questão com agentes de IA e publica as aprovadas no Google Forms. O fluxo usa interfaces web de Claude, ChatGPT e Gemini, com a API Gemini como apoio limitado para reparos e resgate. O estado é persistido em SQLite e checkpoints do LangGraph, permitindo interromper a execução e retomá-la sem refazer etapas concluídas.

## O que o sistema oferece

- **Execução em segundo plano:** o Chrome abre janelas próprias; o usuário pode continuar usando o computador enquanto a automação trabalha. Login, captcha e incidentes ainda exigem interação quando solicitados.
- **Retomada e tolerância a falhas:** plano, questões, incidentes, cotas, cache e publicação são persistidos. Uma nova execução continua do estado salvo.
- **Revisão em ciclo:** questões passam por verificações locais e pelo agente revisor; reprovações geram feedback e nova versão, dentro dos limites configurados.
- **Recuperação:** respostas malformadas podem ser corrigidas localmente, com Gemini API ou intervenção manual. Questões que excedem o ciclo ficam pendentes de decisão humana, sem impedir automaticamente as demais.
- **Diagnóstico:** comandos `doctor`, `probe`, `status`, `incidents` e `resolve` auxiliam a identificar e recuperar problemas.
- **Execução simulada:** `--dry-run` exercita o fluxo sem navegador, serviços externos ou publicação real.

## Estrutura do projeto

| Caminho | Responsabilidade |
|---|---|
| `config.yaml` | Configuração de serviços, seletores, caminhos, cotas, fluxo e Google Forms |
| `.env` | Segredos locais, como `GEMINI_API_KEY` (não versionar) |
| `requirements.txt` | Dependências Python |
| `examflow/` | Aplicação, CLI, grafos, persistência, navegador, integração e utilitários |
| `exams/*.yaml` | Definição de provas: nome, matéria, nível e observações do planejamento |
| `prompts/` | Prompts de plano, tipos de questão, revisão, reparo e formatação |
| `secrets/` | OAuth Google e token local (não versionar nem compartilhar) |
| `data/` | Banco SQLite, checkpoints, perfis Chrome, incidentes, capturas e exportações |
| `tests/` | Testes automatizados |

O fluxo por arquivo está descrito em [`docs/PROCESSO.md`](docs/PROCESSO.md).

## Requisitos

- Linux com ambiente gráfico disponível (a automação web usa Chrome/Chromium visível).
- Python 3.10+ compatível com as dependências instaladas.
- Chrome ou Chromium.
- Acesso às interfaces web de Claude, ChatGPT e Gemini, com contas autorizadas.
- Conta Google com acesso ao Google Forms/Drive e projeto Google Cloud configurado.
- Chave Gemini API para reparos JSON, ajustes de formatação e resgate; a automação principal não depende dela para gerar/revisar questões.

## Instalação e preparação inicial

Execute na pasta do projeto:

```bash
sudo apt update
sudo apt install python3 python3-venv chromium
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edite `.env` e preencha `GEMINI_API_KEY` se for usar as tarefas auxiliares da API. Não coloque chaves no `config.yaml`, nos arquivos de prova ou em prompts.

Confira `config.yaml`. Ajuste caminhos, serviço de navegador, perfis, URLs, seletores, atrasos, cotas e configuração do Forms conforme seu ambiente. A configuração de modelos Gemini deve ser revisada periodicamente, pois disponibilidade e cotas gratuitas mudam.

### OAuth Google Forms/Drive

1. No Google Cloud Console, crie ou selecione um projeto.
2. Ative Google Forms API e Google Drive API.
3. Configure a tela de consentimento OAuth. Se o aplicativo estiver em modo Teste, inclua sua conta em Usuários de teste; o token pode expirar em sete dias e exigir nova autorização.
4. Crie credencial OAuth do tipo Aplicativo para computador e salve o arquivo como `secrets/client_secret.json`.
5. Autorize:
   ```bash
   python -m examflow auth-google
   ```
   O token será salvo em `secrets/token.json`.
6. Crie um formulário-modelo no Google Forms e configure `forms.template_id` com o ID da URL. Opcionalmente configure `forms.folder_id`.

A autorização deve ser renovada quando expirar ou quando as permissões forem alteradas. O `run` verifica o acesso antes de iniciar a publicação e, em terminal interativo, pode abrir o fluxo de autorização.

### Login nos serviços web

Faça login uma vez em perfis separados:

```bash
python -m examflow login all
python -m examflow login claude
python -m examflow login chatgpt
python -m examflow login gemini
```

Cada perfil fica em `data/profiles/`. Use contas apropriadas e mantenha as sessões privadas. Se um login expirar, repita o comando do serviço.

### Diagnóstico inicial

```bash
python -m examflow doctor
python -m examflow doctor --web
python -m examflow doctor --web --live
python -m examflow probe claude
python -m examflow probe chatgpt
python -m examflow probe gemini
python -m examflow models
```

`doctor` verifica dependências, navegador, ambiente gráfico, chave API, credenciais, token, configuração do Forms e prompts dos níveis. `--web` abre os perfis e verifica seletores; `--live` permite verificações que interagem com a página. `probe` exibe o que foi detectado e salva uma captura em `data/shots/`. `models` lista os modelos acessíveis pela API Gemini; confirme no AI Studio quais têm cotas adequadas antes de configurar `gemini.tiers`.

## Definir uma prova

Copie um YAML existente em `exams/` e altere seus campos. O arquivo deve conter `nome`, `materia` e `nivel`; `observacoes` é opcional e pode orientar o planejamento. O nível precisa corresponder a uma configuração em `config.yaml`/registro de níveis e a um prompt de planejamento existente em `prompts/`.

Exemplo de estrutura:

```yaml
nome: HTML5 Básico
materia: HTML5
nivel: basico
observacoes:
  # orientações específicas ao planejamento
```

Os campos e observações efetivamente aceitos são interpretados por `examflow.config` e pelo `PromptStore`. Consulte provas existentes como referência.

## Executar

```bash
python -m examflow run exams/html_basico.yaml
```

A execução cria ou recupera o estado da prova, gera o plano caso ainda não exista, prepara o formulário, processa questões pendentes e publica as aprovadas. Rodar novamente o mesmo arquivo retoma o trabalho.

### Opções de execução

| Opção | Comportamento |
|---|---|
| `--limit N` | Processa no máximo N questões nesta execução |
| `--only q001,q007` | Restringe a execução aos IDs indicados |
| `--no-wait` | Não aguarda cotas/limites; encerra deixando estado retomável |
| `--no-interactive` | Não solicita decisões pelo terminal; incidentes ficam para resolução posterior |
| `--dry-run` | Usa serviços simulados e armazenamento separado `data/dryrun`; não acessa navegador/API/Forms reais |
| `--fresh` | Com `--dry-run`, remove o estado simulado anterior antes de começar |

Exemplos:

```bash
python -m examflow run exams/html_basico.yaml --limit 2
python -m examflow run exams/html_basico.yaml --only q003,q008
python -m examflow run exams/html_basico.yaml --no-wait --no-interactive
python -m examflow run exams/html_basico.yaml --dry-run --fresh
```

`--limit` e `--only` são filtros desta execução, não apagam nem alteram o plano. Questões fora do filtro permanecem no banco.

## Comandos de operação e diagnóstico

Todos os comandos aceitam `--config caminho/config.yaml` antes do subcomando, se a configuração estiver em outro local.

| Comando | Uso |
|---|---|
| `status <prova.yaml>` | Mostra estado da prova, questões e bloqueios/cotas relevantes |
| `incidents` | Lista incidentes abertos para intervenção |
| `resolve <id> --action ...` | Registra a resolução de um incidente |
| `review <prova.yaml>` | Lista questões que excederam o ciclo de revisão |
| `review <prova.yaml> <qid> --accept` | Aceita a versão pendente e encaminha para publicação |
| `review <prova.yaml> <qid> --retry` | Reinicia a questão do zero |
| `review <prova.yaml> <qid> --skip` | Marca a questão como ignorada |
| `export <prova.yaml>` | Exporta o estado e as versões finais para JSON |
| `remove <prova.yaml> --yes` | Remove os dados locais da prova, sem excluir o Google Forms |
| `login [claude\|chatgpt\|gemini\|all]` | Abre perfis para login |
| `auth-google` | Autoriza/renova Google Forms e Drive |
| `doctor [--web] [--live]` | Verifica ambiente, configuração e seletores |
| `probe <serviço>` | Inspeciona a página e salva screenshot |
| `models` | Lista modelos acessíveis pela Gemini API |

### Resolver incidentes

```bash
python -m examflow incidents
python -m examflow resolve 12 --action retry
python -m examflow resolve 12 --action paste --file resposta.txt
python -m examflow resolve 12 --action reread
python -m examflow resolve 12 --action skip
python -m examflow resolve 12 --action accept
python -m examflow resolve 12 --action abort
```

Ações disponíveis dependem do tipo de incidente. `retry` tenta novamente após você corrigir a causa; `paste` usa a resposta manual em `resposta.txt` ou no arquivo indicado; `reread` reaproveita a resposta que está na conversa aberta; `skip` registra a questão como `SKIPPED`; `accept` aceita a versão atual quando permitido; `abort` interrompe. O incidente contém `README.md`, prompt, resposta bruta, última versão e screenshot quando aplicável. Leia o guia do incidente antes de decidir.

### Questões puladas, pendentes ou interrompidas

- **SKIPPED:** não é processada automaticamente. Para recuperá-la, use a intervenção prevista no incidente ou revise o estado antes de iniciar outra execução. Não altere o banco manualmente sem backup.
- **NEEDS_REVIEW:** liste com `review <prova.yaml>`, decida `--accept`, `--retry` ou `--skip` e depois rode `run` para aplicar a decisão.
- **PAUSED_TIME:** aguarde o horário informado ou rode novamente mais tarde. `--no-wait` encerra sem aguardar.
- **PAUSED_HUMAN / incidentes abertos:** resolva com `incidents` e `resolve`, depois rode novamente.
- **PENDING/RUNNING:** uma nova execução retoma com os checkpoints persistidos; se houver estado inconsistente, investigue `status`, incidentes e logs antes de resetar.

Não use `--only` para recuperar uma questão sem verificar seu status e incidente; o filtro apenas seleciona IDs e não substitui a resolução registrada.

## Testes e ensaio

```bash
pytest
pytest -q
pytest tests/test_graph.py
pytest tests/test_rescue.py -q
python -m examflow run exams/html_basico.yaml --dry-run --fresh
```

`pytest` executa a suíte local. O `dry-run` usa chats, Gemini e Forms falsos; é um ensaio do fluxo, não valida login, seletores ou publicação no Google real.

## Banco de dados, backups e manutenção

Os dados persistentes ficam em `data/` (ou no diretório definido em `paths.data_dir`):

- `state.db`: estado de provas, questões, incidentes, cache, cotas, eventos e uso de tokens.
- `checkpoints_plan.db` e `checkpoints_questions.db`: checkpoints LangGraph, necessários para retomada.
- `profiles/`: sessões Chrome; não são banco, mas contêm credenciais/sessões.
- `incidents/`, `shots/`, exportações: artefatos de diagnóstico e saída.

### Backup seguro

Faça backup com a automação parada, copiando a pasta de dados e `config.yaml`, `.env` e `secrets/` para um local protegido. Os arquivos de segredo e perfis de navegador contêm credenciais; restrinja permissões e não os envie a terceiros. Para backup consistente de SQLite, prefira parar o programa e copiar os bancos juntos. Um backup mínimo para recuperar progresso inclui `state.db` e ambos os arquivos de checkpoint; preserve também os perfis se quiser evitar novos logins. O arquivo de prova e prompts/configuração usados devem acompanhar o backup para reproduzir o contexto.

```bash
# com a automação parada
mkdir -p backups
cp -a data config.yaml exams prompts .env secrets backups/
```

Ajuste o destino e mantenha cópias em outro dispositivo/local seguro. Teste periodicamente se o backup pode ser restaurado. Para descartar provas específicas antes do backup, use o comando `remove`.

### Manter o banco leve

Não apague tabelas, linhas ou arquivos SQLite enquanto a automação estiver em execução. O sistema depende de estado e checkpoints para não repetir trabalho nem duplicar publicações. Antes de qualquer limpeza:

1. Pare a automação e faça backup completo.
2. Exporte provas que deseja preservar: `python -m examflow export exams/prova.yaml`.
3. Identifique quais provas não serão mais retomadas.
4. Remova apenas o conjunto de dados de uma prova depois de confirmar que não precisa de retomada; a limpeza de banco/checkpoints não é uma operação automática documentada por comando nesta versão.
5. Preserve incidentes úteis para auditoria e remova screenshots/artefatos antigos apenas após revisar sua utilidade.

O cache Gemini reduz chamadas repetidas e é armazenado no SQLite; removê-lo pode aumentar consumo de cota. Logs de eventos, uso e incidentes também servem ao diagnóstico. Evite limpeza indiscriminada.

## Configuração e manutenção recorrente

- **Cotas Gemini:** revise `gemini.tiers` e disponibilidade de modelos regularmente; `models` ajuda a listar, mas não confirma cota gratuita.
- **OAuth:** tokens em modo Teste podem exigir autorização a cada sete dias; rode `auth-google` quando indicado.
- **Login web:** renove sessões expiradas via `login`.
- **Seletores:** interfaces dos serviços mudam. Quando um seletor falhar, rode `doctor --web`, `probe` e ajuste `services.*.selectors` no `config.yaml`.
- **Prompts e níveis:** alterações em `prompts/` e no registro de níveis mudam o conteúdo/escopo produzido. Mantenha versões de controle.
- **Dependências:** atualize em ambiente virtual e execute testes antes de usar em produção.

## Problemas frequentes

| Sintoma | Diagnóstico/ação |
|---|---|
| Chrome não inicia ou porta CDP ocupada | `doctor`; confira `browser.chrome_path`, feche Chrome aberto com o mesmo perfil e tente novamente |
| Login/captcha | `login <serviço>`; resolva na janela e rode novamente |
| Seletor não encontrado | `probe <serviço>`, `doctor --web`, screenshot em `data/shots`, revise `config.yaml` |
| Limite do chat/API | `status`; aguarde horário de retomada ou use `run --no-wait` e retome depois |
| JSON inválido | veja incidente; use `paste` com resposta corrigida ou `retry` |
| Gemini API indisponível | confirme `.env`, modelos/cotas; o fluxo pode seguir sem reparo/resgate |
| Forms sem autorização | `auth-google`, depois `run` |
| Forms rejeita item | leia incidente e a questão exportada; resolva e retome |
| Questão reprovada repetidamente | `review`; aceite, reinicie ou pule conscientemente |
| Questão não aparece no Forms | `status`, `incidents`, confira `item_ids`/estado; retome após resolver incidente. O sistema verifica itens existentes para evitar duplicação |

## Google Forms: comportamento e limites

Os tipos suportados são múltipla escolha, seleção múltipla, verdadeiro/falso, relacionar colunas e ordenar elementos. O tipo ordenar elementos é marcado com aviso de incompatibilidade e não publicado como questão normal. A apresentação, embaralhamento, pontuação e feedback são construídos em `examflow/forms_build.py`; o cliente mantém marcadores/seções e insere questões respeitando a ordem planejada. A API pode não suportar todas as opções de grade ou pontuação; avisos são exibidos e alguns recursos têm fallback.

O Forms API não aplica estilização Markdown. Destaques podem permanecer como `**`, `*` e `***` para ajuste manual no formulário.

## Segurança

Não compartilhe `secrets/`, `.env`, `data/profiles/`, tokens, capturas ou incidentes sem revisar e remover informações sensíveis. Use contas dedicadas e proteja backups.
