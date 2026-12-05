"""CEASA-MS (Campo Grande) — boletim diário em planilha Excel (.xls), um arquivo por mês.

Página do ano: https://www.ceasa.ms.gov.br/boletim-<ano>/  (2021 em diante; 2020 em /2021-2/)
  Um link por mês para o .xls: .../wp-content/uploads/2026/10/OUTUBRO.xls
O arquivo do mês é atualizado no lugar a cada dia útil: tem as abas 'Menu' e '1' a '31', uma por
dia. Aba sem boletim ainda = modelo antigo (data de outro mês/ano e preços zerados): ignorada.

Aba do dia: 'Data:' na linha 7 (data do Excel) e blocos por seção (AVES, OVOS / CARNES / LATICÍNIOS /
CEREAIS E DIVERSOS / FRUTAS / HORTALIÇAS / PESCADOS), cada um com o cabeçalho
Produto | Embalagem | P. Minimo | P. M. Comum | P. Maximo | Situação (FRA, EST, FIR, AUS).
Preço por embalagem ('cx 23 kg', 'sc 18 a 20 kg', 'mç', 'dz'); o app calcula o R$/kg.
Ficam de fora: aves, carnes, laticínios e preços ao produtor (arroba, tonelada, '/ Produtor').
Se o site mudar, rode:  python -m coleta.run --discover MS
"""
import csv
import datetime as dt
import io
import os
import re
from html import unescape

from ..padronizar import cotacao, produto_detalhe, sem_acento
from .base import Coletor

URL_ANO = os.environ.get("CEASA_MS_URL", "https://www.ceasa.ms.gov.br/boletim-{ano}/")
MESES = {m: i for i, m in enumerate(["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO",
                                     "AGOSTO", "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO"], 1)}
SECOES_DENTRO = ("OVOS", "CEREAIS", "FRUTAS", "HORTALICAS", "PESCADOS")
SITUACAO_MS = {"FIR": "MFI", "FRA": "MFR", "EST": "ME"}
APELIDOS = {
    "LIMAO THAYTI": "Limão Tahiti",
    "LIMAO TAHITI": "Limão Tahiti",
    "MAMAO HAWAI": "Mamão Havaí",
    "ABOBRA": "Abóbora",
    "AIPIM MANDIOCA": "Aipim / Mandioca",
    "OVO": "Ovos",
    "PACU PACU": "Pacu",
    "MILHO AMARELO": "Milho Seco",
}
CORRIGE = [(r"\bExta\b", "Extra"), (r"\bNacioanl\b", "Nacional"), (r"\bAbóbra\b", "Abóbora"),
           (r"\bD´Anjour\b", "D'Anjou"), (r"\bGransmith\b", "Granny Smith"), (r"\bFlôr\b", "Flor")]
_CACHE = {}   # url do .xls -> {date: [linhas]}


def _norm(t):
    return re.sub(r"\s+", " ", sem_acento(unescape(str(t or ""))).upper()).strip()


def links_meses(html, ano):
    """Página do ano -> {(ano, mês): url do .xls}. O mês vem do nome do arquivo ou do texto do link."""
    out = {}
    for href, txt in re.findall(r'<a\b[^>]*href="([^"]+\.xlsx?)"[^>]*>(.*?)</a>', html, re.S | re.I):
        nome = _norm(re.sub(r"<[^>]+>", " ", txt)) + " " + _norm(href.rsplit("/", 1)[-1].rsplit(".", 1)[0])
        mes = next((n for m, n in MESES.items() if m in nome.replace("Ç", "C")), None)
        if mes:
            out[(ano, mes)] = unescape(href)
    return out


def embalagem_ms(e):
    """'cx 23 kg'->'CX 23 KG'; 'sc 18 a 20 kg'->'SC 18/20 KG'; 'cx18kg'->'CX 18 KG'; 'mç'->'MOLHO';
    'mç 6 uni'->'MC 6 UNID'; 'cx 8 uni'->'CX 8 UNID'; 'uni'->'UN'; 'cx 20 s 25 kg'->'CX 20/25 KG'."""
    t = _norm(e).replace("Ç", "C")
    t = re.sub(r"(?<=[A-Z])(?=\d)|(?<=\d)(?=[A-Z])", " ", t)   # 'CX18KG' -> 'CX 18 KG'
    t = re.sub(r"\bKS\b", "KG", t)
    t = re.sub(r"\bC/", "", t).strip()
    m = re.fullmatch(r"(CX|SC|FRD)\s+(\d+)\s+(?:A|S)\s+(\d+)\s+KG", t)
    if m:
        return f"{m.group(1)} {m.group(2)}/{m.group(3)} KG"
    m = re.fullmatch(r"(CX|FRD|PCT)\s+(\d+)\s+(?:UNI?D?|PCT|SC)\s+([\d,]+)\s*(ML|GRS?|G|L|LT)", t)
    if m:   # 'cx 20 uni 900 ml' -> 'CX 20 900ML' (caixa com 20 unidades)
        return f"{m.group(1)} {m.group(2)} {m.group(3)}{re.sub('GRS?', 'G', m.group(4))}"
    m = re.fullmatch(r"(CX|SC|FRD|MC)\s+(\d+)\s+UNI?D?", t)
    if m:
        return f"{m.group(1)} {m.group(2)} UNID"
    if t in ("MC", "MAÇO", "MACO"):
        return "MOLHO"
    if t in ("UNI", "UN", "UNID"):
        return "UN"
    return t


