"""Prohort/Conab — preços das unidades do INTERIOR da CEAGESP (e de outras CEASAs do país).

A página ceagesp.gov.br/cotacoes/interior/ não tem tabela própria: manda para um painel Pentaho
(CDF) da Conab. O painel busca os dados em chamadas /pentaho/plugin/cda/api/doQuery
(path=...cda, dataAccessId=..., paramXxx=...). Antes de escrever o coletor é preciso saber
essas chamadas, e o servidor não abre para inspeção de fora. Por isso, por ora, só inspeção:

    python -m coleta.run --discover PROHORT

Abre o painel, mexe em cada <select> que aparecer e grava em saida/prohort/:
  chamadas.json   todas as chamadas doQuery (URL, método, corpo) e o início de cada resposta
  painel.html / painel.png
Mande esses arquivos para eu montar o coletor das unidades (Ribeirão Preto, Campinas, Sorocaba,
São José do Rio Preto, Bauru, Marília, Presidente Prudente, Araçatuba, Franca, Guaratinguetá,
Piracicaba, São José dos Campos...).
"""
import json
import os

# link publicado pela própria CEAGESP (usuário/senha públicos de leitura do painel)
URL = os.environ.get(
    "PROHORT_URL",
    "https://pentahoportaldeinformacoes.conab.gov.br/pentaho/api/repos/%3Ahome%3APROHORT%3AprecoDia.wcdf/"
    "generatedContent?userid=pentaho&password=password")


