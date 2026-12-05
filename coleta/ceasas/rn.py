"""CEASA-RN (Natal) — boletim diário em PDF no Portal da Transparência.

Página: https://transparencia.ceasa.rn.gov.br/cotacoes
  Acordeão por ano ("Cotação de preços 2026"), uma linha por dia:
  '<span>12 de Novembro de 2026</span> - Pesquisa De Mercado' + link .../download/<id> (o PDF).
PDF (4 páginas): PRODUTO, UNIDADE, PROC., P. MÍNIMO, P.+ COMUM, P. MÁXIMO, P. KG, SIT. MERCADO
  'ABACAXI GRANDE CEM RN/PB R$ 600,00 R$ 700,00 R$ 700,00 R$ 4,67 ESTÁVEL'
  'CEBOLINHA MOLHO 100G RN R$ 1,80 ...'   'ACEROLA CX.PLAST.25kg RN R$ 150,00 ...'
A coluna P. KG já traz o preço por kg calculado pela CEASA: as embalagens por peso (caixa, saco,
pacote, bandeja em gramas) entram como R$/kg (mín./máx. na mesma proporção do comum).
Cento, unidade, molho, ovos e espigas ficam na unidade do boletim.
Se o site mudar, rode:  python -m coleta.run --discover RN
"""
import datetime as dt
import io
import os
import re
from html import unescape

from ..padronizar import cotacao, numero, produto_detalhe, sem_acento
from .base import Coletor

URL = os.environ.get("CEASA_RN_URL", "https://transparencia.ceasa.rn.gov.br/cotacoes")
MESES = {m: i for i, m in enumerate(["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO",
                                     "AGOSTO", "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO"], 1)}
SITUACAO_RN = {"ESTAVEL": "ME", "FIRME": "MFI", "EM ALTA": "MFI", "ALTA": "MFI", "FRACO": "MFR", "EM BAIXA": "MFR", "BAIXA": "MFR"}
APELIDOS = {
    "BANANA ANA NANICA": "Banana Nanica",
    "BANANA LEITE MACA": "Banana Maçã",
    "BANANA PACOVAN": "Banana Pacovan",
    "BANANA COMPRIDA": "Banana Terra",
    "MAMAO HAWAI": "Mamão Havaí",
    "JERIMUM": "Abóbora",
    "MACAXEIRA": "Aipim / Mandioca",
    "PEPINO AODAI": "Pepino",
    "COCO SECO": "Coco Seco",
    "COCO VERDE": "Coco Verde",
    "MARACUJA": "Maracujá Azedo",
    "AIPO": "Salsão",
    "SALSINHA SALSA": "Salsa",
    "INHAME CARA": "Inhame",
    "FEIJAO CARIOQUINHA": "Feijão Carioca",
    "ACUCAR": "Açúcar",
}
UNIDADE = re.compile(
    r"\s+(KG|CEM|UMA|UN|MOLHO\s+\d+\s*G|BANDE[JK]A\s+\d+\s*G|BAND\.?\s*\d+\s*UND|POTE\s+\d+\s*G|\d+\s*ML|\d+\s*G|"
    r"\d+\s*ESPIGAS|PCT\.?\s*\d+\s*UNDS?\.?|\d+\s*KG|"
    r"(?:CX|CAIXA|SCO?|SACO|FARDO|PACOTE)[A-Z. ]*?\s*\d+(?:,\d+)?\s*KG)$", re.I)
LINHA = re.compile(r"^(.*?)\s+R\$\s*([\d.,]+)\s+R\$\s*([\d.,]+)\s+R\$\s*([\d.,]+)\s+R\$\s*([\d.,]+)\s*(.*)$")
PROC = re.compile(r"^[A-Z]{2}(?:/[A-Z]{2})*'?$|^\d+$")


def _norm(t):
    return re.sub(r"\s+", " ", sem_acento(unescape(str(t or ""))).upper()).strip()


def itens_da_pagina(html):
    """Página de cotações -> {date: url do PDF} (todas as linhas de todos os anos)."""
    out = {}
    for d, m, a, url in re.findall(
            r"(\d{1,2})\s+de\s+([A-Za-zçÇ]+)\s+de\s+(\d{4})</span>.*?href=\"([^\"]*/download/\d+)\"", html, re.S):
        mes = MESES.get(_norm(m).replace("Ç", "C"))
        if mes:
            out.setdefault(dt.date(int(a), mes, int(d)), unescape(url))
    return out


def linhas_do_pdf(dados):
    """PDF -> [(pagina, ordem, 'pdf', [produto, unidade, procedência, mín, comum, máx, p_kg, situação])]."""
    import pdfplumber

    out = []
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        for npag, pg in enumerate(pdf.pages, 1):
            for txt in (pg.extract_text() or "").splitlines():
                m = LINHA.match(txt.strip())
                if not m:
                    continue
                antes, mn, com, mx, pkg, sit = m.groups()
                partes = antes.split()
                proc = partes.pop() if partes and PROC.match(partes[-1]) else ""
                resto = " ".join(partes)
                u = UNIDADE.search(resto)
                prod, unid = (resto[:u.start()], u.group(1)) if u else (resto, "")
                out.append((npag, len(out), "pdf", [prod.strip(), unid.strip(), proc.strip("'"), mn, com, mx, pkg, sit.strip()]))
    return out


