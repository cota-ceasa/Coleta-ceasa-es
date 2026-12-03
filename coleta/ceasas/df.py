"""CEASA-DF (Brasília) — PDF "Preço no Atacado" do dia na página Informações do Mercado.

  https://www.portal.ceasadf.com.br/informacao-mercado  -> link storage/files/<aaaa>/<mm>/atacado.pdf
O arquivo é trocado a cada dia (sem histórico); a data vem do PDF.
Se o site mudar, rode:  python -m coleta.run --discover DF
"""
import base64
import io
import os
import re
from html import unescape
from urllib.parse import urljoin

from .ba import ColetorBA

URL = os.environ.get("CEASA_DF_URL", "https://www.portal.ceasadf.com.br/informacao-mercado")


class ColetorDF(ColetorBA):
    id = "DF"
    nome = "CEASA - Brasília (DF)"
    uf = "DF"
    url_lista = URL

    def _pdf_url(self, page):
        html = self._abrir(page, URL)
        m = re.search(r'href="([^"]*atacado[^"]*\.pdf)"', html, re.I)
        return urljoin(URL, unescape(m.group(1))) if m else None

    def discover(self, page, pasta):
        import pdfplumber
        u = self._pdf_url(page)
        print("[DF] PDF:", u)
        r = page.request.get(u, timeout=90000)
        b = r.body()
        (pasta / "DF_atacado.pdf").write_bytes(b)
        s = base64.b64encode(b).decode()
        for i in range(0, len(s), 4000):
            print(f"B64 DF_atacado {s[i:i + 4000]}")
        with pdfplumber.open(io.BytesIO(b)) as pdf:
            print("[DF] páginas:", len(pdf.pages))
            for ln in (pdf.pages[0].extract_text() or "").splitlines()[:40]:
                print("    TXT", ln)


from ..padronizar import cotacao, nome_novo, produto_detalhe, sem_acento   # noqa: E402
from .base import parse_data   # noqa: E402

APELIDOS = {
    "ALHO PORRO": "Alho-poró",
    "COUVE MANTEIGA": "Couve",
    "CHICORIA ESCAROLA": "Chicória",
    "RADITE": "Almeirão",
    "LARANJA CHINA": "Laranja Kinkan",
    "OVOS DE GALINHA": "Ovos",
    "LIMAO TAHITI": "Limão Tahiti",
    "MAMAO HAVAI": "Mamão Havaí",
    "MAMAO FORMOSA": "Mamão Formosa",
    "MANDIOCA": "Aipim / Mandioca",
    "BATATA INGLESA": "Batata",
    "TOMATE SALADA": "Tomate",
    "MAMAO HAVAIANO": "Mamão Havaí",
    "MARACUJA": "Maracujá Azedo",
    "SIRIGUELA": "Seriguela",
}
UNID = (r"(?:Und\.?|Unidade|Unid\.?|Mç|Maço|Cxta\.?|Cx\.?|Caixa|Dúzia|Duzia|Dz|Pcte\.?|Pct\.?|Pacote|Bandeja|Bdj\.?|"
        r"Balde|Sc\.?|Saco|Kg\.?|Engr\.?|Fardo|Fd\.?|Cento|Lata|Pote|Molho|Litro|Garrafa|\d[\d,]*\s*kg)")
LINHA = re.compile(r"^(.+?)\s+(" + UNID + r"(?:[\s\-–.].*?)?)\s+(\d[\d.]*,\d{2})\s+(\d[\d.]*,\d{2})\s+(\d[\d.]*,\d{2})$",
                   re.I)


def _norm(t):
    return re.sub(r"\s+", " ", sem_acento(t or "").upper()).strip()


