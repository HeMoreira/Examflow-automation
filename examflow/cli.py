"""CLI para executar e retomar provas, diagnosticar ambiente, autorizar serviços e resolver incidentes."""
from __future__ import annotations

import argparse
import importlib
import json
import shutil
import sqlite3
import sys
import time
from pathlib import Path

from .config import exam_slug, load_config, load_exam_file
from .levels import LevelRegistry
from .util import fmt_ts, truncate

SERVICES = ("claude", "chatgpt", "gemini")


def _cfg(args):
    p = Path(args.config)
    if not p.exists():
        sys.exit(f"config.yaml não encontrado em {p.resolve()}. Rode a partir da pasta do projeto ou use --config.")
    return load_config(p)


def _deps(args, cfg=None, **kw):
    """(config, dependências): reais, ou simuladas com --dry-run. build_deps ajusta a config no dry-run."""
    from .app import build_deps

    cfg = cfg or _cfg(args)
    return cfg, build_deps(cfg, dry_run=args.dry_run, **kw)


def _find_exam(d, exam: dict, not_started_msg: str = "Prova não iniciada.") -> int | None:
    """Id da prova no banco; imprime a mensagem e devolve None se ela ainda não foi iniciada."""
    eid = d.db.exam_id_by_slug(exam_slug(exam))
    if eid is None:
        print(not_started_msg)
    return eid


# ------------------------------------------------------------------------------------------------
def cmd_run(args) -> int:
    from .runner import Runner

    cfg = _cfg(args)
    exam = load_exam_file(args.exam)
    if not args.dry_run:
        _preflight_google(cfg)
    _, d = _deps(args, cfg, interactive=False if args.no_interactive else None, fresh=args.fresh)
    if args.dry_run:
        print("[dry-run] nada será enviado a navegador, API ou Google; dados em", cfg.data_dir)
    only = set(args.only.split(",")) if args.only else None
    try:
        Runner(d, exam, wait=not args.no_wait, limit=args.limit, only=only).run()
    finally:
        bm = d.extra.get("browser_manager")
        if bm:
            bm.shutdown()
    return 0


def cmd_status(args) -> int:
    _, d = _deps(args)
    eid = _find_exam(d, load_exam_file(args.exam), "Esta prova ainda não foi iniciada (rode `run`).")
    if eid is None:
        return 0
    info = d.db.exam(eid)
    print(f"Prova: {info['name']}  plano={info['plan_status']}  form_id={info.get('form_id') or '-'}")
    for q in d.db.questions(eid):
        extra = f"  ⏳ {fmt_ts(q['resume_at'])}" if q["status"] == "PAUSED_TIME" and q.get("resume_at") else ""
        note = f"  — {truncate(q['notes'], 70)}" if q.get("notes") else ""
        print(f"  {q['qid']}  {q['status']:<13} tent={q['attempts'] or 0}  {q['tipo']:<18} {truncate(q['section'], 28)}{extra}{note}")
    inc = d.db.incidents(True)
    if inc:
        print("\nIncidentes abertos:")
        for i in inc:
            print(f"  #{i['id']} {i['kind']} ({i.get('qid') or 'geral'}): {truncate(i['message'], 90)}")
    quota = d.extra.get("quota")
    if quota:
        print("\nCota Gemini API (hoje):")
        for s in quota.snapshot():
            print(f"  {s['model']:<28} {s['hoje']}/{s['rpd'] or '?'}  livre em {int(s['livre_em'])}s")
    return 0


def cmd_incidents(args) -> int:
    cfg, d = _deps(args)
    items = d.db.incidents(open_only=not args.all)
    if not items:
        print("Nenhum incidente" + ("" if args.all else " aberto") + ".")
        return 0
    for i in items:
        print(f"#{i['id']} [{i['status']}] {i['kind']}  questão={i.get('qid') or '-'}  serviço={i.get('service') or '-'}  {fmt_ts(i['created'])}")
        print(f"    {truncate(i['message'], 140)}")
        print(f"    guia: {cfg.incidents_dir / str(i['id']) / 'README.md'}")
    return 0


