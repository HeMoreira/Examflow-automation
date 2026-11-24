"""Helpers do ChatPool que não precisam de navegador (páginas/locators falsos)."""
from examflow.browser import ChatPool


class El:
    def __init__(self, visible=True, text="", attr=None):
        self.visible, self.text, self.attr = visible, text, attr

    def is_visible(self):
        return self.visible

    def inner_text(self):
        return self.text

    def get_attribute(self, name):
        return self.attr


class Loc:
    def __init__(self, els=(), children=None, text=""):
        self.els, self.children, self.text = list(els), children or {}, text

    def count(self):
        return len(self.els)

    def nth(self, i):
        return self.els[i]

    @property
    def last(self):
        return self

    def locator(self, sel):
        return self.children.get(sel, Loc())

    def inner_text(self):
        return self.text


class Page:
    def __init__(self, by_sel=None, closed=False):
        self.by_sel, self.closed = by_sel or {}, closed

    def locator(self, sel):
        if sel == "boom":
            raise RuntimeError("seletor inválido")
        return self.by_sel.get(sel, Loc())

    def is_closed(self):
        return self.closed


def test_selector_helpers_accept_list_string_and_missing():
    assert ChatPool._sels({"selectors": {"a": ["x", "y"]}}, "a") == ["x", "y"]
    assert ChatPool._sels({"selectors": {"a": "x"}}, "a") == ["x"]
    assert ChatPool._sel({"selectors": {"a": ["x", "y"]}}, "a") == "x, y"
    assert ChatPool._sel({}, "a") == ""


def test_first_visible_skips_hidden_and_broken_selectors():
    shown = El(visible=True)
    page = Page({"hidden": Loc([El(visible=False)]), "ok": Loc([El(visible=False), shown])})
    assert ChatPool._first_visible(page, ["boom", "hidden", "ok"]) is shown
    assert ChatPool._any_visible(page, ["hidden"]) is False


def test_code_blocks_prefer_copy_attribute_then_pre_code():
    attr = Loc(children={"[data-chatgpt-copy-code]": Loc([El(attr="A"), El(attr="  ")])})
    assert ChatPool._code_blocks(attr) == ["A"]
    pre = Loc(children={"pre code": Loc([El(text="B")])})
    assert ChatPool._code_blocks(pre) == ["B"]
    assert ChatPool._code_blocks(Loc()) == []


def test_extract_wraps_code_or_falls_back_to_plain_text():
    pool = ChatPool({}, None)
    sc = {"selectors": {"assistant": ["msg"]}}
    with_code = Loc(children={"pre code": Loc([El(text="{}")])})
    assert pool._extract(Page({"msg": with_code}), sc) == "```\n{}\n```"
    assert pool._extract(Page({"msg": Loc(text="texto puro")}), sc) == "texto puro"


def test_live_page_ignores_closed_tabs():
    pool = ChatPool({}, None)
    pool.pages[("s", "k")] = Page(closed=True)
    assert pool._live_page(("s", "k")) is None
    alive = pool.pages[("s", "k2")] = Page()
    assert pool._live_page(("s", "k2")) is alive and pool._live_page(("s", "nada")) is None
