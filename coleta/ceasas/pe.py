"""CEASA-PE (Recife) — cotação em páginas HTML, uma por grupo de produtos.

Páginas:
  https://www.ceasape.org.br/cotacao                         -> links dos grupos (/cotacao/<grupo>)
  https://www.ceasape.org.br/cotacao/frutas?data=16/11/2026  -> tabela do grupo naquela data
Colunas: Produto | Und. | Proced. | Tipo | Pr.Min. | Pr.M.Com. | Pr.Máx. | Sit.Merc. (Est/Fir/Fra/Aus)
Dia sem cotação: "Nenhum produto encontrado para esta cotação". O campo de data da página diz qual dia
foi mostrado; se for outro dia, o grupo é ignorado naquela data.
Todos os 7 grupos entram (aves e ovos, carnes e laticínios, cereais e diversos, flores, frutas, hortaliças,
pescados). Linha sem preço (R$ 0,00 / 'Aus') fica de fora. O site só tem a praça de Recife.
Se o site mudar, rode:  python -m coleta.run --discover PE
"""
import datetime as dt
import json
import os
import re
from html import unescape
from urllib.parse import urljoin

from ..padronizar import cotacao, nome_novo, numero, produto_detalhe, sem_acento
from .ba import ColetorBA
from .base import parse_data

URL = os.environ.get("CEASA_PE_URL", "https://www.ceasape.org.br/cotacao")
# usados só se a página principal não listar os grupos
GRUPOS_PADRAO = ("aves-e-ovos", "carnes-e-laticinios", "cereais-e-diversos", "flores", "frutas", "hortalicas",
                 "pescados")
APELIDOS = {
    "LIMAO TAITI": "Limão Tahiti",
    "LIMAO TAHITI": "Limão Tahiti",
    "MAMAO HAVAI": "Mamão Havaí",
    "MAMAO HAWAI": "Mamão Havaí",
    "MAMAO FORMOSA": "Mamão Formosa",
    "LARANJA BAHIA": "Laranja Baía",
    "BATATINHA": "Batata",
    "BATATA INGLESA": "Batata",
    "MARACUJA": "Maracujá Azedo",
    "PIMENTAO": "Pimentão Verde",
    "BANANA COMPRIDA": "Banana Terra",
    "SIRIGUELA": "Seriguela",
    "AIPO": "Salsão",
    "FEIJAO MACASSAR": "Feijão Fradinho",
    "FEIJAO CARIOQUINHA": "Feijão Carioca",
    "MILHO": "Milho Seco",          # 'MILHO VERDE' casa antes (mais palavras)
    "COCO SECO": "Coco Seco",
    "COCO VERDE": "Coco Verde",
    "CAMARAO": "Camarão",
    # carnes e laticínios
    "FRANGO": "Frango",
    "BOVINA": "Carne Bovina",
    "SUINA": "Carne Suína",
    "CAPRINO OVINO": "Carne Caprina/Ovina",
    "CHARQUE BOVINA": "Charque",
    "LEITE INTEGRAL": "Leite",
    "MANTEIGA COMUM": "Manteiga",
    "QUEIJO MUSSARELA": "Queijo Mussarela",
    "OLEO SOJA": "Óleo de Soja",
    "FARINHA DE TRIGO": "Farinha de Trigo",
    # flores
    "ALPINEA": "Alpínia",
    "BOCA DE LEAO": "Boca-de-leão",
    "CARINHO DE MAE": "Carinho-de-mãe",
    "CELSA": "Celósia",
    "CHUVA DE PRATA": "Chuva-de-prata",
    "COPO DE LEITE": "Copo-de-leite",
    "MONSENHOR": "Crisântemo",
    "HELICONIA": "Helicônia",
    "CRAVO": "Cravo (flor)",          # nomes com sufixo para não pegar 'cravo-da-índia' / 'castanha-do-pará'
    "CASTANHA": "Castanha (peixe)",   # de outras praças
}
# erros de digitação do site (texto cru do Produto)
CORRIGE = {"OVOS VEMELHO": "OVOS VERMELHO", "CARA SO TOME": "CARA SAO TOME"}
# produto genérico: o nome de verdade está no Tipo (ex.: 'PEIXE DE ÁGUA SALGADA' + 'CORVINA')
SO_TIPO = ("PEIXE DE AGUA SALGADA", "AVES DE GRANJA ABATIDAS", "CARNES FRESCAS")
SITUACAO_PE = {"EST": "ME", "FIR": "MFI", "FRA": "MFR"}
EMB = {"CX": "CX", "CAIXA": "CX", "LATA": "CX", "SC": "SC", "SACO": "SC", "FARDO": "FRD", "FD": "FRD",
       "FRD": "FRD", "PCT": "PCT", "PCTE": "PCT", "PAC": "PCT", "PACOTE": "PCT", "BDJ": "BDJ",
       "BANDEJA": "BDJ", "ENG": "ENG", "ENGRADADO": "ENG"}
