"""Inspeção genérica de uma página (para planejar coletores novos):

    python -m coleta.run --discover https://endereco/da/pagina

Imprime no log: título, texto visível, links (pdf/xls/cotação), selects/inputs e todas as
chamadas de rede XHR/fetch com o começo da resposta. Útil quando o site não abre fora do GitHub.
"""
import re


class InspecaoWeb:
    id = "WEB"
    nome = "Inspeção de página"
    uf = ""

    def __init__(self, url):
        self.url = url

    def discover(self, page, pasta):
        chamadas = []

        def resposta(r):
            if r.request.resource_type not in ("xhr", "fetch", "document"):
                return
            try:
                corpo = r.text()[:200000]
            except Exception as e:  # noqa: BLE001
                corpo = f"<sem corpo: {e}>"
            chamadas.append((r.request.method, r.status, r.url, r.request.post_data or "", corpo))

        page.on("response", resposta)
        try:
            page.goto(self.url, wait_until="networkidle", timeout=120000)
        except Exception as e:  # noqa: BLE001
            print("goto:", str(e)[:300])
        page.wait_for_timeout(6000)
        print("TITLE", page.title(), "| URL final:", page.url)
        txt = page.inner_text("body") if page.locator("body").count() else ""
        print("TEXT", re.sub(r"\s+", " ", txt)[:4000])
        for a in page.locator("a").all()[:400]:
            try:
                h, t = a.get_attribute("href") or "", re.sub(r"\s+", " ", a.inner_text())[:80]
            except Exception:  # noqa: BLE001
                continue
            if re.search(r"\.(pdf|xlsx?|csv)|cota|pre[cç]o|boletim|20\d\d", h + t, re.I):
                print("LINK", t, "|", h)
        for s in page.locator("select, input, iframe").all()[:60]:
            try:
                print("FORM", s.evaluate("e => e.outerHTML.slice(0, 600)"))
            except Exception:  # noqa: BLE001
                pass
        for m, st, u, post, corpo in chamadas[:60]:
            print("CALL", m, st, u[:500])
            if post:
                print("POST", post[:1000])
            lim = 120000 if corpo.lstrip().startswith(("{", "[")) and u == self.url else 1500
            print("RESP", re.sub(r"\s+", " ", corpo)[:lim])
        (pasta / "web.html").write_text(page.content(), encoding="utf-8")
        page.screenshot(path=str(pasta / "web.png"), full_page=True)
