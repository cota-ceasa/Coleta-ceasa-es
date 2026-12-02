"""CEASA-PE (Recife) — cotação em páginas HTML, uma por grupo de produtos.

Páginas:
  https://www.ceasape.org.br/cotacao                         -> links dos grupos (/cotacao/<grupo>)
  https://www.ceasape.org.br/cotacao/frutas?data=16/11/2026  -> tabela do grupo naquela data
Colunas: Produto | Und. | Proced. | Tipo | Pr.Min. | Pr.M.Com. | Pr.Máx. | Sit.Merc. (Est/Fir/Fra/Aus)
Dia sem cotação: "Nenhum produto encontrado para esta cotação". O campo de data da página diz qual dia
foi mostrado; se for outro dia, o grupo é ignorado naquela data.
Todos os grupos entram (frutas, hortaliças, carnes e laticínios etc.); 'Aus' (ausente, preço 0) fica de fora.
Se o site mudar, rode:  python -m coleta.run --discover PE
"""
import datetime as dt
import json
import os
import re
from html import unescape
from urllib.parse import urljoin

from ..padronizar import cotacao, nome_novo, produto_detalhe, sem_acento
from .ba import ColetorBA
from .base import parse_data

URL = os.environ.get("CEASA_PE_URL", "https://www.ceasape.org.br/cotacao")
# usados só se a página principal não listar os grupos
GRUPOS_PADRAO = ("frutas", "hortalicas", "carnes-e-laticinios")
APELIDOS = {
    "LIMAO TAITI": "Limão Tahiti",
    "LIMAO TAHITI": "Limão Tahiti",
    "MAMAO HAVAI": "Mamão Havaí",
    "MAMAO HAWAI": "Mamão Havaí",
    "LARANJA BAHIA": "Laranja Baía",
    "BATATINHA": "Batata",
    "BATATA INGLESA": "Batata",
    "MARACUJA": "Maracujá Azedo",
    "PIMENTAO": "Pimentão Verde",
}
SITUACAO_PE = {"EST": "ME", "FIR": "MFI", "FRA": "MFR"}
EMB = {"CX": "CX", "CAIXA": "CX", "SC": "SC", "SACO": "SC", "FARDO": "FRD", "FD": "FRD", "PCT": "PCT",
       "PACOTE": "PCT", "BDJ": "BDJ", "BANDEJA": "BDJ", "ENG": "ENG", "ENGRADADO": "ENG"}
_CACHE = {}


def _norm(t):
    return re.sub(r"\s+", " ", sem_acento(unescape(re.sub(r"<[^>]+>", " ", t or ""))).upper()).strip()


def _txt(t):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()


def embalagem_pe(u):
    """Unidade da CEASA-PE -> forma que emb_info entende.
    'Kg'->'KG'; '15Kg'->'CX 15 KG' (arroba: preço da embalagem / peso); 'Cx.20Kg'->'CX 20 KG';
    'Fardo.5 Kg'/'Fardo-5KG'->'FRD 5 KG'; 'Sc.50Kg'->'SC 50 KG'; 'Dz'->'DZ'; 'Cx.30Dz'->'CX 30 DZ';
    'Und'->'UN'; 'Cento'->'CENTO'; 'Mol'/'Maço'->'MOLHO'."""
    e = _norm(u).replace("DUZIAS", "DZ").replace("DUZIA", "DZ")
    e = re.sub(r"[.\-/]", " ", e)
    e = re.sub(r"(\d)\s*(KG|DZ|UN|UND|UNID)\b", r"\1 \2", e)
    e = re.sub(r"\b(KGS?|QUILOS?|KILOS?)\b", "KG", e)
    e = re.sub(r"\bC\b", " ", e)          # 'Cx c/ 20Kg'
    e = re.sub(r"([A-Z])(\d)", r"\1 \2", e)   # 'CX12' -> 'CX 12'
    e = re.sub(r"\s+", " ", e).strip()
    m = re.match(r"([A-Z]+) (\d+) ?(?:UNID|UND|UN)\b", e)   # 'CX 12 UNID 1L', 'CX 12UNID200GRS'
    if m:
        return f"{EMB.get(m.group(1), 'CX')} {m.group(2)} UNID"
    if e in ("KG",):
        return "KG"
    if e in ("DZ",):
        return "DZ"
    if e in ("UN", "UND", "UNID", "UNIDADE"):
        return "UN"
    if e == "CENTO":
        return "CENTO"
    if re.match(r"(MOL|MOLHO|MACO|MC)\b", e):
        return "MOLHO"
    m = re.fullmatch(r"([A-Z]+)?\s*(\d+(?:,\d+)?)\s*(KG|DZ|UN|UND|UNID)?", e)
    if m:
        tipo, n, u2 = m.group(1), m.group(2), m.group(3) or "KG"
        pref = EMB.get(tipo or "CX", "CX")
        if u2 == "DZ":
            return f"CX {n} DZ" if pref == "CX" else e
        if u2 in ("UN", "UND", "UNID"):
            return f"{pref} {n} UNID"
        return f"{pref} {n} KG"
    return e


def grupos(html):
    """Página principal -> [(slug, url)] dos grupos de produtos."""
    out = {}
    for href, slug in re.findall(r'href="((?:https?://[^"]*)?/cotacao/([a-z0-9-]+))/?(?:\?[^"]*)?"', html, re.I):
        if slug.lower() not in out:
            out[slug.lower()] = urljoin(URL, unescape(href))
    return list(out.items())


