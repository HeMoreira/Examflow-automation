"""Camada de navegador.
 
Cada serviço (Claude, ChatGPT, Gemini) usa um Chrome REAL com perfil dedicado e porta de depuração própria.
O Playwright apenas se anexa (connect_over_cdp) a esse Chrome. Vantagens: o Google não bloqueia o login (o Chrome
não é lançado como "automatizado"), a sessão persiste entre execuções e cada conta fica isolada das demais
(o equivalente prático da guia privativa). Cada pedido usa uma NOVA ABA que é fechada no fim."""
from __future__ import annotations
 
import json
import re
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path
 
from .errors import (CaptchaDetected, LoginRequired, ResponseTimeout, SelectorFailed, WebLimitReached)
from .util import jitter_sleep, now
 
DEFAULT_LIMIT_PATTERNS = [
    r"you(?:'|’)?ve (?:reached|hit) (?:your|the) .{0,40}limit", r"usage limit", r"message limit",
    r"limit(?:e)? (?:de uso|de mensagens).{0,40}(?:atingid|alcan[çc]ad)", r"voc[êe] atingiu o limite",
    r"atingiu o limite", r"reached (?:the|your) (?:daily|hourly)? ?limit", r"try again (?:later|in|after)",
    r"tente novamente (?:mais tarde|em|ap[óo]s)", r"too many requests", r"muitas solicita[çc][õo]es",
]
DEFAULT_CAPTCHA_PATTERNS = [r"verify you are human", r"verifique que voc[êe] [ée] humano", r"confirme que voc[êe] [ée] humano",
                            r"captcha", r"just a moment", r"checking your browser", r"unusual activity", r"atividade incomum"]
 
 
def _port_alive(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1.5) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False
 
 
class BrowserManager:
    def __init__(self, cfg):
        self.cfg = cfg
        self._pw = None
        self._browsers: dict[str, object] = {}
 
    # ---------- Chrome ----------
    def chrome_binary(self) -> str:
        custom = self.cfg.get("browser.chrome_path")
        if custom:
            return str(custom)
        for name in ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser", "chrome"):
            p = shutil.which(name)
            if p:
                return p
        raise SelectorFailed("Chrome/Chromium não encontrado. Instale (sudo apt install chromium ou google-chrome-stable) "
                             "ou defina browser.chrome_path em config.yaml.")
 
    def svc(self, service: str) -> dict:
        s = self.cfg.get(f"services.{service}")
        if not s:
            raise KeyError(f"serviço '{service}' não configurado em config.yaml")
        return s
 
    def profile_dir(self, service: str) -> Path:
        d = self.cfg.profiles_dir / str(self.svc(service).get("profile", service))
        d.mkdir(parents=True, exist_ok=True)
        return d
 
    def launch_chrome(self, service: str, url: str | None = None) -> None:
        port = int(self.svc(service)["cdp_port"])
        if _port_alive(port):
            return
        cmd = [self.chrome_binary(), f"--remote-debugging-port={port}", f"--user-data-dir={self.profile_dir(service)}",
               "--no-first-run", "--no-default-browser-check", "--password-store=basic",
               "--window-size=1200,900", url or self.svc(service)["start_url"]]
        for extra in self.cfg.get("browser.chrome_args", []) or []:
            cmd.insert(-1, str(extra))
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        for _ in range(80):
            if _port_alive(port):
                return
            time.sleep(0.5)
        raise SelectorFailed(f"O Chrome do serviço '{service}' não abriu a porta de depuração {port}. "
                             "Há uma janela com o mesmo perfil já aberta? Feche-a e tente de novo.", service)
 
    def _playwright(self):
        if self._pw is None:
            try:
                from playwright.sync_api import sync_playwright
            except ImportError as e:  # pragma: no cover
                raise SelectorFailed("Playwright não instalado: pip install -r requirements.txt") from e
            self._pw = sync_playwright().start()
        return self._pw
 
    def context(self, service: str):
        self.launch_chrome(service)
        port = int(self.svc(service)["cdp_port"])
        br = self._browsers.get(service)
        try:
            if br is None or not br.is_connected():
                br = self._playwright().chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
                self._browsers[service] = br
            return br.contexts[0] if br.contexts else br.new_context()
        except Exception as e:  # noqa: BLE001
            self._browsers.pop(service, None)
            raise SelectorFailed(f"Não consegui conectar ao Chrome de '{service}': {e}", service) from e
 
    def new_page(self, service: str):
        ctx = self.context(service)
        page = ctx.new_page()
        page.set_default_timeout(int(self.cfg.get("browser.default_timeout_ms", 30000)))
        return page
 
    def shutdown(self) -> None:
        for br in list(self._browsers.values()):
            try:
                br.close()  # só desconecta; o Chrome (e o login) continuam abertos
            except Exception:  # noqa: BLE001
                pass
        self._browsers.clear()
        if self._pw:
            try:
                self._pw.stop()
            except Exception:  # noqa: BLE001
                pass
            self._pw = None
 
 
