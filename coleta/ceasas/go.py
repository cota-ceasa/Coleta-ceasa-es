"""CEASA-GO (Goiânia) — API pública do painel "Cotações 2.0" (allwork.ceasa.go.gov.br/embed/cotacoes).

  GET /api/public/cotacoes/datas              -> {"dates": ["2026-12-01", ...]}  (pesquisas publicadas)
  GET /api/public/cotacoes/<aaaa-mm-dd>       -> {"bulletin": {"quoteDate", "items": [...]}}
      (se não existir, usa /api/public/cotacoes/<data>/planilha.csv)
  item: productName, groupName, packageCode (CX, SC, UN, MOL, MC, DZ...), packageKg, priceMin,
        priceCommon, priceMax, pricePerKg
O preço é por embalagem; com packageKg a embalagem vira 'CX 15 KG' (o app calcula o R$/kg).
Se o site mudar, rode:  python -m coleta.run --discover GO
"""
import csv
import io
import json
import os
import re

from ..padronizar import cotacao, nome_novo, produto_detalhe, sem_acento
from .ba import ColetorBA

BASE = os.environ.get("CEASA_GO_URL", "https://allwork.ceasa.go.gov.br")
APELIDOS = {
    "LIMAO TAITI": "Limão Tahiti",
    "MAMAO HAVAI": "Mamão Havaí",
    "MAMAO FORMOSA": "Mamão Formosa",
    "BATATA INGLESA": "Batata",
    "MANDIOCA": "Aipim / Mandioca",
    "PIMENTAO VERDE": "Pimentão Verde",
    "COUVE MACO": "Couve",
    "COUVE EM MOLHO": "Couve",
    "MARACUJA AZEDO": "Maracujá Azedo",
    "OVO": "Ovos",
    "LIMAO NACIONAL SICILIANO": "Limão Siciliano",
    "PHYSALES": "Physalis",
}
PREF = {"CX": "CX", "SC": "SC", "SACO": "SC", "BD": "BDJ", "BDJ": "BDJ", "ENG": "ENG", "PCT": "PCT", "PC": "PCT",
        "FD": "FRD", "FRD": "FRD"}
_CACHE = {}


def _norm(t):
    return re.sub(r"\s+", " ", sem_acento(t or "").upper()).strip()


def _kg(v):
    try:
        v = float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return f"{v:g}".replace(".", ",") if v > 0 else None


def embalagem_go(cod, kg):
    """('CX', 15)->'CX 15 KG'; ('UN', 2)->'UN 2 KG'; ('MOL', None)->'MOLHO'; ('UNI', None)->'UN';
    ('DZ', 18)->'CX 18 KG'; ('KG', 1)->'KG'; ('MC', 1)->'PCT 1 KG'."""
    c, k = _norm(cod), _kg(kg)
    if c in ("KG", "QUILO") or (not c and k == "1"):
        return "KG"
    if c in ("UN", "UNI", "UND", "PE", "PÉ") and k:
        return f"UN {k} KG"
    if k:
        return f"{PREF.get(c, 'PCT' if c in ('MC', 'MOL', 'PLT') else 'CX')} {k} KG"
    if c in ("MOL", "MC", "MACO", "MOLHO"):
        return "MOLHO"
    if c in ("UN", "UNI", "UND", "PE"):
        return "UN"
    if c in ("DZ", "DUZIA"):
        return "DZ"
    if c == "CENTO":
        return "CENTO"
    return c


