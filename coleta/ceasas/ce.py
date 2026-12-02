"""CEASA-CE — boletim diário em PDF, um arquivo por grupo e por entreposto (só o boletim do dia).

Página: https://www.ce.gov.br/ceasa-ce/html/boletim-diario-de-precos/
  Maracanaú: frutas_mar.pdf, hortalicas_mar.pdf, carnes_mar.pdf, cereais_mar.pdf, outros_mar.pdf
  Cariri:    frutas_car.pdf, hortalicas_car.pdf
  Tianguá:   frutas_tia.pdf, hortalicas_tia.pdf
  (https://files.ceasa-ce.com.br/unsima/boletim_diario/<entreposto>/<grupo>_<sufixo>.pdf)
O endereço é sempre o mesmo e o arquivo é trocado a cada dia: não há histórico. A data vem de
"Emissão: dd/mm/aaaa" no PDF; cada execução guarda o boletim do dia, se ainda não tiver.

PDF: FRUTAS | UND | SIT | MÍN | MC | MAX | PROCEDÊNCIA. Cada produto fica numa faixa colorida:
a 1ª linha (sem preço) é o nome ('ABACATE') e as de baixo são as variedades ('GRANDE (BETÂNIA)');
produto de uma linha só ('ACEROLA CX. 25KG ...') ocupa a faixa sozinho. 'AUS' (ausente) fica de fora.
Se o site mudar, rode:  python -m coleta.run --discover CE
"""
import io
import os
import re
from html import unescape

from ..padronizar import cotacao, nome_novo, numero, produto_detalhe, sem_acento
from .ba import ColetorBA
from .base import parse_data
from .pe import APELIDOS as APELIDOS_PE, SITUACAO_PE, embalagem_pe

URL = os.environ.get("CEASA_CE_URL", "https://www.ce.gov.br/ceasa-ce/html/boletim-diario-de-precos/")
BASE = "https://files.ceasa-ce.com.br/unsima/boletim_diario"
# id, nome no app, pasta, sufixo, grupos publicados (usados se a página não listar os PDFs)
UNIDADES = [
    ("CE", "CEASA - Maracanaú (CE)", "maracanau", "mar", ("frutas", "hortalicas", "carnes", "cereais", "outros")),
    ("CRI", "CEASA - Cariri (CE)", "cariri", "car", ("frutas", "hortalicas")),
    ("TIA", "CEASA - Tianguá (CE)", "tiangua", "tia", ("frutas", "hortalicas")),
]
APELIDOS = {
    **APELIDOS_PE,
    "JATOBA": "Jatobá",
    "LARANJA LIMA PERSIA": "Lima da Pérsia",
    "ABOBARA": "Abóbora",
    "CARNE FRESCA BOVINO": "Carne Bovina",
    "CARNE FRESCA CAPRINO": "Carne Caprina/Ovina",
    "CARNE FRESCA OVINO": "Carne Caprina/Ovina",
    "CARNE FRESCA SUINA": "Carne Suína",
    "AVES FRANGO": "Frango",
    "OVOS VERNELHO": "Ovos",
    "ARROZ BENEFICIADO": "Arroz",
    "LINGUICA": "Linguiça",
    "LIMAO TAYTI": "Limão Tahiti",
    "MAMAO MAMA HAWAI": "Mamão Havaí",
    "GEMGIBRE": "Gengibre",
    "QUEIJO QUALHO": "Queijo Coalho",
    "GOMA FRESCA": "Goma de Tapioca",
    "SALSINHA": "Salsa",
    "SOLEIL IOGURTE": "Iogurte",
    "FECULA DE MANDIOCA": "Fécula de Mandioca",
    "OREGANO": "Orégano",
    "PAINCO": "Painço",
    "MAMAO COMUM": "Mamão Formosa",
    "CAJA UMBU": "Cajá",
    "MACA NACIONAL": "Maçã",
    "MACA IMPORT": "Maçã",
    "PERA IMP": "Pêra",
}
NUMBR = re.compile(r"^\d{1,3}(?:\.\d{3})*,\d{2}$")
_CACHE = {}


def _norm(t):
    return re.sub(r"\s+", " ", sem_acento(unescape(t or "")).upper()).strip()


