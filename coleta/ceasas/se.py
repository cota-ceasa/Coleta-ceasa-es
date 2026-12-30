"""CEASA de Aracaju (SE) — preços médios de atacado da EMDAGRO, um PDF por semana com 2 a 4 dias.

Página: https://emdagro.se.gov.br/precos-medios-semanais-atacado-e-varejo/
  Links 'PREÇOS DE ATACADO CEASA SEMANAL 22 E 24 DE SETEMBRO 2026' -> .../wp-content/uploads/...pdf
  (a página também tem varejo do Mercado Central e do Augusto Franco: ficam de fora).
PDF: 'PREÇOS MÉDIOS DE ATACADO - CEASA MÊS: SETEMBRO ANO: 2026', cabeçalho com os dias
  ('22 24 MÉDIO MÁXIMO MÍNIMO MODA') e uma linha por produto:
  'Limão taiti Cx 25 kg 250,00 260,00 255,00 260,00 250,00 #N/D'
Cada coluna de dia vira um boletim daquele dia (preço do dia = comum; sem mín./máx. diários).
Produtos de origem animal ficam de fora, menos os ovos.
Se o site mudar, rode:  python -m coleta.run --discover SE
"""
import datetime as dt
import io
import os
import re
from html import unescape

from ..padronizar import cotacao, produto_detalhe, sem_acento
from .base import Coletor

URL = os.environ.get("CEASA_SE_URL", "https://emdagro.se.gov.br/precos-medios-semanais-atacado-e-varejo/")
MESES = {"JAN": 1, "FEV": 2, "MAR": 3, "ABR": 4, "MAI": 5, "JUN": 6, "JUL": 7, "AGO": 8, "SET": 9, "OUT": 10, "NOV": 11, "DEZ": 12}
APELIDOS = {
    "LIMAO TAITI": "Limão Tahiti",
    "MAMAO HAWAI": "Mamão Havaí",
    "MILHO EM GRAO": "Milho Seco",
    "MARACUJA": "Maracujá Azedo",
    "ABOBORA DE LEITE": "Abóbora",
    "MACAXEIRA": "Aipim / Mandioca",
    "FEIJAO CARIOQUINHA": "Feijão Carioca",
    "CEBOLA PERA": "Cebola",
    "OVO": "Ovos",
    "UVA SEM SEMENTE": "Uva (outras)",
}
VALOR = re.compile(r"^(?:\d{1,3}(?:\.\d{3})*,\d{2}|#N/D|\(\.\.\.\)|-)$")
UNID = re.compile(r"\s+((?:Cx|Sco?|Sc|Frd)?\s*\d+(?:,\d+)?\s*(?:kg|dz)|Cento|kg|arr|dz|un|Mç)$", re.I)


def _norm(t):
    return re.sub(r"\s+", " ", sem_acento(unescape(str(t or ""))).upper()).strip()


def itens_da_pagina(html):
    """Página -> [(date do último dia citado, título, url do PDF)], só ATACADO CEASA."""
    out = []
    for href, txt in re.findall(r'<a[^>]+href="([^"]+\.pdf)"[^>]*>(.*?)</a>', html, re.S | re.I):
        t = _norm(re.sub(r"<[^>]+>", " ", txt)).replace("_", " ")
        if "ATACADO" not in t or "CEASA" not in t:
            continue
        m = re.search(r"(\d{1,2})\s*(?:DE\s+)?(JAN|FEV|MAR|ABR|MAI|JUN|JUL|AGO|SET|OUT|NOV|DEZ)[A-Z]*(?:\s*(?:DE\s+)?(\d{4}))?", t)
        if m:
            mes, dia = MESES[m.group(2)], int(m.group(1))
            if m.group(3):
                ano = int(m.group(3))
            else:   # desde out/2026 o título não traz o ano ("... 13, 15 E 20 DE OUTUBRO"): o mais recente possível
                hoje = dt.date.today()
                ano = hoje.year if (mes, dia) <= (hoje.month, hoje.day) else hoje.year - 1
            try:
                out.append((dt.date(ano, mes, dia), t, unescape(href)))
            except ValueError:
                pass
            continue
        n = re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b", t)   # data em números (ex.: 22/10/2026)
        if n:
            try:
                out.append((dt.date(int(n.group(3)), int(n.group(2)), int(n.group(1))), t, unescape(href)))
            except ValueError:
                pass
    return out


