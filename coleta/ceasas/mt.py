"""Central de Abastecimento de Cuiabá (MT) — boletim SEMANAL de preços no atacado, em PDF.

Página (Secretaria de Agricultura Familiar - SEAF/MT, portal Liferay):
  https://www.agriculturafamiliar.mt.gov.br/prohort2
Lista de notícias, 20 por página (...&_..._cur=2 para a seguinte). Cada item: data de publicação
("09 de Novembro de 2026 às 11:24"), título "Cotação de Preços no Atacado (R$) - Período 09 a 15 de
novembro de 2026" e o link "baixar arquivo" do PDF. O título é digitado à mão e às vezes vem errado
("19 a 2026 de Julho"): a data do boletim é a da PUBLICAÇÃO (início da semana cotada).

PDF (2 páginas): PROD.HORTIFRUTIG. | UNIDADES | PROCEDÊNCIA | MÍNIMO | MAIS COMUM | MÁXIMO.
Células de duas linhas (ex.: 'Abacaxi (1,5 a 2,0Kg)' / 'Pérola graúdo–Dz') ficam centradas na
vertical: as palavras sem preço vão para a linha de preços mais próxima. '--------' = sem cotação.
Se o site mudar, rode:  python -m coleta.run --discover MT
"""
import datetime as dt
import io
import os
import re
from html import unescape

from ..padronizar import cotacao, produto_detalhe, sem_acento
from .base import Coletor

URL = os.environ.get("CEASA_MT_URL", "https://www.agriculturafamiliar.mt.gov.br/prohort2")
MESES = {m: i for i, m in enumerate(["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO",
                                     "AGOSTO", "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO"], 1)}
APELIDOS = {
    "LIMAO TAIHTI": "Limão Tahiti",
    "LIMAO TAHITI": "Limão Tahiti",
    "UVA NIAGRA": "Uva Niágara",
    "UVA NIAGARA": "Uva Niágara",
    "BANANA DA TERRA": "Banana Terra",
    "COCO VERDE": "Coco Verde",
    "OVOS BRANCOS": "Ovos",
    "MACA NAC": "Maçã",
    "MACA NACIONAL": "Maçã",
    "PEPINO PRETO": "Pepino",
    "ABOBORA PAULISTA": "Abóbora",
    "ABOBRINHA MENINA": "Abobrinha",
    "PIMENTAO": "Pimentão Verde",
    "MARACUJA": "Maracujá Azedo",
    "LARANJA": "Laranja Pera",   # o boletim diz só 'Laranja' (sc 18 kg, SP/PR/GO): a comum em Cuiabá é a pera
}
PRECO = re.compile(r"^\d{1,3}(?:\.\d{3})*,\d{2}$|^-{3,}$")
PROC = re.compile(r"^(?:[A-Z]{2,3}(?:/[A-Z]{2,3})*|Argentina|Chile|Importad[oa])$")
UNID = re.compile(r"(?:\b(Cx|Sc|Dz|Mç|Un)\b\.?|\(dz\.?\)|–\s*Dz\b)", re.I)


def _norm(t):
    return re.sub(r"\s+", " ", sem_acento(unescape(str(t or ""))).upper()).strip()


def itens_da_pagina(html):
    """Página da lista -> [(date de publicação, título, url do PDF)] e url da próxima página (ou None)."""
    out = []
    for bloco in re.split(r'<div class="news-item"', html)[1:]:
        pub = re.search(r"<p[^>]*>\s*(\d{1,2})\s+de\s+([^\s<]+)\s+de\s+(\d{4})", bloco)
        tit = re.search(r'class="title"[^>]*>(.*?)</a>', bloco, re.S)
        pdf = re.search(r'href="([^"]+\.pdf[^"]*)"', bloco, re.I)
        mes = MESES.get(_norm(pub.group(2))) if pub else None
        if pub and mes and pdf:
            d = dt.date(int(pub.group(3)), mes, int(pub.group(1)))
            out.append((d, unescape(re.sub(r"<[^>]+>", "", tit.group(1))).strip() if tit else "", unescape(pdf.group(1))))
    hrefs = re.findall(r'href="([^"]*_cur=\d+[^"]*)"', html)
    prox = unescape(hrefs[0]) if hrefs else None
    return out, prox