_CACHE = {}


def _norm(t):
    return re.sub(r"\s+", " ", sem_acento(unescape(re.sub(r"<[^>]+>", " ", t or ""))).upper()).strip()


def _txt(t):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()


def _limpa_emb(t):
    """'CX 25-28KG'->'CX 25/28 KG'; 'CX.13A14'->'CX 13/14'; 'PCTE60'->'PCT 60'; 'SACO.5Kg'->'SACO 5 KG'."""
    e = _norm(t).replace("DUZIAS", "DZ").replace("DUZIA", "DZ")
    e = re.sub(r"(\d)\s*(?:-|A)\s*(\d)", r"\1/\2", e)   # faixa de peso
    e = re.sub(r"[.\-]", " ", e)
    e = re.sub(r"\bC/|\bCOM\b", " ", e)
    e = re.sub(r"([A-Z])(\d)", r"\1 \2", e)
    e = re.sub(r"(\d)([A-Z])", r"\1 \2", e)
    e = re.sub(r"\b(KGS?|QUILOS?|KILOS?)\b", "KG", e)
    return re.sub(r"\s+", " ", e).strip()


N = r"(\d+(?:,\d+)?(?:/\d+(?:,\d+)?)?)"


def embalagem_pe(und, tipo=""):
    """Unidade da CEASA-PE (+ Tipo, quando a quantidade está lá) -> forma que emb_info entende.
    'KG'->'KG'; '15 KG'->'CX 15 KG'; 'CX 25-28KG'->'CX 25/28 KG'; 'CX.25a27'->'CX 25/27 KG';
    'FARDO 5KG'->'FRD 5 KG'; 'SC. 50KG'->'SC 50 KG'; 'CX.30DZ'->'CX 30 DZ'; 'UNID.'->'UN';
    'CX 12 UNID 1LT'->'CX 12 UNID'; 'CX 20 LTS 900ML'->'CX 20 UNID'; '50 ESPIGAS'->'SC 50 UNID';
    'MOLHO 0,350 KG'->'MOLHO'; 'PAC'+'5 UNID'->'PCT 5 UNID'; ''+'LATA COM 10 KG'->'CX 10 KG'."""
    e, t = _limpa_emb(und), _limpa_emb(tipo)
    if not e:   # unidade vazia: a embalagem vem no Tipo ('C/SAL CX 12 UNID 200GRS')
        m = re.search(r"\b(CX|LATA|FARDO|SACO|SC|PCT|PACOTE)\b.*", t)
        e = m.group(0) if m else ""
    if re.fullmatch(r"(?:\d+ )?(?:PAC|PCTE|PCT|PACOTE)(?: \d+)?", e):   # flores: quantidade no Tipo
        m = re.search(r"\d+", e)
        mt = re.fullmatch(N + r" (UNID|UN|KG)", t)
        if mt:
            return f"PCT {mt.group(1)} {'KG' if mt.group(2) == 'KG' else 'UNID'}"
        if m and t in ("UNID", "UN"):
            return f"PCT {m.group(0)} UNID"
        return "PCT"
    if e in ("KG", "DZ", "CENTO"):
        return e
    if e in ("UN", "UND", "UNID", "UNIDADE"):
        return "UN"
    if re.match(r"(MOL|MOLHO|MACO|MC)\b", e):
        return "MOLHO"
    m = re.fullmatch(r"([A-Z]+ )?" + N + r"(?: (KG|DZ|UNID|UND|UN|LTS?|L|UNI|ESPIGAS)\b.*)?", e)
    if m:
        pref = EMB.get((m.group(1) or "").strip(), "SC" if m.group(3) == "ESPIGAS" else "CX")
        n, u2 = m.group(2), m.group(3) or "KG"
        if u2 == "DZ":
            return f"CX {n} DZ"
        if u2 != "KG":
            return f"{'PCT' if pref == 'FRD' else pref} {n} UNID"   # fardo de unidades = pacote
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
        """O site aceita qualquer data no formulário: tenta todo dia útil (seg a sex; sábado não tem boletim)."""
        hoje = dt.date.today()
        ini = getattr(self, "inicio", None) or hoje - dt.timedelta(days=30)
        self._grupos(page)
        n = (hoje - ini).days
        return [(d, d) for d in (ini + dt.timedelta(days=i) for i in range(n + 1)) if d.weekday() < 5]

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
        com_linhas = sum(1 for g in bruto.values() if g["linhas"])
        if ref >= dt.date.today() - dt.timedelta(days=1) and com_linhas < 4:
            # site ainda publicando o dia (só alguns grupos): fica 'sem boletim' e é tentado de novo
            print(f"[PE] {ref}: só {com_linhas} grupos publicados até agora; tenta de novo depois")
            return None
        return json.dumps(bruto, ensure_ascii=False).encode("utf-8"), "json", linhas

    def normalizar(self, linhas, data):
        out = []
        for _pag, _ordem, _met, cel in linhas:
            cel = list(cel)
            if cel[0] == "#DATA":
                continue
            _grupo, prod, und, proc, tipo, mn, com, mx, sit = (cel + [""] * 9)[:9]
            num = lambda v: re.sub(r"[^\d.,]", "", v or "")
            s = _norm(sit)
            if not prod or s.startswith("AUS") or (numero(num(com)) or 0) <= 0:
                continue   # ausente / sem preço no dia
            np_ = _norm(prod)
            np_ = CORRIGE.get(np_, np_)
            np_ = re.sub(r"\s*\(\s*(JERIMUM|MACAXEIRA|HAKUSAI|CRISNTEMO)\s*\)", "", np_)   # sinônimo entre parênteses
            nt = _norm(tipo)
            if nt in ("-", "KG", "CENTO", "UNID", _norm(und)):
                nt = ""
            pw, tw = np_.split(), nt.split()
            while tw and pw and tw[0] == pw[-1]:   # 'OVOS BRANCO' + 'BRANCO EXTRA' -> 'EXTRA'
                tw = tw[1:]
            nt = " ".join(tw)
            nome = prod if np_ == _norm(prod) else np_.title()
            if not _norm(und):   # embalagem veio no Tipo ('C/SAL CX 12 UNID 200GRS'): detalhe só o resto
                nt = "COM SAL" if re.search(r"\bSAL\b", nt) else ""
            if _grupo == "flores" and re.fullmatch(r"[\d,]+ (UNID|KG|HASTES)", nt):
                nt = ""   # quantidade do pacote/molho: já está na embalagem
            nt = re.sub(r"\s*\d+ ?KG$", "", nt)   # 'CAPRINO/OVINO 15KG'
            if np_ in SO_TIPO and nt:
                np_, nt, nome = nt, "", tipo
            desc = f"{np_} {nt}".strip()
            if "IMPORT" in _norm(proc) and "IMPORT" not in desc:
                desc += " IMPORTADO"
            c = cotacao(desc, embalagem_pe(und, tipo), num(mn), num(com), num(mx), SITUACAO_PE.get(s[:3], ""),
                        apelidos=APELIDOS)
            if c:
                if produto_detalhe(desc, APELIDOS)[0] is None:   # produto novo: nome = Produto, detalhe = Tipo
                    c["produto"], c["detalhe"] = nome_novo(nome), nt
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