def tabela_do_pdf(dados):
    """PDF -> {date: [[produto, unidade, preço do dia, seção], ...]} (uma entrada por coluna de dia)."""
    import pdfplumber

    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        linhas = [l.strip() for pg in pdf.pages for l in (pg.extract_text() or "").splitlines()]
    cab = " ".join(linhas[:8])
    m = re.search(r"M[EÊ]S:\s*([A-ZÇ]+)\s+ANO:\s*(\d{4})", _norm(cab))
    if not m:
        return {}
    mes, ano = MESES.get(m.group(1)[:3]), int(m.group(2))
    dias = []
    for l in linhas:
        if "MEDIO" in _norm(l) and "MODA" in _norm(l):
            dias = [int(x) for x in re.findall(r"\b(\d{1,2})\b", l.split("M")[0])]
            break
    if not mes or not dias:
        return {}
    datas = []
    for d in dias:
        try:
            datas.append(dt.date(ano, mes, d))
        except ValueError:
            datas.append(None)
    out = {d: [] for d in datas if d}
    secao, sobra = "VEGETAL", []
    for l in linhas:
        n = _norm(l)
        if "ORIGEM ANIMAL" in n:
            secao = "ANIMAL"
        toks = l.split()
        if toks and all(VALOR.match(t) for t in toks):   # números que caíram na linha de cima
            sobra = toks
            continue
        k = len(toks)
        while k > 0 and VALOR.match(toks[k - 1]):
            k -= 1
        vals = sobra + toks[k:]
        sobra = []
        if len(vals) < len(dias) + 4 or k == 0:
            continue
        nome = " ".join(toks[:k])
        u = UNID.search(nome)
        prod, unid = (nome[:u.start()], u.group(1)) if u else (nome, "")
        for d, v in zip(datas, vals[:len(dias)]):
            if d and re.match(r"\d", v):
                out[d].append([prod.strip(), unid.strip(), v, secao])
    return {d: l for d, l in out.items() if l}


def embalagem_se(u):
    """'Cx 25 kg'->'CX 25 KG'; 'Sco 50 Kg'/'Sc20 Kg'->'SC 50 KG'; '15 Kg'->'SC 15 KG'; 'Cx30 dz'->'CX 30 DZ';
    'Cento'->'CENTO'; 'kg'->'KG'; 'Cx 1,2 kg'->'CX 1,2 KG'."""
    t = re.sub(r"(?<=[A-Z])(?=\d)|(?<=\d)(?=[A-Z])", " ", _norm(u))
    t = re.sub(r"\bSCO\b", "SC", t)
    if t == "CENTO":
        return "CENTO"
    m = re.fullmatch(r"(?:(CX|SC|FRD)\s+)?([\d,]+)\s+(KG|DZ)", t)
    if m:
        return f"{m.group(1) or ('CX' if m.group(3) == 'DZ' else 'SC')} {m.group(2)} {m.group(3)}"
    return t