def _limpa(prod):
    """Nome do boletim -> (descrição sem origem, origem). 'Goiaba Vermelha: (MS)' -> ('Goiaba Vermelha', 'MS')."""
    p = str(prod).strip()
    for a, b in CORRIGE:
        p = re.sub(a, b, p)
    origem = ""
    m = re.search(r"\(([^)]*)\)\s*$", p)
    if m:
        dentro = m.group(1).strip()
        if re.fullmatch(r"[A-Z]{2,4}(?:\s*[/ ]\s*[A-Z]{2,4})*|Importado", dentro):
            origem = re.sub(r"\s*[/ ]\s*", "/", dentro)
        p = p[:m.start()]
    p = re.sub(r"\s*/\s*Climatizada\b", " Climatizada", p, flags=re.I)
    p = re.sub(r"\s*/\s*Atacado\b", "", p, flags=re.I)   # 'Milho Amarelo / Atacado' (produtor fica de fora)
    p = re.sub(r"[:\-/]+", " ", p)
    return re.sub(r"\s+", " ", p).strip(), origem


def linhas_do_xls(dados, ano, mes):
    """.xls do mês -> {date: [[seção, produto, embalagem, mín, comum, máx, situação], ...]}.
    Só as abas do próprio mês e com algum preço."""
    import xlrd

    wb = xlrd.open_workbook(file_contents=dados)
    out = {}
    for sh in wb.sheets():
        if not sh.name.strip().isdigit() or sh.nrows < 10:
            continue
        data = None
        for r in range(min(12, sh.nrows)):
            if _norm(sh.cell_value(r, 0)).startswith("DATA"):
                v = next((c.value for c in sh.row(r)[1:] if isinstance(c.value, float) and c.value > 30000), None)
                if v:
                    data = dt.date(*xlrd.xldate_as_tuple(v, wb.datemode)[:3])
                break
        if not data or (data.year, data.month) != (ano, mes):
            continue
        secao, linhas = "", []
        for r in range(sh.nrows):
            cel = [sh.cell_value(r, c) if c < sh.ncols else "" for c in range(6)]
            prod = str(cel[0]).strip()
            if not prod or _norm(prod) == "PRODUTO":
                continue
            if _norm(prod).startswith("SIGLAS"):
                break
            if all(str(x).strip() == "" for x in cel[1:]):
                if prod == prod.upper():
                    secao = prod
                continue
            num = lambda x: f"{x:.2f}".replace(".", ",") if isinstance(x, float) else str(x).strip()
            linhas.append([secao, prod, str(cel[1]).strip(), num(cel[2]), num(cel[3]), num(cel[4]), str(cel[5]).strip()])
        if any(l[4] not in ("", "0,00") for l in linhas):
            out[data] = linhas
    return out