class InspecaoProhort:
    id = "PROHORT"
    nome = "Prohort/Conab (inspeção)"
    uf = ""

    def discover(self, page, pasta):
        """Arquivo aberto da Conab (Portal de Informações -> Downloads -> Prohort Diário)."""
        import urllib.request
        url = os.environ.get("PROHORT_TXT", "https://portaldeinformacoes.conab.gov.br/downloads/arquivos/ProhortDiario.txt")
        for faixa in ("bytes=0-300000", "bytes=-300000"):
            req = urllib.request.Request(url, headers={"Range": faixa, "User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                print("PROHORT", faixa, r.status, dict(r.headers))
                txt = r.read().decode("latin-1")
            linhas = txt.splitlines()
            for ln in linhas[:25]:
                print("LINE", ln)
            sep = ";" if linhas and linhas[0].count(";") >= linhas[0].count("\t") else "\t"
            cols = [ln.split(sep) for ln in linhas[1:-1]]
            for i in range(min(12, max((len(c) for c in cols), default=0))):
                vals = sorted({c[i] for c in cols if len(c) > i})
                print(f"COL{i}", len(vals), vals[:60])

        # varredura completa: praças, período e produtos
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        resumo, produtos = {}, {}
        with urllib.request.urlopen(req, timeout=600) as r:
            next(r)
            for raw in r:
                c = [x.strip() for x in raw.decode("utf-8", "replace").split(";")]
                if len(c) < 8:
                    continue
                k = (c[2], c[3], c[0])
                d = c[6][:10]
                a = resumo.setdefault(k, [d, d, 0])
                a[0], a[1], a[2] = min(a[0], d), max(a[1], d), a[2] + 1
                produtos.setdefault(k, set()).add(c[4])
        for k in sorted(resumo):
            a = resumo[k]
            print("CEASA", k[0], "|", k[1], "|", k[2], "|", a[0], "a", a[1], "|", a[2], "linhas |", len(produtos[k]), "produtos")
        todos = sorted(set().union(*produtos.values()))
        print("PRODUTOS", len(todos), todos)

    def _painel_antigo(self, page, pasta):
        pasta = pasta / "prohort"
        pasta.mkdir(parents=True, exist_ok=True)
        chamadas = []

        def resposta(r):
            if "/cda/" not in r.url and "doQuery" not in r.url:
                return
            try:
                corpo = r.text()[:3000]
            except Exception as e:  # noqa: BLE001
                corpo = f"<sem corpo: {e}>"
            chamadas.append({"url": r.url, "metodo": r.request.method,
                             "post": r.request.post_data, "status": r.status, "resposta": corpo})

        page.on("response", resposta)
        page.goto(URL, wait_until="networkidle", timeout=120000)
        page.wait_for_timeout(5000)
        sels = page.locator("select")
        print(f"{sels.count()} selects no painel")
        for i in range(sels.count()):
            s = sels.nth(i)
            ops = [(o.get_attribute("value"), o.inner_text().strip()) for o in s.locator("option").all()]
            print(f"select #{i} id={s.get_attribute('id')} ({len(ops)} opções): {ops[:120]}")
            if len(ops) > 1:
                try:   # escolhe a 2ª opção para o painel disparar a consulta dependente
                    s.select_option(value=ops[1][0])
                    page.wait_for_load_state("networkidle")
                    page.wait_for_timeout(3000)
                except Exception as e:  # noqa: BLE001
                    print("   não deu para escolher:", e)
        (pasta / "painel.html").write_text(page.content(), encoding="utf-8")
        page.screenshot(path=str(pasta / "painel.png"), full_page=True)
        (pasta / "chamadas.json").write_text(json.dumps(chamadas, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{len(chamadas)} chamadas CDA gravadas em {pasta}/chamadas.json")
        for c in chamadas[:40]:
            print("CALL", c["metodo"], c["status"], c["url"][:600])
            print("POST", (c["post"] or "")[:1500])
            print("RESP", (c["resposta"] or "")[:2500].replace("\n", " "))


# ---------------------------------------------------------------------------------------------
# Coletores das praças que só temos pelo Prohort (arquivo aberto da Conab, atualizado ~1x/mês).
# ProhortDiario.txt: municipio_ceasa;cod_ibge_municipio;uf_ceasa;dsc_ceasa;dsc_produto;
#                    sig_unidade_medida;data_preco;preco_diario   (campos com espaços à direita)
# Preço comum do dia, por KG (ou UN/DZ), 48 produtos. Sem mínimo/máximo nem embalagem.
# O arquivo é grande: é baixado UMA vez por execução e só as linhas das praças daqui ficam.
# ---------------------------------------------------------------------------------------------
import datetime as _dt
import time
import urllib.request as _ur

from ..padronizar import cotacao as _cotacao
from .base import Coletor as _Coletor

URL_TXT = os.environ.get("PROHORT_TXT", "https://portaldeinformacoes.conab.gov.br/downloads/arquivos/ProhortDiario.txt")
# id no app, nome exibido, dsc_ceasa no arquivo. Só praças que NÃO temos por coletor próprio
# (Fortaleza = CEASA-CE em Maracanaú, Florianópolis = CEASA-SC em São José: já cobertas).
PRACAS_PROHORT = [
    ("MCZ", "CEASA - Maceió (AL)", "AL", "CEASA/AL - MACEIO"),
    ("JUA", "Mercado do Produtor - Juazeiro (BA)", "BA", "AMA/BA - JUAZEIRO"),
    ("SLZ", "CEASA - São Luís (MA)", "MA", "CEASA/MA - SAO LUIZ"),
    ("JPA", "EMPASA - João Pessoa (PB)", "PB", "CEASA/PB - JOAO PESSOA"),
    ("PTS", "EMPASA - Patos (PB)", "PB", "CEASA/PB - PATOS"),
    ("CRU", "CEASA - Caruaru (PE)", "PE", "CEASA/PE - CARUARU"),
    ("CXS", "CEASA Serra - Caxias do Sul (RS)", "RS", "CEASA/RS - CAXIAS DO SUL"),
    ("CPS", "CEASA - Campinas (SP)", "SP", "CEASA/SP - CAMPINAS"),
    ("ATB", "CEAGESP - Araçatuba (SP)", "SP", "CEAGESP - ARACATUBA"),
    ("ARQ", "CEAGESP - Araraquara (SP)", "SP", "CEAGESP - ARARAQUARA"),
    ("BAU", "CEAGESP - Bauru (SP)", "SP", "CEAGESP - BAURU"),
    ("FRA", "CEAGESP - Franca (SP)", "SP", "CEAGESP - FRANCA"),
    ("MRL", "CEAGESP - Marília (SP)", "SP", "CEAGESP - MARILIA"),
    ("PIR", "CEAGESP - Piracicaba (SP)", "SP", "CEAGESP - PIRACICABA"),
    ("PPR", "CEAGESP - Presidente Prudente (SP)", "SP", "CEAGESP - PRES. PRUDENTE"),
    ("RPO", "CEAGESP - Ribeirão Preto (SP)", "SP", "CEAGESP - RIBEIRAO PRETO"),
    ("SJC", "CEAGESP - São José dos Campos (SP)", "SP", "CEAGESP - S J DOS CAMPOS"),
    ("SJR", "CEAGESP - São José do Rio Preto (SP)", "SP", "CEAGESP - SAO JOSE RIO PRETO"),
    ("SOR", "CEAGESP - Sorocaba (SP)", "SP", "CEAGESP - SOROCABA"),
    ("PMW", "CEASA - Palmas (TO)", "TO", "CEASA/TO - PALMAS"),
    # Campo Grande: o Prohort é mais completo e atualizado que a planilha mensal da CEASA-MS
    # (que parou em 02/10/2026); a coleta da planilha (ms.py, id MS) foi desativada.
    ("CGR", "CEASA - Campo Grande (MS)", "MS", "CEASA/MS - CAMPO GRANDE"),
]
# Praça do Prohort -> ids dos coletores próprios da MESMA CEASA com outro nome de cidade
# (a mesma cidade/UF já é reconhecida sozinha). Ex.: "FOR": ["CE"] se Fortaleza entrar pelo Prohort.
EQUIVALENTE_PROPRIO = {}
APELIDOS_PROHORT = {
    "MAMAO HAWAY": "Mamão Havaí",
    "BROCOLO": "Brócolis",
    "CARA": "Cará",
    "MACA": "Maçã",
    "PERA IMPORTADA": "Pêra",
    "MELAO AMARELO": "Melão",
    "MANDIOCA": "Aipim / Mandioca",
    "BANANA NANICA": "Banana Nanica",
}
UNID_PROHORT = {"KG": "KG", "UN": "UN", "DZ": "DZ", "MC": "MOLHO", "MOLHO": "MOLHO"}
_ARQ = {"desde": None, "dados": {}}   # dsc_ceasa -> {date: [(produto, unidade, preço)]}


def ler_prohort(fluxo, desde, pracas):
    """Linhas do ProhortDiario.txt (bytes) -> {dsc_ceasa: {date: [(produto, unidade, preço)]}} a partir de 'desde'."""
    out = {p: {} for p in pracas}
    alvo = set(pracas)
    for raw in fluxo:
        c = raw.decode("utf-8", "replace").split(";")
        if len(c) < 8:
            continue
        dsc = c[3].strip()
        if dsc not in alvo:
            continue
        try:
            d = _dt.date(int(c[6][:4]), int(c[6][5:7]), int(c[6][8:10]))
            preco = float(c[7].strip().replace(",", "."))
        except ValueError:
            continue
        if d >= desde and preco > 0:
            out[dsc].setdefault(d, []).append((c[4].strip(), c[5].strip(), preco))
    return out


def _arquivo(desde):
    """Baixa e lê o arquivo uma vez por execução (de novo só se pedirem datas mais antigas)."""
    if _ARQ["desde"] is None or desde < _ARQ["desde"]:
        req = _ur.Request(URL_TXT, headers={"User-Agent": "Mozilla/5.0"})
        limite = time.time() + 20 * 60   # o download inteiro não passa de 20 min (antes podia travar a coleta)

        def linhas(r):
            for n, raw in enumerate(r):
                if n % 20000 == 0 and time.time() > limite:
                    raise RuntimeError("download do Prohort passou de 20 min; fica para a próxima coleta")
                yield raw

        with _ur.urlopen(req, timeout=60) as r:   # 60 s sem receber nada = falha (antes: 15 min)
            next(r)   # cabeçalho
            _ARQ["dados"] = ler_prohort(linhas(r), desde, [p[3] for p in PRACAS_PROHORT])
        _ARQ["desde"] = desde
    return _ARQ["dados"]


class ColetorProhort(_Coletor):
    """Uma praça do Prohort. As 20 compartilham o mesmo download do arquivo."""

    janela_dias = 100   # o arquivo da Conab sai com ~1 mês de atraso

    def __init__(self, id_, nome, uf, dsc):
        self.id, self.nome, self.uf, self.dsc = id_, nome, uf, dsc

    def datas(self, page):
        hoje = _dt.date.today()
        ini = getattr(self, "inicio", None) or hoje - _dt.timedelta(days=30)
        por_dia = _arquivo(ini).get(self.dsc, {})
        return [(d, d.isoformat()) for d in sorted(por_dia) if ini <= d <= hoje]

    def capturar(self, page, ref):
        d = _dt.date.fromisoformat(ref)
        linhas = (_ARQ["dados"].get(self.dsc) or {}).get(d)
        if not linhas:
            return None
        texto = "\n".join(f"{p};{u};{v}" for p, u, v in linhas)
        return texto.encode("utf-8"), "csv", [(1, i, "txt", [p, u, f"{v:.2f}".replace(".", ",")]) for i, (p, u, v) in enumerate(linhas)]

    def normalizar(self, linhas, data):
        out = []
        for _pag, _ordem, _met, cel in linhas:
            prod, unid, preco = (list(cel) + [""] * 3)[:3]
            c = _cotacao(prod, UNID_PROHORT.get(unid.strip().upper(), unid.strip().upper()), "", preco, "", "",
                         apelidos=APELIDOS_PROHORT)
            if c:
                out.append(c)
        rev = [f"{c['produto']} [{c['embalagem']}]" for c in out if c["conferencia"] != "validado"]
        if rev:
            print(f"[{self.id}] {data}: {len(out) - len(rev)} validadas; {len(rev)} para revisar: {rev[:10]}")
        return out


COLETORES_PROHORT = [ColetorProhort(*p) for p in PRACAS_PROHORT]