def cmd_resolve(args) -> int:
    _, d = _deps(args)
    try:
        res = d.human.resolve(args.id, args.action, file=args.file)
    except (ValueError, KeyError) as e:
        print(f"Erro: {e}")
        return 1
    print(f"Incidente {args.id} resolvido ({res['action']}). Rode `python -m examflow run ...` para continuar.")
    return 0


def cmd_review(args) -> int:
    cfg, d = _deps(args)
    eid = _find_exam(d, load_exam_file(args.exam))
    if eid is None:
        return 0
    pend = d.db.questions(eid, "NEEDS_REVIEW")
    if not args.qid:
        if not pend:
            print("Nenhuma questão aguardando revisão.")
        for q in pend:
            inc = q.get("incident_id")
            print(f"{q['qid']}  incidente #{inc}  {truncate(q.get('notes') or '', 120)}")
            if inc:
                print(f"    leia: {cfg.incidents_dir / str(inc) / 'ultima_versao.txt'}")
        print("\nDecida com: python -m examflow review <prova.yaml> <qid> --accept | --retry | --skip   e depois rode `run`.")
        return 0
    q = d.db.question(eid, args.qid)
    if not q.get("incident_id"):
        print("Esta questão não tem incidente de revisão aberto.")
        return 1
    action = "accept" if args.accept else "retry" if args.retry else "skip" if args.skip else None
    if not action:
        print("Informe --accept, --retry ou --skip.")
        return 1
    d.human.resolve(q["incident_id"], action)
    print(f"{args.qid}: {action} registrado. Rode `run` para aplicar.")
    return 0