def _desc(p):
    p = re.sub(r"\bTÃMARA\b", "TÂMARA", p)
    p = re.sub(r"\(AIPIM\)", "", p)
    p = re.sub(r"\(([^)]*)\)", lambda m: "" if re.search(r"\d|cx|bdj", m.group(1), re.I) else f" {m.group(1)} ", p)
    p = re.sub(r"\bIMP(ORT)?\.(?=\s|$)", "IMPORTADA", p, flags=re.I)
    p = re.sub(r"\bNAC\.(?=\s|$)", "NACIONAL", p, flags=re.I)
    p = re.sub(r"[*/]", " ", p)
    return re.sub(r"\s+", " ", p).strip()


def embalagem_rn(unid, prod):
    """Unidade do boletim -> (embalagem do app, usar_preco_kg).
    Peso (caixa, saco, pacote, bandeja/pote em g, KG) -> ('KG', True): usa a coluna P. KG.
    Contagem: CEM -> CENTO; UMA -> UN; MOLHO -> MOLHO; BAND.30UND -> BDJ 30 UNID; 50 ESPIGAS -> SC 50 UNID."""
    u = _norm(unid).replace(".", " ")
    u = re.sub(r"(?<=\d)(?=[A-Z])|(?<=[A-Z])(?=\d)", " ", u)
    u = re.sub(r"\s+", " ", u).strip()
    if u == "CEM":
        return "CENTO", False
    if u in ("UMA", "UN"):
        return "UN", False
    if u.startswith("MOLHO") and not _norm(prod).startswith("BROCOLIS"):
        return "MOLHO", False
    m = re.match(r"(?:BAND|PCT)\s*(\d+)\s*UNDS?", u)
    if m:
        return f"{'BDJ' if u.startswith('BAND') else 'PCT'} {m.group(1)} UNID", False
    m = re.match(r"(\d+)\s*ESPIGAS", u)
    if m:
        return f"SC {m.group(1)} UNID", False
    if u == "" or re.search(r"\bKG\b|\d\s*G\b|\bML\b", u):
        return "KG", True
    return u, False


class ColetorRN(Coletor):
    id = "RN"
    nome = "CEASA - Natal (RN)"
    uf = "RN"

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
        itens = itens_da_pagina(self._get(page, URL) or "")
        if not itens:
            raise RuntimeError("nenhum boletim na página (o site mudou? rode --discover RN)")
        return sorted((d, u) for d, u in itens.items() if ini <= d <= hoje)

    def capturar(self, page, ref):
        corpo = self._get(page, ref, binario=True)
        if not corpo or not corpo.startswith(b"%PDF"):
            return None
        linhas = linhas_do_pdf(corpo)
        return (corpo, "pdf", linhas) if linhas else None

    def normalizar(self, linhas, data):
        out, embs = [], []
        for _pag, _ordem, _met, cel in linhas:
            prod, unid, _proc, mn, com, mx, pkg, sit = (list(cel) + [""] * 8)[:8]
            emb, por_kg = embalagem_rn(unid, prod)
            c_com, c_kg = numero(com), numero(pkg)
            if not c_com:
                continue
            if por_kg:
                if not c_kg:
                    continue
                f = c_kg / c_com   # mín. e máx. na mesma proporção do comum
                br = lambda v: (f"{numero(v) * f:.2f}".replace(".", ",") if numero(v) else "")
                mn, com, mx = br(mn), f"{c_kg:.2f}".replace(".", ","), br(mx)
            c = cotacao(_desc(prod), emb, mn, com, mx, SITUACAO_RN.get(_norm(sit), ""), apelidos=APELIDOS)
            if c:
                out.append(c)
                embs.append(_norm(unid) if por_kg and _norm(unid) not in ("", "KG") else "")
        # mesmo produto em R$/kg vindo de embalagens diferentes (KG x CX 14KG; bandeja x caixa):
        # a embalagem original vai para o detalhe
        cont = {}
        for c in out:
            k = (c["produto"], c["detalhe"], c["embalagem"])
            cont[k] = cont.get(k, 0) + 1
        for c, e in zip(out, embs):
            if e and cont[(c["produto"], c["detalhe"], c["embalagem"])] > 1:
                c["detalhe"] = f"{c['detalhe']} {e}".strip()
        vistas = {}
        for c in out:
            k = (c["produto"], c["detalhe"], c["embalagem"])
            vistas[k] = vistas.get(k, 0) + 1
            if vistas[k] > 1:
                c["detalhe"] = f"{c['detalhe']} ({vistas[k]})".strip()
        novos = sorted({c["produto"] for c in out if produto_detalhe(c["produto"], APELIDOS)[0] is None})
        if novos:
            print(f"[RN] {data}: {len(novos)} produtos novos (entram em 'Outros'): {novos[:15]}")
        rev = [f"{c['produto']} {c['detalhe']} [{c['embalagem']}]" for c in out if c["conferencia"] != "validado"]
        if rev:
            print(f"[RN] {data}: {len(out) - len(rev)} validadas; {len(rev)} para revisar: {rev[:10]}")
        return out

    def discover(self, page, pasta):
        html = self._get(page, URL) or ""
        (pasta / "rn_pagina.html").write_text(html, encoding="utf-8")
        itens = itens_da_pagina(html)
        print(f"boletins na página: {len(itens)}" + (f", {min(itens)} a {max(itens)}" if itens else ""))
        if itens:
            d = max(itens)
            r = self.capturar(page, itens[d])
            if r:
                (pasta / f"RN_{d}.pdf").write_bytes(r[0])
                cots = self.normalizar(r[2], d)
                print(f"\nRN {d}: {len(cots)} cotações. Primeiras:")
                for c in cots[:8]:
                    print("   ", c)