class ChatPool:
    """Abas por (serviço, chave). Uma chave = uma conversa que permanece aberta entre revisões."""
 
    def __init__(self, cfg, bm: BrowserManager, sleeper=time.sleep):
        self.cfg, self.bm, self.sleep = cfg, bm, sleeper
        self.pages: dict[tuple[str, str], object] = {}
        self.held: set[tuple[str, str]] = set()   # abas que ficam abertas para você continuar à mão
 
    # ---------- util ----------
    def _sc(self, service: str) -> dict:
        return self.bm.svc(service)
 
    @staticmethod
    def _sel(sc: dict, name: str) -> str:
        v = sc.get("selectors", {}).get(name) or []
        return ", ".join(v) if isinstance(v, list) else str(v)
 
    def _delay(self, lo: float = 0.4, hi: float = 1.3) -> None:
        d = self.cfg.get("browser.delays", {}) or {}
        jitter_sleep(float(d.get("min", lo)), float(d.get("max", hi)), self.sleep)
 
    def _shot(self, page, service: str) -> str | None:
        try:
            p = self.cfg.shots_dir / f"{service}-{int(now())}.png"
            page.screenshot(path=str(p), full_page=False)
            return str(p)
        except Exception:  # noqa: BLE001
            return None
 
    def _body(self, page, n: int = 6000) -> str:
        try:
            return page.inner_text("body")[:n].lower()
        except Exception:  # noqa: BLE001
            return ""
 
    # ---------- abas ----------
    def _page(self, service: str, key: str, url: str | None):
        k = (service, key)
        pg = self.pages.get(k)
        if pg is not None:
            try:
                if not pg.is_closed():
                    return pg
            except Exception:  # noqa: BLE001
                pass
        pg = self.bm.new_page(service)
        self.pages[k] = pg
        sc = self._sc(service)
        try:
            pg.goto(url or sc["start_url"], wait_until="domcontentloaded", timeout=60000)
            try:
                pg.wait_for_load_state("networkidle", timeout=15000)
            except Exception:  # noqa: BLE001
                pass
        except Exception as e:  # noqa: BLE001
            raise SelectorFailed(f"não consegui abrir {url or sc['start_url']}: {e}", service, self._shot(pg, service)) from e
        return pg
 
    def close(self, service: str, key: str) -> None:
        pg = self.pages.pop((service, key), None)
        if pg is not None:
            try:
                pg.close()
            except Exception:  # noqa: BLE001
                pass
 
    def close_key(self, key: str) -> None:
        for (svc, k) in list(self.pages):
            if k == key or k.startswith(key + ":"):
                self.close(svc, k)
 
    def hold(self, service: str, key: str) -> None:
        """Mantém a aba aberta mesmo quando a execução terminar (para você ajustar a conversa manualmente)."""
        self.held.add((service, key))
 
    def release(self, service: str, key: str) -> None:
        self.held.discard((service, key))
        self.close(service, key)
 
    def close_all(self) -> None:
        for (svc, k) in list(self.pages):
            if (svc, k) not in self.held:
                self.close(svc, k)
 
    def read_last(self, service: str, key: str) -> str:
        """Relê a última resposta da conversa que ficou aberta (sem enviar nada, sem gastar cota)."""
        sc = self._sc(service)
        page = self.pages.get((service, key))
        try:
            if page is not None and page.is_closed():
                page = None
        except Exception:  # noqa: BLE001
            page = None
        if page is None:  # processo novo: procura a aba da conversa no Chrome do serviço
            pat = str(sc.get("conversation_url_contains", "/chat/"))
            cands = [pg for pg in self.bm.context(service).pages if pat in (pg.url or "")]
            if not cands:
                raise SelectorFailed(f"não achei uma conversa aberta em {service}; use 'paste'", service)
            page = cands[-1]
            self.pages[(service, key)] = page
        txt = self._extract(page, sc)
        if not txt.strip():
            raise SelectorFailed(f"a conversa aberta em {service} não tem resposta legível; use 'paste'", service,
                                 self._shot(page, service))
        return txt
 
 
    # ---------- login ----------
    @staticmethod
    def _sels(sc: dict, name: str) -> list[str]:
        v = sc.get("selectors", {}).get(name) or []
        return [str(x) for x in v] if isinstance(v, list) else [str(v)]
 
    @staticmethod
    def _any_visible(page, sels: list[str]) -> str | None:
        """Devolve o seletor que tem ALGUM elemento visível (não só o primeiro, que pode ser um campo oculto)."""
        for sel in sels:
            try:
                loc = page.locator(sel)
                for i in range(min(loc.count(), 8)):
                    if loc.nth(i).is_visible():
                        return sel
            except Exception:  # noqa: BLE001
                continue
        return None
 
    def probe(self, service: str, page) -> dict:
        """Diagnóstico do que o robô enxerga na página aberta (usado por ensure_logged e pelo comando probe)."""
        sc = self._sc(service)
        out = {"url": page.url, "titulo": page.title()}
        for name in ("logged_out", "logged_in", "input", "send", "stop", "assistant"):
            sels = self._sels(sc, name)
            res = []
            for sel in sels:
                try:
                    loc = page.locator(sel)
                    n = loc.count()
                    vis = sum(1 for i in range(min(n, 8)) if loc.nth(i).is_visible())
                    res.append(f"{sel} -> {n} encontrado(s), {vis} visível(is)")
                except Exception as e:  # noqa: BLE001
                    res.append(f"{sel} -> erro: {e}")
            out[name] = res
        return out
 
    def ensure_logged(self, service: str, page) -> None:
        sc = self._sc(service)
        in_sels = self._sels(sc, "logged_in") or self._sels(sc, "input")
        out_sels = self._sels(sc, "logged_out")
        timeout = float(self.cfg.get("browser.login_check_seconds", 15))
        end = time.time() + timeout
        found_in = None
        while time.time() < end:
            # sinal positivo de "deslogado" (botão Entrar/Cadastrar) vence: alguns sites mostram o campo de texto
            # mesmo para visitantes sem conta.
            if out_sels and self._any_visible(page, out_sels):
                break
            found_in = self._any_visible(page, in_sels)
            if found_in:
                return
            time.sleep(0.7)
        body = self._body(page)
        shot = self._shot(page, service)
        pats = self.cfg.get("browser.captcha_patterns") or DEFAULT_CAPTCHA_PATTERNS
        if any(re.search(p, body, re.I) for p in pats):
            raise CaptchaDetected(f"verificação anti-robô em {service}", service, shot)
        self._prefill_email(page, service)
        try:
            info = json.dumps(self.probe(service, page), ensure_ascii=False)[:1200]
        except Exception:  # noqa: BLE001
            info = ""
        why = "botão de login visível na página" if (out_sels and self._any_visible(page, out_sels)) else \
            "nenhum seletor de 'logado' ficou visível"
        raise LoginRequired(f"sem sessão ativa em {service} (perfil '{sc.get('profile', service)}'): {why}. {info}",
                            service, shot)
 
    def _prefill_email(self, page, service: str) -> None:
        email = self.cfg.env(f"{service.upper()}_EMAIL")
        if not email:
            return
        try:
            loc = page.locator("input[type=email], input[name=email], input[autocomplete=username]").first
            if loc.count():
                loc.fill(email)
        except Exception:  # noqa: BLE001  (conveniência: nunca é essencial)
            pass
 
    # ---------- limites ----------
    def _limit_error(self, page, service: str, shot: str | None):
        body = self._body(page)
        pats = self._sc(service).get("limit_patterns") or DEFAULT_LIMIT_PATTERNS
        for p in pats:
            m = re.search(p, body, re.I)
            if m:
                wait = float(self.cfg.get("browser.web_limit_default_wait_minutes", 60)) * 60
                tail = body[m.start(): m.start() + 300]
                h = re.search(r"(\d+)\s*(?:hours?|horas?|h\b)", tail)
                mi = re.search(r"(\d+)\s*(?:minutes?|minutos?|min\b)", tail)
                if h or mi:
                    wait = (int(h.group(1)) * 3600 if h else 0) + (int(mi.group(1)) * 60 if mi else 0) + 120
                return WebLimitReached(f"limite de uso atingido em {service}: «{m.group(0)}»", service, now() + wait, shot)
        return None
 
    # ---------- interação ----------
    def _count(self, page, sc: dict) -> int:
        try:
            return page.locator(self._sel(sc, "assistant")).count()
        except Exception:  # noqa: BLE001
            return 0
 
    def _fill(self, page, service: str, sc: dict, prompt: str) -> None:
        sels = self._sels(sc, "input")
        sel = ", ".join(sels)
        loc, end = None, time.time() + 20
        while loc is None and time.time() < end:
            for s in sels:
                try:
                    cand = page.locator(s)
                    for i in range(min(cand.count(), 8)):
                        if cand.nth(i).is_visible():
                            loc = cand.nth(i)
                            break
                except Exception:  # noqa: BLE001
                    pass
                if loc is not None:
                    break
            if loc is None:
                self.sleep(0.5)
        if loc is None:
            raise SelectorFailed(f"campo de texto não encontrado em {service} (seletor: {sel})", service,
                                 self._shot(page, service))
        loc.click()
        def current() -> str:
            try:
                return loc.evaluate("e => (e.value !== undefined && e.value !== null ? e.value : e.innerText) || ''")
            except Exception:  # noqa: BLE001
                return ""
 
        def enough() -> bool:
            a = re.sub(r"\s", "", current())
            b = re.sub(r"\s", "", prompt)
            return len(a) >= 0.95 * len(b)
 
        def clear() -> None:
            page.keyboard.press("Control+A")
            page.keyboard.press("Delete")
 
        mode = str(sc.get("fill_mode", "insert"))
        order = ["insert", "paste"] if mode in ("insert", "auto") else ["paste", "insert"]
        for how in order:
            clear()
            try:
                if how == "insert":
                    page.keyboard.insert_text(prompt)
                else:
                    origin = re.match(r"https?://[^/]+", page.url)
                    if origin:
                        page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=origin.group(0))
                    page.evaluate("t => navigator.clipboard.writeText(t)", prompt)
                    page.keyboard.press("Control+V")
                self.sleep(0.8)
                if enough():
                    return
            except Exception:  # noqa: BLE001
                continue
        raise SelectorFailed(f"não consegui colar o prompt em {service} (o campo não recebeu o texto completo)", service,
                             self._shot(page, service))
 
    def _send(self, page, service: str, sc: dict) -> None:
        self._delay()
        btn = self._sel(sc, "send")
        deadline = time.time() + 10
        while btn and time.time() < deadline:
            try:
                b = page.locator(btn).first
                if b.count() and b.is_visible() and b.is_enabled():
                    b.click()
                    return
            except Exception:  # noqa: BLE001
                pass
            self.sleep(0.5)
        try:
            page.keyboard.press(str(sc.get("send_key", "Enter")))
        except Exception as e:  # noqa: BLE001
            raise SelectorFailed(f"não consegui enviar a mensagem em {service}", service, self._shot(page, service)) from e
 
    def _last_text(self, page, sc: dict) -> str:
        try:
            return page.locator(self._sel(sc, "assistant")).last.inner_text()
        except Exception:  # noqa: BLE001
            return ""
 
    def _streaming(self, page, sc: dict) -> bool:
        stop = self._sel(sc, "stop")
        if not stop:
            return False
        try:
            return page.locator(stop).first.is_visible()
        except Exception:  # noqa: BLE001
            return False
 
    def _extract(self, page, sc: dict) -> str:
        last = page.locator(self._sel(sc, "assistant")).last
        try:
            blk = last.locator("[data-chatgpt-copy-code]")
            n = blk.count()
            if n:
                texts = [blk.nth(i).get_attribute("data-chatgpt-copy-code") or "" for i in range(n)]
                texts = [t for t in texts if t.strip()]
                if texts:
                    return "\n\n".join(f"```\n{t}\n```" for t in texts)
        except Exception:  # noqa: BLE001
            pass
        try:
            blocks = last.locator("pre code")
            texts = [blocks.nth(i).inner_text() for i in range(blocks.count())]
            texts = [t for t in texts if t.strip()]
            if texts:
                return "\n\n".join(f"```\n{t}\n```" for t in texts)
        except Exception:  # noqa: BLE001
            pass
        return last.inner_text()
 
    def _wait(self, page, service: str, sc: dict, n0: int) -> str:
        timeout = float(sc.get("response_timeout", 600))
        start_timeout = float(sc.get("start_timeout", 90))
        stable = float(sc.get("stable_seconds", 6))
        poll = float(self.cfg.get("browser.poll_seconds", 1.5))
        t0 = time.time()
        last_txt, last_change, started = "", time.time(), False
        while True:
            el = time.time() - t0
            if self._count(page, sc) > n0 or self._streaming(page, sc):
                started = True
            if started:
                txt = self._last_text(page, sc)
                if txt != last_txt:
                    last_txt, last_change = txt, time.time()
                elif txt.strip() and time.time() - last_change >= stable and not self._streaming(page, sc):
                    return self._extract(page, sc)
            elif el > start_timeout:
                shot = self._shot(page, service)
                lim = self._limit_error(page, service, shot)
                if lim:
                    raise lim
                raise ResponseTimeout(f"{service} não começou a responder em {int(start_timeout)}s", service, shot)
            if el > timeout:
                shot = self._shot(page, service)
                lim = self._limit_error(page, service, shot)
                if lim:
                    raise lim
                raise ResponseTimeout(f"{service} não terminou de responder em {int(timeout)}s", service, shot)
            self.sleep(poll)
 
    # ---------- API principal ----------
    def ask(self, service: str, key: str, prompt: str, url: str | None = None) -> tuple[str, str]:
        """Envia `prompt` na aba (service, key) e devolve (texto_da_resposta, url_da_conversa)."""
        sc = self._sc(service)
        page = self._page(service, key, url)
        self.ensure_logged(service, page)
        n0 = self._count(page, sc)
        self._fill(page, service, sc, prompt)
        self._send(page, service, sc)
        text = self._wait(page, service, sc, n0)
        self._delay(0.5, 1.2)
        return text, page.url
 
    # ---------- diagnóstico ----------
    def check_selectors(self, service: str, live: bool = False) -> dict[str, str]:
        sc = self._sc(service)
        page = self._page(service, "doctor", None)
        out: dict[str, str] = {}
        skip = "pulado (use --live)"
        try:
            try:
                self.ensure_logged(service, page)
                out["login"] = "ok"
            except (LoginRequired, CaptchaDetected) as e:
                out["login"] = f"FALHOU: {e}"
                return out

            if not self._any_visible(page, self._sels(sc, "input")):
                out["input"] = "FALHOU: nenhum seletor de input visível"
                return out
            prompt = ("Escreva um parágrafo de cerca de 80 palavras explicando o que é o Git."
                      if live else "ping")
            try:
                self._fill(page, service, sc, prompt)
                out["input"] = "ok"
            except SelectorFailed as e:
                out["input"] = f"FALHOU ao digitar: {e}"
                return out

            # send: só aparece/habilita com texto no campo
            send_ok, end = False, time.time() + 10
            while not send_ok and time.time() < end:
                for sel in self._sels(sc, "send"):
                    try:
                        b = page.locator(sel).first
                        if b.count() and b.is_visible() and b.is_enabled():
                            send_ok = True
                            break
                    except Exception:  # noqa: BLE001
                        pass
                if not send_ok:
                    self.sleep(0.5)
            out["send"] = "ok" if send_ok else "FALHOU: botão de enviar não ficou visível/habilitado com texto no campo"

            if not live:
                page.keyboard.press("Control+A")
                page.keyboard.press("Delete")
                out["stop"] = out["assistant"] = out["extração"] = skip
                return out

            n0 = self._count(page, sc)
            self._send(page, service, sc)
            stop_seen, t0 = False, time.time()
            started = False
            while time.time() - t0 < float(sc.get("start_timeout", 90)):
                if self._streaming(page, sc):
                    stop_seen = True
                if self._count(page, sc) > n0:
                    started = True
                    break
                self.sleep(0.2)
            if not started:
                out["assistant"] = "FALHOU: nenhuma resposta nova detectada (seletor 'assistant')"
                out["stop"] = out["extração"] = "não avaliado"
                return out
            out["assistant"] = "ok"
            try:
                text = self._wait(page, service, sc, n0)
                stop_seen = stop_seen or False
                out["extração"] = (f"ok ({len(text)} caracteres)" if text.strip()
                                   else "FALHOU: texto extraído vazio")
            except Exception as e:  # noqa: BLE001
                out["extração"] = f"FALHOU: {e}"
            out["stop"] = "ok" if stop_seen else "aviso: botão de parar não foi observado durante a geração"
            return out
        finally:
            self.close(service, "doctor")
 
 
def dump_selectors(cfg) -> str:
    return json.dumps(cfg.get("services"), indent=2, ensure_ascii=False)