class ColetorMS(Coletor):
    id = "MS"
    nome = "CEASA - Campo Grande (MS)"
    uf = "MS"
    janela_dias = 100   # a planilha do mês às vezes fica semanas sem atualizar

    def _texto(self, page, url):
        r = page.request.get(url, timeout=60000)
        if r.status == 404:
            return None
        if not r.ok:
            raise RuntimeError(f"HTTP {r.status} ao abrir {url}")
        return r.text()

    def _meses(self, page, anos):
        out = {}
        for ano in anos:
            html = self._texto(page, URL_ANO.format(ano=ano))
            if html:
                out.update(links_meses(html, ano))
        return out

    def _boletins(self, page, url, ano, mes):
        if url not in _CACHE:
            r = page.request.get(url, timeout=90000)
            if r.status == 404:
                _CACHE[url] = {}
            elif not r.ok:
                raise RuntimeError(f"HTTP {r.status} ao baixar {url}")
            else:
                corpo = r.body()
                if not corpo.startswith(b"\xd0\xcf\x11\xe0"):   # assinatura do .xls
                    raise RuntimeError(f"o arquivo não é .xls: {url}")
                _CACHE[url] = linhas_do_xls(corpo, ano, mes)
        return _CACHE[url]

    def datas(self, page):
        hoje = dt.date.today()
        ini = getattr(self, "inicio", None) or hoje - dt.timedelta(days=30)
        meses = self._meses(page, range(ini.year, hoje.year + 1))
        if not meses:
            raise RuntimeError("nenhum arquivo de mês na página (o site mudou? rode --discover MS)")
        out = []
        for (ano, mes), url in sorted(meses.items()):
            if (ini.year, ini.month) <= (ano, mes) <= (hoje.year, hoje.month):
                for d in sorted(self._boletins(page, url, ano, mes)):
                    if d >= ini:
                        out.append((d, f"{url}#{d.isoformat()}"))
        return out

    def capturar(self, page, ref):
        url, _, dia = ref.partition("#")
        d = dt.date.fromisoformat(dia)
        linhas = self._boletins(page, url, d.year, d.month).get(d)
        if not linhas:
            return None
        buf = io.StringIO()   # guarda só a aba do dia, em CSV (o .xls do mês muda todo dia)
        csv.writer(buf, delimiter=";").writerows(linhas)
        return buf.getvalue().encode("utf-8"), "csv", [(1, i, "xls", l) for i, l in enumerate(linhas)]

    def normalizar(self, linhas, data):
        brutas = []
        for _pag, _ordem, _met, cel in linhas:
            secao, prod, emb, mn, com, mx, sit = (list(cel) + [""] * 7)[:7]
            ns, np_, ne = _norm(secao).replace("Ç", "C"), _norm(prod), _norm(emb)
            if not any(s in ns for s in SECOES_DENTRO):
                continue
            if "PRODUTOR" in np_ or ne in ("@", "T") or np_.startswith(("ALGODAO", "SOJA", "AVES")):
                continue
            if com in ("", "0,00") or _norm(sit) == "AUS":
                continue
            desc, origem = _limpa(prod)
            brutas.append((desc, origem, embalagem_ms(emb), mn, com, mx, SITUACAO_MS.get(_norm(sit), "")))
        monta = lambda b, com_origem: cotacao(f"{b[0]} {b[1]}" if com_origem and b[1] else b[0], b[2], b[3], b[4],
                                              b[5], b[6], apelidos=APELIDOS)
        out = [monta(b, False) for b in brutas]
        chaves = {}
        for c in out:
            if c:
                k = (c["produto"], c["detalhe"], c["embalagem"])
                chaves[k] = chaves.get(k, 0) + 1
        # mesmo produto e embalagem com origens diferentes (Goiaba MS x SP): a origem vai para o detalhe
        out = [monta(b, True) if c and chaves[(c["produto"], c["detalhe"], c["embalagem"])] > 1 else c
               for b, c in zip(brutas, out)]
        out = [c for c in out if c]
        vistas = {}
        for c in out:
            k = (c["produto"], c["detalhe"], c["embalagem"])
            vistas[k] = vistas.get(k, 0) + 1
            if vistas[k] > 1:
                c["detalhe"] = f"{c['detalhe']} ({vistas[k]})".strip()
        novos = sorted({c["produto"] for c in out if produto_detalhe(c["produto"], APELIDOS)[0] is None})
        if novos:
            print(f"[MS] {data}: {len(novos)} produtos novos (entram em 'Outros'): {novos[:15]}")
        rev = [f"{c['produto']} {c['detalhe']} [{c['embalagem']}]" for c in out if c["conferencia"] != "validado"]
        if rev:
            print(f"[MS] {data}: {len(out) - len(rev)} validadas; {len(rev)} para revisar: {rev[:10]}")
        return out

    def discover(self, page, pasta):
        hoje = dt.date.today()
        meses = self._meses(page, [hoje.year])
        print(f"arquivos de mês em {hoje.year}: {len(meses)}")
        for am, url in sorted(meses.items()):
            print("   ", am, url)
        self.inicio = hoje.replace(day=1)
        ds = self.datas(page)
        print(f"boletins no mês: {len(ds)}" + (f", {ds[0][0]} a {ds[-1][0]}" if ds else ""))
        if ds:
            r = self.capturar(page, ds[-1][1])
            if r:
                (pasta / f"MS_{ds[-1][0]}.csv").write_bytes(r[0])
                cots = self.normalizar(r[2], ds[-1][0])
                print(f"\nMS {ds[-1][0]}: {len(cots)} cotações. Primeiras:")
                for c in cots[:8]:
                    print("   ", c)