def linhas_do_pdf(dados, grupo=""):
    """PDF -> [(pagina, ordem, 'pdf', celulas)].
    1ª linha: ['#DATA', 'dd/mm/aaaa', 'MARACANAU', grupo].
    Preços: [grupo, produto (cabeçalho da faixa), variedade, und, sit, mín, mc, máx, procedência]."""
    import pdfplumber

    out, cols, ult_cab = [], None, ""
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        for npag, pg in enumerate(pdf.pages, 1):
            ws = pg.extract_words()
            if npag == 1:
                t = pg.extract_text() or ""
                d = re.search(r"(?:Emiss[aã]o:?|DI[AÁ]RIO DE)\s*(\d{2}/\d{2}/\d{4})", t, re.I)
                e = re.search(r"ENTREPOSTO\s+DE\s+([^\n]+)", t) or re.search(r"^(TIANGU[AÁ]|CARIRI|BARBALHA|MARACANA[UÚ])\s*$", t, re.M | re.I)
                out.append((1, 0, "pdf", ["#DATA", d.group(1) if d else "", _norm(e.group(1)) if e else "", grupo]))
            chave = lambda w: re.sub(r"[^A-Z0-9]", "", _norm(w["text"]))   # 'SIT.' -> 'SIT'; '30UND' não é cabeçalho
            cab = {}
            for w in sorted(ws, key=lambda w: w["top"]):
                if chave(w) in ("UND", "SIT", "MIN", "MC", "MAX", "PROCEDENCIA") and chave(w) not in cab:
                    cab[chave(w)] = w
            if {"UND", "MIN", "MC"} <= set(cab):
                cols = {k: w["x0"] for k, w in cab.items()}
                topo = max(w["bottom"] for w in cab.values())
            elif cols is None:
                continue
            else:
                topo = 0
            xn = cols["MIN"] - 10
            xu, xs = cols["UND"] - 12, cols.get("SIT", xn + 4) - 4   # carnes/cereais não têm SIT
            xm0, xm1 = cols["MC"] - 12, cols.get("MAX", cols["MC"] + 45) - 8
            xp = cols.get("PROCEDENCIA", 465) - 15
            corpo = [w for w in ws if w["top"] > topo + 1]
            # faixas (uma por produto): entre as linhas horizontais que cruzam a tabela
            ys = sorted({round(r["top"], 1) for r in pg.rects + pg.lines
                         if r["x0"] < xu and r["width"] > 150 and abs(r["bottom"] - r["top"]) < 1.5 and r["top"] >= topo - 2})
            ys = [y for i, y in enumerate(ys) if i == 0 or y - ys[i - 1] > 2]
            fim = max((w["bottom"] for w in corpo), default=0) + 2
            if ys and fim > ys[-1] + 2:
                ys.append(fim)   # última faixa da página (sem linha embaixo)
            faixas = list(zip(ys, ys[1:]))
            ancoras = []   # linhas de preço: número (ou '...') na coluna MC
            for w in sorted(corpo, key=lambda w: w["top"]):
                if xm0 <= w["x0"] < xm1 and (NUMBR.match(w["text"]) or re.fullmatch(r"\.{2,}", w["text"])):
                    if not ancoras or abs(w["top"] - ancoras[-1]) > 3:
                        ancoras.append(w["top"])

            def faixa_de(y):
                for a, b in faixas:
                    if a <= y + 2 < b:
                        return (a, b)
                return None
            usados = set()
            linhas = []
            for a in ancoras:
                g = [w for w in corpo if abs(w["top"] - a) <= 5]
                usados.update(id(w) for w in g)
                linhas.append((a, g))
            # texto sem preço = nome do produto da faixa
            soltos = {}
            for w in corpo:
                if id(w) not in usados and w["x0"] < xu:
                    soltos.setdefault(faixa_de(w["top"]), []).append(w)
            for a, g in linhas:
                def col(x0, x1):
                    return " ".join(w["text"] for w in sorted(g, key=lambda w: (round(w["top"]), w["x0"])) if x0 <= w["x0"] < x1)
                nums = [w["text"] for w in sorted(g, key=lambda w: w["x0"]) if xn <= w["x0"] < xp]
                f = faixa_de(a)
                cab_f = " ".join(w["text"] for w in sorted(soltos.get(f, []), key=lambda w: (w["top"], w["x0"]))) if f else ""
                if f and not cab_f and faixas.index(f) > 0:   # Tianguá: o nome fica numa faixa só dele, logo acima
                    ant = faixas[faixas.index(f) - 1]
                    if soltos.get(ant) and not any(ant[0] <= y + 2 < ant[1] for y in ancoras):
                        cab_f = " ".join(w["text"] for w in sorted(soltos[ant], key=lambda w: (w["top"], w["x0"])))
                if not faixas and soltos.get(None):   # tabela sem linhas: cabeçalho = último texto sem preço acima
                    acima = [w for w in soltos[None] if w["top"] < a - 3]
                    if acima:
                        topo_c = max(w["top"] for w in acima)
                        cab_f = "~" + " ".join(w["text"] for w in sorted(acima, key=lambda w: w["x0"]) if abs(w["top"] - topo_c) < 3)
                primeira = (f == faixas[0]) if f and faixas else (not faixas or a < faixas[0][0])
                if not cab_f and primeira and npag > 1 and ult_cab:
                    cab_f = "~" + ult_cab.lstrip("~")   # faixa que continua da página anterior (marcada com ~)
                if cab_f:
                    ult_cab = cab_f
                desc, und = col(0, xu), col(xu, xs)
                m = re.search(r"\s+((?:CX|FRD|SC|BAND|PCT|PAC|LATA|FD)\.?(?:\s*\d+\s*(?:UND|UN|KG))?)$", desc, re.I)
                if m:   # embalagem que começou antes da coluna UND ('CRISTAL FRD.' | '10KG')
                    desc, und = desc[:m.start()], f"{m.group(1)} {und}".strip()
                out.append((npag, len(out), "pdf", [grupo, cab_f, desc, und, col(xs, xn),
                                                    *(nums + ["", "", ""])[:3], col(xp, 9999)]))
            # nome de produto no pé da página (sem preço embaixo): vale para o topo da página seguinte
            resto = [w for ws_ in soltos.values() for w in ws_ if not ancoras or w["top"] > max(ancoras) + 3]
            if resto:
                y = max(w["top"] for w in resto)
                ult_cab = " ".join(w["text"] for w in sorted(resto, key=lambda w: w["x0"]) if abs(w["top"] - y) < 3)
    return out