def linhas_html(html, grupo):
    """HTML de um grupo -> ('dd/mm/aaaa' mostrada, título, [celulas])."""
    d = re.search(r'name="data"[^>]*value="([^"]*)"', html) or re.search(r'value="([^"]*)"[^>]*name="data"', html)
    tit = re.search(r'<h2 class="title">(.*?)</h2>', html, re.S)
    out = []
    corpo = re.search(r"<tbody>(.*?)</tbody>", html, re.S)
    for tr in re.findall(r'<tr class="tr">(.*?)</tr>', corpo.group(1) if corpo else "", re.S):
        tds = [_txt(t) for t in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(tds) >= 8:
            out.append([grupo] + tds[:8])
    return (d.group(1) if d else ""), _txt(tit.group(1)) if tit else grupo, out


class ColetorPE(ColetorBA):
    id = "PE"
    nome = "CEASA - Recife (PE)"
    uf = "PE"
    url_lista = URL

    def _grupos(self, page):
        if "g" not in _CACHE:
            gs = grupos(self._abrir(page, URL))
            if not gs:
                print("[PE] a página não listou os grupos; usando a lista padrão")
                gs = [(s, f"{URL}/{s}") for s in GRUPOS_PADRAO]
            print(f"[PE] grupos: {[s for s, _ in gs]}")
            _CACHE["g"] = gs
        return _CACHE["g"]

    def datas(self, page):
        """O site aceita qualquer data no formulário: tenta todo dia útil (seg a sáb) do período."""
        hoje = dt.date.today()
        ini = getattr(self, "inicio", None) or hoje - dt.timedelta(days=30)
        self._grupos(page)
        n = (hoje - ini).days
        return [(d, d) for d in (ini + dt.timedelta(days=i) for i in range(n + 1)) if d.weekday() < 6]

    def capturar(self, page, ref):
        data_txt = ref.strftime("%d/%m/%Y")
        linhas, bruto = [(1, 0, "html", ["#DATA", data_txt])], {}
        for slug, url in self._grupos(page):
            sep = "&" if "?" in url else "?"
            html = self._abrir(page, f"{url}{sep}data={data_txt}")
            mostrada, titulo, cels = linhas_html(html, slug)
            if mostrada and parse_data(mostrada) != ref:
                continue   # o site mostrou outro dia: não é a cotação pedida
            bruto[slug] = {"data": mostrada, "titulo": titulo, "linhas": cels}
            for c in cels:
                linhas.append((1, len(linhas), "html", c))
            page.wait_for_timeout(500)
        if len(linhas) == 1:
            return None
        return json.dumps(bruto, ensure_ascii=False).encode("utf-8"), "json", linhas

    def normalizar(self, linhas, data):
        out = []
        for _pag, _ordem, _met, cel in linhas:
            cel = list(cel)
            if cel[0] == "#DATA":
                continue
            _grupo, prod, und, proc, tipo, mn, com, mx, sit = (cel + [""] * 9)[:9]
            s = _norm(sit)
            if not prod or s.startswith("AUS"):
                continue
            num = lambda v: re.sub(r"[^\d.,]", "", v or "")
            desc = f"{prod} {tipo}".strip()
            if "IMPORT" in _norm(proc) and "IMPORT" not in _norm(desc):
                desc += " IMPORTADO"
            c = cotacao(desc, embalagem_pe(und), num(mn), num(com), num(mx), SITUACAO_PE.get(s[:3], ""),
                        apelidos=APELIDOS)
            if c:
                if produto_detalhe(desc, APELIDOS)[0] is None:   # produto novo: nome = Produto, detalhe = Tipo
                    c["produto"], c["detalhe"] = nome_novo(prod), _norm(tipo)
                out.append(c)
        vistas = {}
        for c in out:   # mesmo produto/tipo/embalagem com procedências diferentes: a 2ª ganha " (2)"
            k = (c["produto"], c["detalhe"], c["embalagem"])
            vistas[k] = vistas.get(k, 0) + 1
            if vistas[k] > 1:
                c["detalhe"] = f"{c['detalhe']} ({vistas[k]})".strip()
        novos = sorted({c["produto"] for c in out if produto_detalhe(c["produto"], APELIDOS)[0] is None})
        if novos:
            print(f"[PE] {data}: {len(novos)} produtos novos (entram em 'Outros'): {novos[:15]}")
        rev = [f"{c['produto']} {c['detalhe']} [{c['embalagem']}]" for c in out if c["conferencia"] != "validado"]
        if rev:
            print(f"[PE] {data}: {len(out) - len(rev)} validadas; {len(rev)} para revisar: {rev[:10]}")
        return out

    def discover(self, page, pasta):
        html = self._abrir(page, URL)
        (pasta / "pe_cotacao.html").write_text(html, encoding="utf-8")
        try:
            page.screenshot(path=str(pasta / "pagina.png"), full_page=True)
        except Exception:  # noqa: BLE001
            pass
        gs = self._grupos(page)
        unidades = set()
        for slug, url in gs:
            h = self._abrir(page, url)
            (pasta / f"pe_{slug}.html").write_text(h, encoding="utf-8")
            mostrada, titulo, cels = linhas_html(h, slug)
            unidades |= {c[2] for c in cels}
            print(f"\n[PE] {slug} ({titulo}): data {mostrada}, {len(cels)} linhas")
            for c in cels:
                print("    ROW", json.dumps(c[1:], ensure_ascii=False))
            d = parse_data(mostrada)
            if d and cels:
                cots = self.normalizar([(1, i, "html", c) for i, c in enumerate(cels)], d)
                for c in cots:
                    print("     ->", c["conferencia"][:3], c["produto"], "|", c["detalhe"], "|", c["embalagem"], c["comum"])
        print("\n[PE] unidades:", {u: embalagem_pe(u) for u in sorted(unidades)})
        selects = re.findall(r"<select[^>]*>.*?</select>", html, re.S)
        print("[PE] selects na página principal:", [_txt(s)[:200] for s in selects])