class ColetorSE(Coletor):
    id = "SE"
    nome = "CEASA - Aracaju (SE)"
    uf = "SE"
    janela_dias = 100   # a EMDAGRO publica com 1 a 2 meses de atraso
    _cache = {}

    def _get(self, page, url, binario=False):
        r = page.request.get(url, timeout=90000)
        if r.status == 404:
            return None
        if not r.ok:
            raise RuntimeError(f"HTTP {r.status} ao abrir {url}")
        return r.body() if binario else r.text()

    def _tabela(self, page, url):
        if url not in self._cache:
            corpo = self._get(page, url, binario=True)
            self._cache[url] = tabela_do_pdf(corpo) if corpo and corpo.startswith(b"%PDF") else {}
        return self._cache[url]

    def datas(self, page):
        hoje = dt.date.today()
        ini = getattr(self, "inicio", None) or hoje - dt.timedelta(days=30)
        html = self._get(page, URL) or ""
        itens = itens_da_pagina(html)
        if not itens:
            raise RuntimeError("nenhum boletim de atacado na página (o site mudou? rode --discover SE)")
        # diagnóstico: o último boletim reconhecido e os PDFs da página que não foram reconhecidos
        # (se o site mudar o nome dos arquivos, os novos aparecem aqui)
        print(f"[SE] boletim de atacado mais recente na página: {max(i[0] for i in itens)}", flush=True)
        outros = [_norm(re.sub(r"<[^>]+>", " ", t))[:90] for h, t in re.findall(r'<a[^>]+href="([^"]+\.pdf)"[^>]*>(.*?)</a>', html, re.S | re.I)
                  if h not in {i[2] for i in itens}]
        if outros:
            print(f"[SE] {len(outros)} outros PDFs na página; primeiros: {outros[:6]}", flush=True)
        out = {}
        for ult, _t, url in itens:
            if ult < ini - dt.timedelta(days=14):   # o PDF cobre até ~2 semanas antes do último dia citado
                continue
            for d in self._tabela(page, url):
                if ini <= d <= hoje:
                    out.setdefault(d, f"{url}#{d.isoformat()}")
        return sorted(out.items())

    def capturar(self, page, ref):
        url, _, dia = ref.partition("#")
        linhas = self._tabela(page, url).get(dt.date.fromisoformat(dia))
        if not linhas:
            return None
        texto = "\n".join(";".join(l) for l in linhas)   # guarda só o dia, em CSV (o PDF tem a semana)
        return texto.encode("utf-8"), "csv", [(1, i, "pdf", l) for i, l in enumerate(linhas)]

    def normalizar(self, linhas, data):
        out = []
        for _pag, _ordem, _met, cel in linhas:
            prod, unid, preco, secao = (list(cel) + [""] * 4)[:4]
            if secao == "ANIMAL" and not _norm(prod).startswith("OVO"):
                continue
            p = re.sub(r"\(Aipim\)", "", prod, flags=re.I)
            c = cotacao(p, embalagem_se(unid), "", preco, "", "", apelidos=APELIDOS)
            if c:
                out.append(c)
        novos = sorted({c["produto"] for c in out if produto_detalhe(c["produto"], APELIDOS)[0] is None})
        if novos:
            print(f"[SE] {data}: {len(novos)} produtos novos (entram em 'Outros'): {novos[:15]}")
        rev = [f"{c['produto']} {c['detalhe']} [{c['embalagem']}]" for c in out if c["conferencia"] != "validado"]
        if rev:
            print(f"[SE] {data}: {len(out) - len(rev)} validadas; {len(rev)} para revisar: {rev[:10]}")
        return out

    def discover(self, page, pasta):
        html = self._get(page, URL) or ""
        (pasta / "se_pagina.html").write_text(html, encoding="utf-8")
        itens = itens_da_pagina(html)
        print(f"PDFs de atacado na página: {len(itens)}")
        for d, t, u in itens[:5]:
            print("   ", d, t, u)
        if itens:
            tab = self._tabela(page, itens[0][2])
            print("dias no PDF mais novo:", sorted(tab))
            if tab:
                d = max(tab)
                cots = self.normalizar([(1, i, "pdf", l) for i, l in enumerate(tab[d])], d)
                print(f"\nSE {d}: {len(cots)} cotações. Primeiras:")
                for c in cots[:8]:
                    print("   ", c)