class ColetorCE(ColetorBA):
    uf = "CE"
    url_lista = URL

    def __init__(self, id_, nome, pasta, sufixo, grupos):
        self.id, self.nome, self.pasta, self.sufixo, self.grupos_padrao = id_, nome, pasta, sufixo, grupos

    def _pdfs(self, page):
        """[(grupo, url)] desta unidade, lidos da página (ou a lista conhecida)."""
        if "pag" not in _CACHE:
            try:
                _CACHE["pag"] = self._abrir(page, URL)
            except Exception as e:  # noqa: BLE001
                print(f"[{self.id}] página não abriu ({str(e)[:100]}); usando os endereços conhecidos")
                _CACHE["pag"] = ""
        achados = re.findall(r'href="([^"]*/boletim_diario/' + self.pasta + r'/([a-z]+)_' + self.sufixo + r'\.pdf)"',
                             _CACHE["pag"], re.I)
        if achados:
            return [(g.lower(), unescape(u)) for u, g in dict.fromkeys(achados)]
        return [(g, f"{BASE}/{self.pasta}/{g}_{self.sufixo}.pdf") for g in self.grupos_padrao]

    def _pdf(self, page, url):
        if url not in _CACHE:
            r = page.request.get(url, timeout=60000, headers={"Referer": URL})
            _CACHE[url] = r.body() if r.ok and r.body().startswith(b"%PDF") else None
            if not r.ok:
                print(f"[{self.id}] HTTP {r.status} em {url}")
        return _CACHE[url]

    def datas(self, page):
        """Só existe o boletim do dia: a data é a 'Emissão' de cada PDF."""
        out = {}
        for grupo, url in self._pdfs(page):
            corpo = self._pdf(page, url)
            if not corpo:
                continue
            ls = linhas_do_pdf(corpo, grupo)
            d = parse_data(ls[0][3][1]) if ls else None
            if d:
                out.setdefault(d, []).append((grupo, url))
            else:
                print(f"[{self.id}] {grupo}: sem data de emissão no PDF")
        if len(out) > 1:
            print(f"[{self.id}] PDFs com datas diferentes: { {str(d): [g for g, _ in v] for d, v in out.items()} }")
        return sorted(out.items())

    def capturar(self, page, ref):
        linhas, partes = [], []
        for grupo, url in ref:
            corpo = self._pdf(page, url)
            if not corpo:
                continue
            partes.append(corpo)
            for _p, _o, met, cel in linhas_do_pdf(corpo, grupo):
                linhas.append((len(partes), len(linhas), met, cel))
        if not any(c[0] != "#DATA" for *_x, c in linhas):
            return None
        # vários PDFs num arquivo só: concatenados (o banco guarda as linhas; o bruto é só para conferência)
        return b"".join(partes), "pdf", linhas

    def normalizar(self, linhas, data):
        datas_pdf, unidades, out = set(), set(), []
        for _pag, _ordem, _met, cel in linhas:
            cel = list(cel)
            if cel[0] == "#DATA":
                datas_pdf.add(parse_data(cel[1]))
                unidades.add(cel[2])
                continue
            _grupo, cab, var, und, sit, mn, com, mx, proc = (cel + [""] * 9)[:9]
            s = _norm(sit)
            if s.startswith("AUS") or not NUMBR.match(com or "") or (numero(com) or 0) <= 0:
                continue
            emprestado = cab.startswith("~")
            nc, nv = _norm(cab.lstrip("~")), _norm(var)
            if nc in ("OUTROS", "DIVERSOS"):
                nc = ""   # título de seção, não é produto
            if re.sub(r"[^A-Z ]", " ", nc).split()[:1] == ["PEIXE"] and nv:
                nc = ""   # 'PEIXE D'AGUA DOCE' + 'TILÁPIA': o nome é a variedade
            if nc and nv and nv != nc:
                prod = lambda t: produto_detalhe(t, APELIDOS)[0]
                from ..gerar_dados import grupo_de
                if emprestado and prod(nv) and grupo_de(prod(nv)) != "flores" and prod(f"{nc} {nv}") == prod(nc):
                    desc = nv   # página nova começando com outro produto ('LIMÃO TAITI')
                else:
                    desc = f"{nc} {nv}"   # 'BANANA' + 'MAÇA', 'COCO' + 'SECO GRANDE'
            else:
                desc = nv or nc
            if "IMPORT" in _norm(proc) and "IMPORT" not in desc:
                desc += " IMPORTADO"
            ok_data = datas_pdf <= {data}
            u = re.sub(r"\bBAND\b\.?", "BANDEJA", _norm(und)).replace(" C/", " ").replace("KIG", "KG")
            emb = "UN" if u in ("UMA", "UM", "UNIDADE", "PE") else "KG" if u == "KS" else embalagem_pe(u)
            c = cotacao(desc, emb, mn, com, mx, SITUACAO_PE.get(s[:3], ""), apelidos=APELIDOS,
                        data_ok=ok_data)
            if c:
                if produto_detalhe(desc, APELIDOS)[0] is None:   # produto novo: nome = faixa, detalhe = variedade
                    base = cab.lstrip("~") if nc and nv != nc and desc != nv else var
                    c["produto"] = nome_novo(base.title() if base.isupper() else base)
                    c["detalhe"] = nv if nc and nv != nc and desc != nv else ""
                out.append(c)
        vistas = {}
        for c in out:
            k = (c["produto"], c["detalhe"], c["embalagem"])
            vistas[k] = vistas.get(k, 0) + 1
            if vistas[k] > 1:
                c["detalhe"] = f"{c['detalhe']} ({vistas[k]})".strip()
        if datas_pdf - {data}:
            print(f"[{self.id}] atenção: boletim de {data}, PDF diz {sorted(map(str, datas_pdf))} (linhas ficam 'revisar')")
        novos = sorted({c["produto"] for c in out if produto_detalhe(c["produto"], APELIDOS)[0] is None})
        if novos:
            print(f"[{self.id}] {data}: {len(novos)} produtos novos (entram em 'Outros'): {novos[:20]}")
        rev = [f"{c['produto']} {c['detalhe']} [{c['embalagem']}]" for c in out if c["conferencia"] != "validado"]
        if rev:
            print(f"[{self.id}] {data}: {len(out) - len(rev)} validadas; {len(rev)} para revisar: {rev[:10]}")
        return out

    def discover(self, page, pasta):
        import pdfplumber
        for grupo, url in self._pdfs(page):
            corpo = self._pdf(page, url)
            if not corpo:
                print(f"[{self.id}] {grupo}: não baixou {url}")
                continue
            (pasta / f"{self.id}_{grupo}.pdf").write_bytes(corpo)
            if os.environ.get("CE_B64"):   # PDF inteiro no log, para depurar o leitor fora do GitHub
                import base64
                b = base64.b64encode(corpo).decode()
                for i in range(0, len(b), 4000):
                    print(f"B64 {self.id}_{grupo} {b[i:i + 4000]}")
            n = sum(1 for *_x, c in linhas_do_pdf(corpo, grupo) if c[0] != "#DATA")
            print(f"\n[{self.id}] {grupo}: {n} linhas lidas de {url}")
            with pdfplumber.open(io.BytesIO(corpo)) as pdf:
                pg = pdf.pages[0]
                for ln in (pg.extract_text() or "").splitlines()[:30]:
                    print("    TXT", ln)
                if n == 0:
                    ws = pg.extract_words()
                    print("    WORDS", [(w["text"], round(w["x0"]), round(w["top"])) for w in ws[:90]])
                    print("    RECTS", sorted({(round(r["top"]), round(r["x0"]), round(r["width"]), round(r["height"]))
                                              for r in pg.rects + pg.lines})[:40])
        for d, ref in self.datas(page):
            print(f"\n[{self.id}] {d}: {[g for g, _ in ref]}")
            r = self.capturar(page, ref)
            if not r:
                continue
            for _p, _o, _m, cel in r[2]:
                print("    ROW", cel)
            for c in self.normalizar(r[2], d):
                print("     ->", c["conferencia"][:3], c["produto"], "|", c["detalhe"], "|", c["embalagem"], c["comum"])


COLETORES_CE = [ColetorCE(*u) for u in UNIDADES]