def _purge_exam_checkpoints(data_dir: Path, exam_id: int) -> int:
    """Apaga checkpoints LangGraph apenas dos threads pertencentes à prova."""
    removed = 0
    targets = (
        (data_dir / "checkpoints_plan.db", f"plan:{exam_id}", None),
        (data_dir / "checkpoints_questions.db", None, f"{exam_id}:"),
    )
    for path, exact, prefix in targets:
        if not path.is_file():
            continue
        conn = sqlite3.connect(path)
        try:
            with conn:
                tables = [r[0] for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
                for table in tables:
                    columns = {r[1] for r in conn.execute(f'PRAGMA table_info("{table.replace(chr(34), chr(34)*2)}")')}
                    if "thread_id" not in columns:
                        continue
                    quoted = '"' + table.replace('"', '""') + '"'
                    if exact is not None:
                        cur = conn.execute(f"DELETE FROM {quoted} WHERE thread_id=?", (exact,))
                    else:
                        cur = conn.execute(
                            f"DELETE FROM {quoted} WHERE substr(thread_id,1,?)=?",
                            (len(prefix), prefix))
                    removed += max(cur.rowcount, 0)
            conn.execute("VACUUM")
        finally:
            conn.close()
    return removed


def cmd_remove(args) -> int:
    """Remove os dados locais de uma prova; nunca chama a API do Google Forms."""
    cfg = _cfg(args)
    from .db import DB

    exam = load_exam_file(args.exam)
    db = DB(cfg.data_dir / "state.db")
    eid = db.exam_id_by_slug(exam_slug(exam))
    if eid is None:
        db.conn.close()
        print("Esta prova não existe no banco; nada foi removido.")
        return 0
    if not args.yes:
        db.conn.close()
        print("Operação destrutiva cancelada. Para confirmar, acrescente --yes.")
        return 1

    slug = exam_slug(exam)
    incident_ids = [i["id"] for i in db.incidents(open_only=False) if i.get("exam_id") == eid]
    checkpoint_rows = _purge_exam_checkpoints(cfg.data_dir, eid)
    for incident_id in incident_ids:
        shutil.rmtree(cfg.incidents_dir / str(incident_id), ignore_errors=True)
    exam_dir = cfg.data_dir / slug
    shutil.rmtree(exam_dir, ignore_errors=True)
    db.delete_exam(eid)
    db.conn.execute("VACUUM")
    db.conn.close()
    print(f"Prova '{exam['nome']}' removida dos arquivos locais.")
    print(f"  Registros SQLite: prova, questões, incidentes e eventos associados.")
    print(f"  Incidentes/artefatos removidos: {len(incident_ids)} diretório(s).")
    print(f"  Checkpoints LangGraph removidos: {checkpoint_rows} registro(s).")
    print("  Dados globais (cotas, cache, perfis e outras provas) foram preservados.")
    print("  O formulário no Google Forms/Drive não foi alterado.")
    print("Agora você pode executar o mesmo arquivo YAML novamente; o nome será reutilizado.")
    return 0


def cmd_export(args) -> int:
    cfg, d = _deps(args)
    exam = load_exam_file(args.exam)
    eid = _find_exam(d, exam)
    if eid is None:
        return 0
    qs = d.db.questions(eid)
    out = cfg.data_dir / exam_slug(exam) / "export.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps([{k: q[k] for k in ("qid", "section", "tipo", "status", "spec", "final", "item_ids")} for q in qs],
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Exportado: {out}")
    return 0


def cmd_login(args) -> int:
    from .browser import BrowserManager, ChatPool
    from .errors import CaptchaDetected, LoginRequired

    cfg = _cfg(args)
    bm = BrowserManager(cfg)
    pool = ChatPool(cfg, bm)
    targets = SERVICES if args.service == "all" else (args.service,)
    try:
        for s in targets:
            sc = bm.svc(s)
            print(f"\n=== {s}: abrindo o Chrome do perfil '{sc.get('profile', s)}' ===")
            bm.launch_chrome(s, sc.get("login_url") or sc["start_url"])
            print("Na janela que abriu: faça login na conta DEDICADA a este serviço (inclua verificação em duas etapas).")
            print("O login fica salvo nesse perfil; você só precisa fazer isso uma vez.")
            input("Quando o chat estiver aberto e utilizável, pressione ENTER aqui… ")
            page = pool._page(s, "login-check", None)
            try:
                pool.ensure_logged(s, page)
                print(f"OK: sessão ativa em {s}.")
            except (LoginRequired, CaptchaDetected) as e:
                print(f"Ainda não detectei a sessão ({e}). Se a página está logada, ajuste os seletores em config.yaml "
                      f"(services.{s}.selectors.logged_in) e rode `doctor --web`.")
            finally:
                pool.close(s, "login-check")
    finally:
        bm.shutdown()
    return 0


def _google_authorize(cfg) -> bool:
    from .forms_client import SCOPES
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        print("Instale as dependências: pip install -r requirements.txt")
        return False
    secret = cfg.secrets_dir / "client_secret.json"
    if not secret.exists():
        print(f"Falta {secret}. Veja a seção 'Google' do README (credencial OAuth do tipo 'App para computador').")
        return False
    flow = InstalledAppFlow.from_client_secrets_file(str(secret), SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent")
    (cfg.secrets_dir / "token.json").write_text(creds.to_json())
    print("Autorização salva em secrets/token.json (no modo de teste vale 7 dias).")
    return True


def cmd_auth_google(args) -> int:
    return 0 if _google_authorize(_cfg(args)) else 1


def _preflight_google(cfg) -> None:
    """Antes de rodar: se o token do Google expirou (modo de teste = 7 dias), renova agora, não no meio da prova."""
    from .errors import FormsAuthError
    from .forms_client import GoogleFormsClient
    try:
        GoogleFormsClient(cfg).check_access(cfg.get("forms.template_id") or None)
    except FormsAuthError as e:
        print(f"Autorização do Google inválida/expirada: {e}")
        if sys.stdin.isatty():
            print("Abrindo o navegador para autorizar de novo…")
            if _google_authorize(cfg):
                return
        sys.exit("Rode `python -m examflow auth-google` e depois `run` novamente.")


def cmd_probe(args) -> int:
    """Mostra o que o robô enxerga na página do serviço (para ajustar seletores/login sem adivinhar)."""
    from .browser import BrowserManager, ChatPool

    cfg = _cfg(args)
    bm = BrowserManager(cfg)
    pool = ChatPool(cfg, bm)
    try:
        page = pool._page(args.service, "probe", None)
        time.sleep(4)
        info = pool.probe(args.service, page)
        for k, v in info.items():
            print(f"{k}:" if isinstance(v, list) else f"{k}: {v}")
            if isinstance(v, list):
                for line in v or ["  (nenhum seletor configurado)"]:
                    print("   ", line)
        shot = cfg.shots_dir / f"probe_{args.service}.png"
        page.screenshot(path=str(shot))
        print(f"\nPrint salvo em {shot}")
        try:
            pool.ensure_logged(args.service, page)
            print("Resultado: sessão detectada como ATIVA.")
        except Exception as e:  # noqa: BLE001
            print(f"Resultado: {type(e).__name__}: {str(e)[:300]}")
    finally:
        bm.shutdown()
    return 0


def cmd_models(args) -> int:
    from .app import build_deps

    d = build_deps(_cfg(args))
    try:
        for name in d.gemini.list_models():
            print(name)
    except Exception as e:  # noqa: BLE001
        print(f"Não foi possível listar modelos: {e}")
        return 1
    print("\nConfirme no Google AI Studio quais têm camada gratuita e ajuste gemini.tiers em config.yaml.")
    return 0


def cmd_doctor(args) -> int:
    cfg = _cfg(args)
    ok = True

    def line(good: bool, msg: str, fix: str = "") -> None:
        nonlocal ok
        ok &= good
        print(("  ✔ " if good else "  ✘ ") + msg + (f"\n      → {fix}" if (fix and not good) else ""))

    print("Dependências Python")
    for mod in ("langgraph", "pydantic", "yaml", "json_repair", "playwright", "google.genai", "googleapiclient",
                "google_auth_oauthlib"):
        try:
            importlib.import_module(mod)
            line(True, mod)
        except ImportError:
            line(False, mod, "pip install -r requirements.txt")
    print("\nAmbiente")
    chrome = next((shutil.which(n) for n in ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser")), None)
    line(bool(cfg.get("browser.chrome_path") or chrome), f"Chrome/Chromium: {cfg.get('browser.chrome_path') or chrome}",
         "sudo apt install chromium   (ou instale o google-chrome-stable)")
    import os
    line(bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")), "ambiente gráfico (DISPLAY/WAYLAND)",
         "O Chrome precisa de janela visível para login e verificação humana")
    line(bool(cfg.env("GEMINI_API_KEY")), "GEMINI_API_KEY definida", "copie .env.example para .env e preencha")
    line((cfg.secrets_dir / "client_secret.json").exists(), "secrets/client_secret.json", "veja README > Google")
    line((cfg.secrets_dir / "token.json").exists(), "secrets/token.json (autorizado)", "python -m examflow auth-google")
    tpl = cfg.get("forms.template_id")
    line(bool(tpl), "forms.template_id configurado", "cole o ID do formulário-modelo em config.yaml (recomendado)")
    if (cfg.secrets_dir / "token.json").exists():
        try:
            from .forms_client import GoogleFormsClient
            for m in GoogleFormsClient(cfg).check_access(tpl or None):
                line(True, m)
        except Exception as e:  # noqa: BLE001
            line(False, f"acesso ao Google: {e}", "python -m examflow auth-google")
    print("\nNíveis de prova (prompt de plano de cada um)")
    for level in LevelRegistry.from_cfg(cfg).all():  # informativo: um nível sem prompt só fica indisponível
        have = (cfg.prompts_dir / level.plan_prompt).is_file()
        print(f"  {'✔' if have else '–'} {level.key}: prompts/{level.plan_prompt}" + ("" if have else "  (ainda não existe: nível indisponível)"))
    if args.web:
        from .browser import BrowserManager, ChatPool
        bm = BrowserManager(cfg)
        pool = ChatPool(cfg, bm)
        print("\nSeletores nas páginas (abre os Chromes dos perfis)")
        try:
            for s in SERVICES:
                try:
                    res = pool.check_selectors(s, live=getattr(args, "live", False))
                    for k, v in res.items():
                        good = v.startswith(("ok", "pulado", "aviso"))
                        line(good, f"{s}.{k}: {v}",
                             f"ajuste services.{s}.selectors.{k} em config.yaml" if k not in ("login", "extração")
                             else (f"python -m examflow login {s}" if k == "login" else "ajuste selectors.assistant"))
                except Exception as e:  # noqa: BLE001
                    line(False, f"{s}: {e}")
        finally:
            bm.shutdown()
    print("\n" + ("Tudo certo." if ok else "Há pendências acima."))
    return 0 if ok else 1


# ------------------------------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="examflow", description="Automação do fluxo de criação de provas.")
    ap.add_argument("--config", default="config.yaml")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_, exam=False):
        p = sub.add_parser(name, help=help_)
        if exam:
            p.add_argument("exam", help="arquivo da prova (exams/*.yaml)")
        p.add_argument("--dry-run", action="store_true", help="usa dados simulados (sem navegador/API/Google)")
        p.set_defaults(fn=fn)
        return p

    p = add("run", cmd_run, "executa/retoma a prova", exam=True)
    p.add_argument("--no-wait", action="store_true", help="não espera cotas/limites: encerra e deixa para retomar depois")
    p.add_argument("--no-interactive", action="store_true", help="não pergunta no terminal; apenas abre incidentes")
    p.add_argument("--limit", type=int, help="processa no máximo N questões nesta execução")
    p.add_argument("--only", help="qids separados por vírgula (ex.: q001,q007)")
    p.add_argument("--fresh", action="store_true", help="(dry-run) apaga o estado simulado antes")
    add("status", cmd_status, "mostra o andamento", exam=True)
    add("export", cmd_export, "exporta as questões finais em JSON", exam=True)
    p = sub.add_parser("remove", help="remove os dados locais de uma prova para recomeçar")
    p.add_argument("exam", help="arquivo da prova (exams/*.yaml)")
    p.add_argument("--yes", action="store_true", help="confirma a remoção permanente dos dados locais")
    p.set_defaults(fn=cmd_remove, dry_run=False)
    p = add("review", cmd_review, "decide sobre questões que excederam as revisões", exam=True)
    p.add_argument("qid", nargs="?")
    p.add_argument("--accept", action="store_true")
    p.add_argument("--retry", action="store_true")
    p.add_argument("--skip", action="store_true")
    p = add("incidents", cmd_incidents, "lista incidentes que precisam de você")
    p.add_argument("--all", action="store_true")
    p = add("resolve", cmd_resolve, "resolve um incidente")
    p.add_argument("id", type=int)
    p.add_argument("--action", required=True, choices=["retry", "paste", "reread", "skip", "accept", "abort"])
    p.add_argument("--file", help="arquivo com a resposta (para --action paste)")
    p = add("login", cmd_login, "abre o Chrome do serviço para login manual (uma vez)")
    p.add_argument("service", choices=[*SERVICES, "all"])
    p = add("probe", cmd_probe, "mostra o que o robô enxerga na página de um serviço")
    p.add_argument("service", choices=SERVICES)
    add("auth-google", cmd_auth_google, "autoriza o acesso ao Google Forms/Drive")
    add("models", cmd_models, "lista modelos disponíveis na API Gemini")
    p = add("doctor", cmd_doctor, "diagnostica o ambiente")
    p.add_argument("--web", action="store_true", help="também testa os seletores nas páginas")
    p.add_argument("--live", action="store_true", help="envia um prompt curto a cada serviço para validar stop/assistant/extração (gasta 1 mensagem por serviço)")

    args = ap.parse_args(argv)
    return int(args.fn(args) or 0)