class ColetorGO(ColetorBA):
    id = "GO"
    nome = "CEASA - Goiânia (GO)"
    uf = "GO"
    url_lista = f"{BASE}/embed/cotacoes"

    def _get(self, page, caminho):
        r = page.request.get(f"{BASE}{caminho}", timeout=90000, headers={"Referer": self.url_lista})
        if r.status == 404:
            return None
        if not r.ok:
            raise RuntimeError(f"HTTP {r.status} em {caminho}")
        return r.body()

    def datas(self, page):
        corpo = self._get(page, "/api/public/cotacoes/datas")
        ds = json.loads(corpo or b"{}").get("dates") or []
        if not ds:
            raise RuntimeError("API sem datas (o site mudou? rode --discover GO)")
        import datetime as dt
        return sorted((dt.date.fromisoformat(d), d) for d in ds)

    def capturar(self, page, ref):
        corpo = self._get(page, f"/api/public/cotacoes/{ref}")
        linhas = []
        try:
            b = json.loads(corpo)["bulletin"] if corpo else None
        except (ValueError, KeyError, TypeError):
            b = None
        if b and b.get("items"):
            linhas.append((1, 0, "json", ["#DATA", b.get("quoteDate", "")]))
            for it in b["items"]:
                linhas.append((1, len(linhas), "json", [
                    it.get("groupName") or "", it.get("productName") or "", it.get("packageCode") or "",
                    str(it.get("packageKg") or ""), str(it.get("priceMin") or ""), str(it.get("priceCommon") or ""),
                    str(it.get("priceMax") or "")]))
            return corpo, "json", linhas
        corpo = self._get(page, f"/api/public/cotacoes/{ref}/planilha.csv")   # plano B: planilha
        if not corpo:
            return None
        txt = corpo.decode("utf-8-sig", "replace")
        dialeto = csv.Sniffer().sniff(txt[:2000], delimiters=";,\t")
        rows = list(csv.reader(io.StringIO(txt), dialeto))
        if len(rows) < 2:
            return None
        cab = [_norm(c) for c in rows[0]]

        def col(r, *nomes):
            for n in nomes:
                for i, c in enumerate(cab):
                    if c.startswith(n) and i < len(r):
                        return r[i]
            return ""
        linhas.append((1, 0, "csv", ["#DATA", ref]))
        for r in rows[1:]:
            linhas.append((1, len(linhas), "csv", [col(r, "GRUPO"), col(r, "PRODUTO"), col(r, "EMBALAGEM", "UNID"),
                                                   col(r, "KG", "PESO"), col(r, "MIN"), col(r, "MAIS COMUM", "COMUM"),
                                                   col(r, "MAX")]))
        return corpo, "csv", linhas

    def normalizar(self, linhas, data):
        out, data_ok = [], True
        for _p, _o, _m, cel in linhas:
            cel = list(cel)
            if cel[0] == "#DATA":
                data_ok = cel[1][:10] in ("", data.isoformat(), data.strftime("%d/%m/%Y"))
                continue
            _grupo, prod, cod, kg, mn, com, mx = (cel + [""] * 7)[:7]
            num = lambda v: (v or "").replace(".", ",") if re.fullmatch(r"\d+(?:\.\d+)?", v or "") else (v or "")
            desc = re.sub(r"\s+-\s+(GO|DF|MG|BA|SP|PR|SC|RS|ES|TO|MT|MS|PE|CE|IMP\w*)$", "", _norm(prod))
            desc = desc.replace("-", " ")
            c = cotacao(desc, embalagem_go(cod, kg), num(mn), num(com), num(mx), "", apelidos=APELIDOS,
                        data_ok=data_ok)
            if c:
                if produto_detalhe(desc, APELIDOS)[0] is None:
                    c["produto"] = nome_novo(prod.title())
                out.append(c)
        vistas = {}
        for c in out:
            k = (c["produto"], c["detalhe"], c["embalagem"])
            vistas[k] = vistas.get(k, 0) + 1
            if vistas[k] > 1:
                c["detalhe"] = f"{c['detalhe']} ({vistas[k]})".strip()
        novos = sorted({c["produto"] for c in out if produto_detalhe(c["produto"], APELIDOS)[0] is None})
        if novos:
            print(f"[GO] {data}: {len(novos)} produtos novos (entram em 'Outros'): {novos[:25]}")
        rev = [f"{c['produto']} {c['detalhe']} [{c['embalagem']}]" for c in out if c["conferencia"] != "validado"]
        if rev:
            print(f"[GO] {data}: {len(out) - len(rev)} validadas; {len(rev)} para revisar: {rev[:15]}")
        return out

    def discover(self, page, pasta):
        ds = self.datas(page)
        print(f"[GO] {len(ds)} datas: {ds[0][0]} a {ds[-1][0]}")
        for caminho in (f"/api/public/cotacoes/{ds[-1][1]}", f"/api/public/cotacoes/{ds[-1][1]}/planilha.csv"):
            b = self._get(page, caminho)
            print(f"[GO] {caminho}: {len(b) if b else None} bytes:", (b or b"")[:800])
        r = self.capturar(page, ds[-1][1])
        if r:
            for c in self.normalizar(r[2], ds[-1][0]):
                print("     ->", c["conferencia"][:3], c["produto"], "|", c["detalhe"], "|", c["embalagem"], c["comum"])