def embalagem_df(u):
    """'Cx. 4 a 5 kg.'->'CX 4/5 KG'; 'Und. 0,7 a 1,2 kg.'->'UN 0,95 KG'; 'Mç- 0,4 a 0,6 kg.'->'MOLHO';
    'Dúzia - 2,7 a 3,3 kg.'->'DZ'; 'Pcte.- 0,30 kg.'->'PCT 0,3 KG'; '1 kg.'->'KG'; 'Unidade'->'UN';
    'Cx- (30dzs) 25 kg.'->'CX 30 DZ'."""
    e = _norm(u)
    num = lambda t: float(t.replace(",", "."))
    fmt = lambda v: f"{v:g}".replace(".", ",")
    dz = re.search(r"(\d+)\s*DZS?\b", e)
    un = re.search(r"(\d+)\s*UNIDADES?\b", e)
    if un and not re.search(r"KG", e):
        return f"PCT {un.group(1)} UNID"
    m = re.search(r"(\d+(?:,\d+)?)(?:\s*A\s*(\d+(?:,\d+)?))?\s*KG", e)
    a, b = (m.group(1), m.group(2)) if m else (None, None)
    peso = None if not a else (f"{fmt(num(a))}/{fmt(num(b))}" if b else fmt(num(a)))
    tipo = re.match(r"[A-Z]+", e)
    t = tipo.group(0) if tipo else ""
    if t in ("MC", "MACO", "MOLHO"):
        return "MOLHO"
    if t in ("DUZIA", "DZ"):
        return "DZ"
    if t == "CENTO":
        return "CENTO"
    if t in ("UND", "UNIDADE", "UNID"):
        if a:
            med = (num(a) + num(b)) / 2 if b else num(a)
            return f"UN {fmt(round(med, 2))} KG"
        return "UN"
    if dz:
        return f"CX {dz.group(1)} DZ"
    if not t and peso:
        return "KG" if peso == "1" else f"PCT {peso} KG"
    pref = {"CX": "CX", "CXTA": "CX", "CAIXA": "CX", "SC": "SC", "SACO": "SC", "PCTE": "PCT", "PCT": "PCT",
            "PACOTE": "PCT", "BANDEJA": "BDJ", "BDJ": "BDJ", "BALDE": "PCT", "ENGR": "ENG", "FARDO": "FRD",
            "FD": "FRD", "KG": "KG"}.get(t)
    if pref == "KG":
        return "KG"
    if pref and peso:
        return f"{pref} {peso} KG"
    return e


def linhas_do_pdf(dados):
    import pdfplumber
    out = []
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        texto = "\n".join(pg.extract_text() or "" for pg in pdf.pages)
    d = re.search(r"DATA\s*[–-]\s*(\d{2})\.(\d{2})\.(\d{4})", texto)
    out.append((1, 0, "pdf", ["#DATA", f"{d.group(1)}/{d.group(2)}/{d.group(3)}" if d else ""]))
    secao = ""
    for ln in texto.splitlines():
        m = LINHA.match(ln.strip())
        if m:
            out.append((1, len(out), "pdf", [secao, m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)]))
        elif ln.isupper() and not re.search(r"\d|PREÇO|PRODUTOS|UNIDADE|MERCIAL|GOVERNO|SEAGRI|CENTRAIS|COTA", ln):
            secao = ln.strip()
    return out


class _ColetorDF(ColetorDF):
    def datas(self, page):
        u = self._pdf_url(page)
        if not u:
            raise RuntimeError("link do PDF do atacado não encontrado (o site mudou? rode --discover DF)")
        r = page.request.get(u, timeout=90000, headers={"Referer": URL})
        if not r.ok or not r.body().startswith(b"%PDF"):
            raise RuntimeError(f"PDF do atacado não baixou (HTTP {r.status})")
        self._corpo = r.body()
        self._linhas = linhas_do_pdf(self._corpo)
        d = parse_data(self._linhas[0][3][1])
        return [(d, u)] if d else []

    def capturar(self, page, ref):
        if not getattr(self, "_corpo", None):
            self.datas(page)
        if len(self._linhas) < 2:
            return None
        return self._corpo, "pdf", self._linhas

    def normalizar(self, linhas, data):
        out, data_pdf = [], None
        for _p, _o, _m, cel in linhas:
            if cel[0] == "#DATA":
                data_pdf = parse_data(cel[1])
                continue
            _sec, prod, und, mn, com, mx = (list(cel) + [""] * 6)[:6]
            if _norm(prod).startswith("EMBALAGE"):
                continue   # embalagens plásticas não são produto
            desc = re.sub(r"[()]", " ", _norm(prod))
            if "IMPORTADA" in _norm(_sec) and "IMPORT" not in desc:
                desc += " IMPORTADA"
            c = cotacao(desc, embalagem_df(und), mn, com, mx, "", apelidos=APELIDOS,
                        data_ok=data_pdf in (None, data))
            if c:
                if produto_detalhe(desc, APELIDOS)[0] is None:
                    c["produto"] = nome_novo(prod.split("(")[0])
                    c["detalhe"] = re.sub(r"[()]", "", prod[len(prod.split("(")[0]):]).strip().upper()
                out.append(c)
        vistas = {}
        for c in out:
            k = (c["produto"], c["detalhe"], c["embalagem"])
            vistas[k] = vistas.get(k, 0) + 1
            if vistas[k] > 1:
                c["detalhe"] = f"{c['detalhe']} ({vistas[k]})".strip()
        novos = sorted({c["produto"] for c in out if produto_detalhe(c["produto"], APELIDOS)[0] is None})
        if novos:
            print(f"[DF] {data}: {len(novos)} produtos novos (entram em 'Outros'): {novos[:25]}")
        rev = [f"{c['produto']} {c['detalhe']} [{c['embalagem']}]" for c in out if c["conferencia"] != "validado"]
        if rev:
            print(f"[DF] {data}: {len(out) - len(rev)} validadas; {len(rev)} para revisar: {rev[:15]}")
        return out


ColetorDF = _ColetorDF
