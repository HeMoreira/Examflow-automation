# examflow — prova completa do plano ao Google Forms
 
Fluxo: **Claude (plano)** → divide em questões → **ChatGPT (cria)** ⇄ **Gemini web (valida)** → **Google Forms**.
Tudo em contas gratuitas, via navegador. A API gratuita do Gemini só é usada para reparar JSON que o código não
conseguiu consertar e, se preciso, ajustar o formato para o Forms. Estado em SQLite: pode parar e retomar de onde parou.
 
## Guia rápido (Debian, do zero)
 
1. **Pré-requisitos**
```bash
sudo apt install python3 python3-venv chromium     # ou google-chrome-stable
cd exam-automation && python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
```
   Precisa de ambiente gráfico (você faz login e resolve captchas na janela do Chrome).
2. **Chave Gemini**: crie em aistudio.google.com → `cp .env.example .env` e preencha `GEMINI_API_KEY`.
   Rode `python -m examflow models` e ajuste `gemini.tiers` em `config.yaml` (nomes e limites rpm/rpd).
3. **Google Forms/Drive** (uma vez):
   - console.cloud.google.com → novo projeto → ativar *Google Forms API* e *Google Drive API*.
   - Tela de consentimento OAuth: pode deixar em **"Teste"** e adicionar o seu e-mail em *Usuários de teste*.
     Nesse modo a autorização expira a cada 7 dias: o `run` detecta isso ao iniciar e reabre a autorização
     (com 1 conta, é só clicar em permitir). Se rodar sem terminal (cron), ele para com a instrução `auth-google`.
   - Credenciais → ID do cliente OAuth → *App para computador* → baixe como `secrets/client_secret.json`.
   - `python -m examflow auth-google` (abre o navegador para autorizar).
   - Crie um formulário-modelo no Google Forms e cole o ID (trecho da URL) em `forms.template_id` no `config.yaml`.
4. **Logins** (uma vez; contas dedicadas): `python -m examflow login all`. Abre um Chrome por serviço com perfil
   próprio em `data/profiles/`; faça login e tecle ENTER. O login persiste.
5. **Diagnóstico**: `python -m examflow doctor --web`. Se algum seletor mostrar 0, ajuste em `config.yaml > services`.
6. **Ensaio sem nada real**: `python -m examflow run exams/html_basico.yaml --dry-run --fresh`.
7. **Defina a prova** copiando `exams/html_basico.yaml` (nome, matéria, nível, observações do plano).
8. **Rodar de verdade**: `python -m examflow run exams/minha_prova.yaml`
   Para rodar sem esperar cotas (ex.: via cron): `--no-wait --no-interactive`; basta repetir depois.
## Dia a dia
| Comando | Para quê |
|---|---|
| `run <prova.yaml> [--limit N] [--only q003]` | executa/retoma |
| `status <prova.yaml>` | andamento por questão e cota Gemini |
| `incidents` / `resolve <id> --action retry\|paste\|skip\|accept\|abort [--file f]` | intervenção humana |
| `review <prova.yaml> [qid --accept\|--retry\|--skip]` | questões que estouraram as revisões |
| `export <prova.yaml>` | JSON das questões finais |
 
## Como o sistema se protege
- **JSON bagunçado**: extração tolerante (cercas ausentes/erradas, texto em volta, vírgulas, aspas); depois reparo
  programático; depois Gemini API (cache por hash); se a cota acabar, pede ao ChatGPT para reformatar.
- **Cotas/limites**: por minuto/dia da API (rodízio de modelos) e limites dos sites → pausa com horário e retoma na etapa exata.
- **Loops**: máx. de versões por questão, feedback repetido escala, erros de regra detectados localmente voltam ao
  ChatGPT sem gastar o revisor. Questões que estouram ficam `NEEDS_REVIEW` e a prova segue.
- **Intervenção humana**: login/captcha/seletor/timeout persistentes viram um incidente com guia em
  `data/incidents/<id>/README.md` (print, prompt, resposta bruta). Notificação via `notify-send`
  (ou `human.notify_command`). Resolva no terminal ou com `resolve`.
## Formatação no Forms
Segue as especificações pedidas (MC, caixas de seleção, grade para relacionar, lista suspensa com aviso para ordenar,
V/F em dupla embaralhada). A API do Forms não aplica negrito/itálico: o texto sai com `**negrito**`, `*itálico*`,
`***ambos***` para você estilizar depois.
 
## Limites conhecidos
Os seletores dos chats são estimativas e mudam; pontuação em grade e opções específicas do Forms não foram validadas
com a API real (há fallback que remove a pontuação da grade e avisa); automatizar interfaces web pode contrariar os
termos dos serviços; Claude pode converter textos longos em artefatos (o prompt pede resposta no corpo do chat).