def embalagem_mt(u):
    """'Cx. (18 a 20Kg)'->'CX 18/20 KG'; 'Sc. (20Kg)'->'SC 20 KG'; 'Cx. (40un.)'->'CX 40 UNID';
    'Dz.' e 'Mç. - dz.' (dúzia de maços)->'DZ'; 'Un. (250 a 300g)'->'UN'; 'Cx. 30dz.'->'CX 30 DZ';
    'Cx. (04 band.)'->'CX 4 UNID'; melancia 'Un. (11 a15Kg)' fica 'UN 11/15 KG' (não reconhecida: revisar)."""
    t = _norm(u).replace("Ç", "C")
    t = re.sub(r"[().]", " ", t)
    t = re.sub(r"(?<=\d)(?=[A-Z])|(?<=[A-Z])(?=\d)", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    tipo = (re.match(r"(CX|SC|DZ|MC|UN)\b", t) or [None, ""])[1]
    if tipo in ("DZ", "MC"):
        return "DZ"
    m = re.search(r"(\d+(?:,\d+)?)\s*A\s*(\d+(?:,\d+)?)\s*KG", t)
    if m:
        return f"{tipo} {m.group(1)}/{m.group(2)} KG".strip()
    m = re.search(r"(\d+(?:,\d+)?)\s*KG", t)
    if m:
        return f"{tipo} {m.group(1)} KG".strip()
    m = re.search(r"(\d+)\s*DZ", t)
    if m:
        return f"CX {m.group(1)} DZ"
    m = re.search(r"(\d+)\s*(?:UN|BAND)", t)
    if m and tipo == "CX":
        return f"CX {int(m.group(1))} UNID"
    if tipo == "UN":
        return "UN"
    return t


def _desc(prod):
    """'Abacaxi (1,5 a 2,0Kg) Pérola graúdo' -> 'Abacaxi Pérola graúdo'; 'Tomate 1ª long.vida' -> 'Tomate 1ª Longa Vida'."""
    p = re.sub(r"\bCart\.\s*\(cat\s*1\)", "Cartonada Cat 1", prod, flags=re.I)
    p = re.sub(r"\([^)]*\d[^)]*\)", " ", p)          # tira pesos entre parênteses
    p = re.sub(r"\blong\.?\s*vida\b", "Longa Vida", p, flags=re.I)
    p = re.sub(r"\bimporta\.", "Importada", p, flags=re.I)
    p = re.sub(r"\bnac\.", "Nacional", p, flags=re.I)
    p = re.sub(r"\b1ª", "Primeira", p)
    p = re.sub(r"\b2ª", "Segunda", p)
    p = re.sub(r"[()]", " ", p)
    p = re.sub(r"-\s+", "-", p)                        # 'Couve- flor' -> 'Couve-flor'
    return re.sub(r"\s+", " ", p).strip(" –-")


def linhas_do_pdf(dados):
    """PDF -> [(pagina, ordem, 'pdf', [produto, unidade, procedência, mín, comum, máx])]."""
    import pdfplumber

    out = []
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        xu = 178   # início da coluna UNIDADES (ajustada pelo cabeçalho)
        for npag, pg in enumerate(pdf.pages, 1):
            ws = [w for w in pg.extract_words() if w["text"].strip()]
            cab = next((w for w in ws if _norm(w["text"]) == "UNIDADES"), None)
            if cab:
                xu = cab["x0"] - 10
            corte = cab["top"] + 5 if cab else 0
            ws = [w for w in ws if w["top"] > corte and not re.match(r"(?i)elabora|agricolas|secretaria|travessa|www\.", w["text"])]
            centro = lambda w: (w["top"] + w["bottom"]) / 2
            precos = [w for w in ws if PRECO.match(w["text"]) and w["x0"] > 340]
            ancoras = []   # linhas de preço: [centro, [palavras]]
            for w in sorted(precos, key=centro):
                if ancoras and abs(ancoras[-1][0] - centro(w)) < 3:
                    ancoras[-1][1].append(w)
                else:
                    ancoras.append([centro(w), [w]])
            ancoras = [a for a in ancoras if len(a[1]) >= 3]
            if not ancoras:
                continue
            resto = [w for w in ws if w not in precos]
            grupos = {i: [] for i in range(len(ancoras))}
            for w in resto:
                i = min(range(len(ancoras)), key=lambda k: abs(ancoras[k][0] - centro(w)))
                if abs(ancoras[i][0] - centro(w)) <= 13:
                    grupos[i].append(w)
            for i, (_c, ps) in enumerate(ancoras):
                ws_l = sorted(grupos[i], key=lambda w: (round(w["top"]), w["x0"]))
                proc = [w for w in ws_l if w["x0"] >= 270 and PROC.match(w["text"].replace(" ", ""))]
                prod = " ".join(w["text"] for w in sorted([w for w in ws_l if w["x0"] < xu], key=lambda w: (w["top"] > min(x["top"] for x in ws_l) + 3, w["x0"])))
                unid = " ".join(w["text"] for w in ws_l if w["x0"] >= xu and w not in proc)
                # a unidade começa no 1º 'Cx./Sc./Dz./Mç./Un.' depois do nome ('Brócolis Un.' + '(250 a 300g)';
                # 'Pérola graúdo–Dz': o que vem antes da unidade é do produto)
                tudo = f"{prod} {unid}".strip()
                m = next((m for m in UNID.finditer(tudo) if m.start() > 0), None)
                if m:
                    prod, unid = tudo[:m.start()], tudo[m.start():]
                ps = sorted(ps, key=lambda w: w["x0"])[:3]
                out.append((npag, len(out), "pdf", [prod.strip(), unid.strip(" –-"), "/".join(w["text"] for w in proc),
                                                    *[w["text"] for w in ps]]))
    return out


class ColetorMT(Coletor):
    id = "MT"
    nome = "CEASA - Cuiabá (MT)"
    uf = "MT"
    contexto = {"locale": "pt-BR"}

    def _get(self, page, url, binario=False):
        r = page.request.get(url, timeout=90000)
        if r.status == 404:
            return None
        if not r.ok:
            raise RuntimeError(f"HTTP {r.status} ao abrir {url}")
        return r.body() if binario else r.text()

    def datas(self, page):
        hoje = dt.date.today()
        ini = getattr(self, "inicio", None) or hoje - dt.timedelta(days=30)
        # semanal: inclui a semana que começou antes do início pedido (ela ainda vale no período)
        corte = ini - dt.timedelta(days=7)
        url, out, vistas = URL, {}, set()
        for _ in range(30):   # páginas de 20 boletins (~5 meses cada)
            if not url or url in vistas:
                break
            vistas.add(url)
            html = self._get(page, url)
            if not html:
                break
            itens, prox = itens_da_pagina(html)
            if not itens:
                if not out:
                    raise RuntimeError("nenhum boletim na página (o site mudou? rode --discover MT)")
                break
            for d, _tit, pdf in itens:
                if d >= corte:
                    out.setdefault(d, pdf)   # mesma data repetida: fica o primeiro (mais novo)
            if min(d for d, _t, _p in itens) < corte:
                break
            url = self._proxima(url, prox, len(vistas))
        return sorted(out.items())

    @staticmethod
    def _proxima(url, prox, n):
        """URL da página n+1 da lista (troca o _cur=)."""
        if not prox:
            return None
        return re.sub(r"_cur=\d+", f"_cur={n + 1}", prox)

    def capturar(self, page, ref):
        corpo = self._get(page, ref, binario=True)
        if not corpo or not corpo.startswith(b"%PDF"):
            return None
        linhas = linhas_do_pdf(corpo)
        if not linhas:
            return None
        return corpo, "pdf", linhas

    def normalizar(self, linhas, data):
        out = []
        for _pag, _ordem, _met, cel in linhas:
            prod, unid, _proc, mn, com, mx = (list(cel) + [""] * 6)[:6]
            if not prod or com.startswith("-"):
                continue
            emb = embalagem_mt(unid)
            if _norm(prod).startswith("MELANCIA") and emb.startswith("UN "):
                emb = "KG"   # 'Un. (11 a15Kg)' a R$ 2,50-3,20: o preço é por kg
            c = cotacao(_desc(prod), emb, mn, com, mx, "", apelidos=APELIDOS)
            if c:
                out.append(c)
        vistas = {}
        for c in out:
            k = (c["produto"], c["detalhe"], c["embalagem"])
            vistas[k] = vistas.get(k, 0) + 1
            if vistas[k] > 1:
                c["detalhe"] = f"{c['detalhe']} ({vistas[k]})".strip()
        novos = sorted({c["produto"] for c in out if produto_detalhe(c["produto"], APELIDOS)[0] is None})
        if novos:
            print(f"[MT] {data}: {len(novos)} produtos novos (entram em 'Outros'): {novos[:15]}")
        rev = [f"{c['produto']} {c['detalhe']} [{c['embalagem']}]" for c in out if c["conferencia"] != "validado"]
        if rev:
            print(f"[MT] {data}: {len(out) - len(rev)} validadas; {len(rev)} para revisar: {rev[:10]}")
        return out

    def discover(self, page, pasta):
        html = self._get(page, URL) or ""
        (pasta / "mt_pagina.html").write_text(html, encoding="utf-8")
        itens, prox = itens_da_pagina(html)
        print(f"boletins na 1ª página: {len(itens)}; próxima página: {bool(prox)}")
        for d, t, u in itens[:5]:
            print("   ", d, t, u[:100])
        if itens:
            r = self.capturar(page, itens[0][2])
            if r:
                (pasta / f"MT_{itens[0][0]}.pdf").write_bytes(r[0])
                cots = self.normalizar(r[2], itens[0][0])
                print(f"\nMT {itens[0][0]}: {len(cots)} cotações. Primeiras:")
                for c in cots[:8]:
                    print("   ", c)
