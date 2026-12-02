"""CEASA-BA (Salvador) — boletins em PDF publicados pela SDE no portal ba.gov.br.

Página com a lista de boletins (um link por dia, mais novo primeiro):
  https://www.ba.gov.br/sde/boletim-informativo-ceasa-periodo-eleitoral
Cada link aponta para um PDF (…/files/2026-11/13-11-2026.pdf) ou, às vezes, para uma página de
publicação que contém o PDF. A data vem do NOME DO ARQUIVO (o texto do link tem erros de digitação,
ex.: "02/09/2026" apontando para 02-10-2026.pdf); se o arquivo não tiver data, usa o texto.
O PDF traz "EMISSÃO: dd/mm/aaaa", usado para conferir o dia (diferente = linhas ficam 'revisar').

Colunas do PDF: PRODUTO | UNIDADE | PROCEDÊNCIA | MÍNIMO | MAIS COMUM | MÁXIMO | SITUAÇÃO (EST/FIR/FRA).
Se a página mudar de endereço, defina CEASA_BA_URL ou rode:  python -m coleta.run --discover BA
"""
import datetime as dt
import io
import os
import re
from html import unescape
from urllib.parse import urljoin

from ..padronizar import cotacao, numero, produto_detalhe, sem_acento
from .base import Coletor, parse_data

URL = os.environ.get("CEASA_BA_URL", "https://www.ba.gov.br/sde/boletim-informativo-ceasa-periodo-eleitoral")
# histórico (desde 2020): lista paginada de publicações da SDE, categoria Ceasa (?page=0..17, 40 por página),
# com links "Boletim de preços Ceasa - Seg, 27/04/2020" para a página da publicação, que tem o PDF
URLS_HIST = [u for u in os.environ.get("CEASA_BA_HIST", "https://www.ba.gov.br/sde/publicacoes/Ceasa").split()]
MAX_PAGINAS = 80
# grafias do boletim da BA que diferem do nome padrão (o resto casa sozinho)
APELIDOS = {
    "LARANJA BAHIA": "Laranja Baía",
    "LIMAO TAITI": "Limão Tahiti",
    "MAMAO HAWAI": "Mamão Havaí",
    "MARACUJA": "Maracujá Azedo",
    "LIMA": "Lima da Pérsia",
    "BATATINHA": "Batata",
    "BROCOLI": "Brócolis",
    "PIMENTAO": "Pimentão Verde",
    "MANGERICAO": "Manjericão",
    "FRUTA PAO": "Fruta-pão",
    "ACUCAR": "Açúcar",
    "MILHO": "Milho Seco",  # milho amarelo/branco/pipoca em fardo ("MILHO VERDE" casa antes)
}
SITUACAO_BA = {"EST": "ME", "FIR": "MFI", "FRA": "MFR"}  # -> códigos de padronizar.SITUACAO
NUM = re.compile(r"^\d{1,3}(?:\.\d{3})*,\d{2}$")
UFS = re.compile(r"^(?:[A-Z]{2}/?)+$")
SECOES = {"FRUTAS", "HORTALICAS", "OVOS", "GRAOS", "CEREAIS", "PESCADOS", "DIVERSOS"}


UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
# fetch() de dentro da página: vai com cookies e a "cara" completa do navegador
JS_FETCH = """async (u) => {
  const r = await fetch(u, {credentials: 'include'});
  const b = new Uint8Array(await r.arrayBuffer());
  let s = ''; for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode(...b.subarray(i, i + 0x8000));
  return [r.status, btoa(s)];
}"""


class ColetorBA(Coletor):
    id = "BA"
    nome = "CEASA - Salvador (BA)"
    uf = "BA"
    # o portal ba.gov.br recusa (HTTP 500) navegador "headless"/robô: simula um Chrome comum
    contexto = {"user_agent": UA, "locale": "pt-BR",
                "extra_http_headers": {"Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"}}
    url_lista = URL   # página com a lista de boletins (RJ herda este acesso com outra URL)

    def _abrir(self, page, url=None, tentativas=4):
        """Abre uma página do portal como um navegador comum; tenta de novo se o site recusar."""
        url = url or self.url_lista
        if not getattr(page, "_sem_webdriver", False):
            page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            page._sem_webdriver = True
        status = None
        for n in range(tentativas):
            try:
                r = page.goto(url, wait_until="domcontentloaded", timeout=60000)
                status = r.status if r else None
                if status and status < 400 and "<a" in page.content():
                    page.wait_for_timeout(1000)
                    return page.content()
            except Exception as e:  # noqa: BLE001
                status = str(e).splitlines()[0][:120]
            print(f"[{self.id}] tentativa {n + 1}: site respondeu {status}; aguardando para tentar de novo")
            page.wait_for_timeout(5000 * (n + 1))
        try:  # guarda o que o site mostrou, para diagnóstico (artefato "saida")
            from pathlib import Path
            Path("saida").mkdir(exist_ok=True)
            Path(f"saida/{self.id}_erro.html").write_text(page.content(), encoding="utf-8")
            page.screenshot(path=f"saida/{self.id}_erro.png", full_page=True)
        except Exception:  # noqa: BLE001
            pass
        raise RuntimeError(f"o site recusou o acesso ({status}) após {tentativas} tentativas: {url}")

    def _baixar(self, page, url):
        """Bytes do arquivo (PDF ou HTML), ou None se não existir."""
        origem = "/".join(self.url_lista.split("/")[:3]) + "/"
        if not page.url.startswith(origem):
            self._abrir(page)
        try:
            import base64
            status, b64 = page.evaluate(JS_FETCH, url)
            if status == 404:
                return None
            if status < 400:
                return base64.b64decode(b64)
        except Exception:  # noqa: BLE001 (ex.: redirecionamento para outro domínio)
            status = None
        r = page.request.get(url, timeout=60000, headers={"Referer": self.url_lista})
        if r.status == 404:
            return None
        if not r.ok:
            raise RuntimeError(f"HTTP {r.status} ao baixar {url}")
        return r.body()

    def datas(self, page):
        out = links_do_html(self._abrir(page), URL)
        if not out:
            raise RuntimeError("nenhum link de boletim na página (o site mudou? rode --discover BA)")
        if self.id == "BA":
            por_data = dict(out)
            for d, u in self.historico(page):
                por_data.setdefault(d, u)   # o link da página atual tem preferência
            out = sorted(por_data.items())
        return out

    def historico(self, page):
        """Percorre a lista paginada do histórico até acabar (ou passar da data de início).
        Link sem data no texto/endereço: abre a publicação e usa a data do PDF."""
        ini = getattr(self, "inicio", None)
        out, sem_data = [], []
        for base in URLS_HIST:
            vistos, n = set(), 0
            for n in range(MAX_PAGINAS):
                url = base + (f"{'&' if '?' in base else '?'}page={n}" if n else "")
                try:
                    html = self._abrir(page, url, tentativas=2)
                except Exception as e:  # noqa: BLE001 (histórico é extra: não impede o boletim do dia)
                    print(f"[BA] histórico: {url} não abriu ({str(e)[:120]})")
                    break
                itens = [(d, u) for d, u in links_boletim(html, base) if u not in vistos]
                if not itens:
                    break
                vistos.update(u for _d, u in itens)
                out += [(d, u) for d, u in itens if d]
                sem_data += [u for d, u in itens if not d]
                ds = [d for d, _u in itens if d]
                if ini and ds and max(ds) < ini:
                    break   # páginas seguintes são mais antigas que o período pedido
            print(f"[BA] histórico {base}: {len(vistos)} links em {n + 1} página(s); {len(sem_data)} sem data no título")
        for u in sem_data[:300]:
            try:
                html = self._abrir(page, u, tentativas=2)
            except Exception:  # noqa: BLE001
                continue
            pdfs = re.findall(r'href="([^"]+\.pdf)"', html, re.I)
            d = data_do_arquivo(urljoin(u, unescape(pdfs[0]))) if pdfs else None
            t = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
            d = d or (parse_data(re.sub(r"<[^>]+>", " ", t.group(1))) if t else None)
            if d:
                out.append((d, u))
        if out:
            ds = sorted(d for d, _u in out)
            print(f"[BA] histórico: {len(out)} boletins com data ({ds[0]} a {ds[-1]})")
        return out

    def capturar(self, page, ref):
        corpo = self._baixar(page, ref)
        if corpo is None:
            return None
        if not corpo.startswith(b"%PDF"):  # página de publicação: procura o PDF dentro dela
            html = corpo.decode("utf-8", "replace")
            pdfs = re.findall(r'href="([^"]+\.pdf)"', html, re.I)
            if not pdfs:
                return None
            corpo = self._baixar(page, urljoin(ref, unescape(pdfs[0])))
            if corpo is None or not corpo.startswith(b"%PDF"):
                return None
        linhas = linhas_do_pdf(corpo)
        if not any(len(c) == 7 for *_x, c in linhas):
            return None
        return corpo, "pdf", linhas

    def normalizar(self, linhas, data):
        data_pdf = None
        out, ignoradas = [], []
        for _pag, _ordem, _metodo, cel in linhas:
            if len(cel) == 1:
                if "EMISS" in cel[0].upper():
                    data_pdf = data_pdf or parse_data(cel[0])
                elif norm_secao(cel[0]) not in SECOES:
                    ignoradas.append(cel[0])
                continue
            prod, unid, _proc, mn, com, mx, sit = cel
            prod, unid = reparar(prod, unid)
            c = cotacao(prod, embalagem_ba(unid), mn, com, mx, SITUACAO_BA.get(sit.upper(), ""),
                        apelidos=APELIDOS, data_ok=data_pdf in (None, data))
            if c:
                out.append(c)
            else:
                ignoradas.append(" ".join(cel))
        vistas = {}
        for c in out:  # linha repetida no mesmo boletim: a 2ª ganha " (2)"
            k = (c["produto"], c["detalhe"], c["embalagem"])
            vistas[k] = vistas.get(k, 0) + 1
            if vistas[k] > 1:
                c["detalhe"] = f"{c['detalhe']} ({vistas[k]})".strip()
        novos = sorted({c["produto"] for c in out if produto_detalhe(c["produto"], APELIDOS)[0] is None})
        if novos:
            print(f"[BA] {data}: produtos novos (entram em 'Outros'; cadastre em GRUPOS): {novos}")
        if data_pdf and data_pdf != data:
            print(f"[BA] atenção: boletim pedido para {data}, PDF diz {data_pdf} (linhas ficam 'revisar')")
        revisar = sorted({f"{c['produto']} {c['detalhe']} [{c['embalagem']}]".strip()
                          for c in out if c["conferencia"] != "validado"})
        if revisar or ignoradas:
            fora = revisar + ignoradas
            print(f"[BA] {data}: {len(out) - len(revisar)} validadas; {len(fora)} fora do app: "
                  f"{fora[:10]}{' ...' if len(fora) > 10 else ''}")
        return out

    def discover(self, page, pasta):
        try:
            html = self._abrir(page)
        finally:
            (pasta / "pagina_inicial.html").write_text(page.content(), encoding="utf-8")
            page.screenshot(path=str(pasta / "pagina.png"), full_page=True)
        datas = links_do_html(html, URL)
        print(f"{len(datas)} boletins na página. Mais antigos/mais novos:", datas[:3], "...", datas[-3:])
        if self.id == "BA":
            self.inicio = None
            h = sorted(self.historico(page))
            print(f"histórico: {len(h)} boletins. Mais antigos/mais novos:", h[:3], "...", h[-3:])
            try:
                (pasta / "historico.html").write_text(self._abrir(page, URLS_HIST[0]), encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass
            for d, u in (h[:1] + h[len(h) // 2:len(h) // 2 + 1]) if h else []:
                r = self.capturar(page, u)
                cots = self.normalizar(r[2], d) if r else None
                print(f"   teste {d} {u}: " + (f"{len(cots)} cotações, {sum(c['conferencia'] == 'validado' for c in cots)} validadas"
                                              if cots else "sem PDF/linhas"))
        print(f"Salvei {pasta}/pagina_inicial.html e pagina.png")


def links_do_html(html, base):
    """Links de boletim da página -> [(date, url)] em ordem de data, sem datas/URLs repetidas."""
    por_data = {}
    for href, texto in re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.S | re.I):
        texto = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", texto))).strip()
        if not re.search(r"boletim", texto, re.I) or not re.search(r"ceasa", texto, re.I):
            continue
        url = urljoin(base, unescape(href))
        if not re.match(r"https?://[^/]*ba\.gov\.br/", url):
            continue  # link quebrado no site (ex.: o de 14/08/2026)
        d = data_do_arquivo(url) or parse_data(texto)
        if d and d not in por_data:
            por_data[d] = url
    vistas, out = set(), []
    for d, url in sorted(por_data.items()):
        if url not in vistas:  # mesmo PDF em dois links (ex.: 24/07 apontando para 27-07-2026.pdf)
            vistas.add(url)
            out.append((d, url))
    return out


def links_boletim(html, base):
    """Todos os links de boletim da lista (com ou sem data) -> [(date|None, url)]."""
    out = []
    for href, texto in re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.S | re.I):
        texto = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", texto))).strip()
        if not re.search(r"boletim|pre[çc]os?", texto, re.I) or not re.search(r"ceasa", texto, re.I):
            continue
        url = urljoin(base, unescape(href))
        if not re.match(r"https?://[^/]*ba\.gov\.br/", url) or "?page=" in url:
            continue
        m = re.search(r"(\d{2})-?(\d{2})-?(20\d{2})/?$", url)   # '...-27-04-2020' / '...-07072025'
        d = data_do_arquivo(url) or parse_data(texto)
        if not d and m:
            try:
                d = dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            except ValueError:
                d = None
        out.append((d, url))
    return list(dict.fromkeys(out))


def data_do_arquivo(url):
    """'.../13-11-2026.pdf', '.../26-10-26.pdf', '.../23-10-2026%20%281%29.pdf' -> date."""
    m = re.search(r"/(\d{2})-(\d{2})-(\d{4}|\d{2})(?=[^/\d]*\.pdf$)", url, re.I)
    if not m:
        return None
    d, mth, y = (int(x) for x in m.groups())
    try:
        return dt.date(y + 2000 if y < 100 else y, mth, d)
    except ValueError:
        return None


def linhas_do_pdf(dados):
    """PDF -> [(pagina, ordem, 'pdf', celulas)].
    Linha de preço: 7 células [produto, unidade, procedência, mín, comum, máx, situação].
    Outras linhas úteis (EMISSÃO, nomes de seção) vêm com 1 célula."""
    import pdfplumber

    out = []
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        for npag, pag in enumerate(pdf.pages, 1):
            palavras_pag = pag.extract_words()
            # tudo à direita do início da coluna PROCEDÊNCIA (antes dos preços) é procedência,
            # mesmo com erro de digitação ('BA/ES/RS/SC/S', 'ES/M,G', 'BA;PB')
            corte = next((w["x0"] - 15 for w in palavras_pag if w["text"].upper().startswith("PROCED")), None)
            for palavras in _linhas_de_palavras(palavras_pag):
                cel = _celulas(palavras, corte)
                texto = " ".join(w["text"] for w in palavras)
                if cel:
                    out.append((npag, len(out), "pdf", cel))
                elif "EMISS" in texto.upper() or norm_secao(texto) in SECOES:
                    out.append((npag, len(out), "pdf", [texto]))
    return out


def _linhas_de_palavras(palavras, tol=3):
    linhas = []
    for w in sorted(palavras, key=lambda w: (round(w["top"]), w["x0"])):
        if linhas and abs(linhas[-1][0]["top"] - w["top"]) <= tol:
            linhas[-1].append(w)
        else:
            linhas.append([w])
    return [sorted(l, key=lambda w: w["x0"]) for l in linhas]


def _celulas(ws, corte=None):
    """Lê a linha da direita para a esquerda: situação, máx, comum, mín, procedência;
    o que sobra é produto + unidade, separados pelo maior espaço em branco entre as palavras."""
    ws = list(ws)
    sit = ws.pop()["text"] if ws and re.fullmatch(r"[A-Z]{3}", ws[-1]["text"]) else ""
    nums = []
    while ws and len(nums) < 3 and NUM.match(ws[-1]["text"]):
        nums.insert(0, ws.pop()["text"])
    if len(nums) != 3 or numero(nums[1]) is None:
        return None
    proc = []
    while ws and (ws[-1]["x0"] >= corte if corte else not proc and UFS.match(ws[-1]["text"])):
        proc.insert(0, ws.pop()["text"])
    proc = " ".join(proc)
    if not ws:
        return None
    gaps = [(ws[i + 1]["x0"] - ws[i]["x1"], i) for i in range(len(ws) - 1)]
    gap, i = max(gaps) if gaps else (0, len(ws) - 1)
    corte = i + 1 if gap > 15 else len(ws)  # sem espaço grande = linha sem unidade
    txt = lambda p: " ".join(w["text"] for w in p)
    return [txt(ws[:corte]), txt(ws[corte:]), proc, *nums, sit]


UNID_FIM = re.compile(r"^(.*?)\s+((?:CX|SC|KG|UN|UND|CENTO|MOL|FRD|PCT)\b\.?.*)$", re.I)
PROC_FIM = re.compile(r"\s+[A-Z]{2}(?:[/;,]+[A-Z]{0,3})+/?$")


def reparar(prod, unid):
    """Linhas lidas antes da correção da coluna PROCEDÊNCIA (procedência longa/com erro):
    'MACA ... CX. 20 KG' | 'BA/ES/RS/SC/S'  -> 'MACA ...' | 'CX. 20 KG'
    'PINHA' | 'CX 20KG BA;PB'                -> 'PINHA' | 'CX 20KG'"""
    if embalagem_ok(unid):
        return prod, unid
    sem_proc = PROC_FIM.sub("", unid)
    if sem_proc != unid and embalagem_ok(sem_proc):
        return prod, sem_proc
    m = UNID_FIM.match(prod)
    if m and re.fullmatch(r"[A-Z/;,.\] \[]*", unid.upper()) and embalagem_ok(m.group(2)):
        return m.group(1), m.group(2)
    return prod, unid


def embalagem_ok(u):
    from ..gerar_dados import emb_info
    return emb_info(embalagem_ba(u)) is not None


def norm_secao(t):
    return sem_acento(t).upper().strip()


def embalagem_ba(u):
    """Unidade do boletim da BA -> forma padrão que emb_info entende.
    'CX. 20KG'->'CX 20 KG'; 'SC. C/ 50 kG'->'SC 50 KG'; 'CX. 18 / 20 KG'->'CX 18/20 KG';
    'CX 25 / 27'->'CX 25/27 KG'; 'CX. 30 DUZIAS'->'CX 30 DZ'; 'UND.'->'UN'; 'CENTO'->'CENTO'."""
    e = sem_acento(u or "").upper()
    e = re.sub(r"DUZIAS?", "DZ", e)
    e = e.replace(".", " ")
    e = re.sub(r"\bC/\s*|\bDE\b", " ", e)
    e = re.sub(r"\s*/\s*", "/", e)
    e = re.sub(r"(\d)(KG|DZ)\b", r"\1 \2", e)
    e = re.sub(r"\bUND?\b", "UN", e)
    e = re.sub(r"\s+", " ", e).strip()
    if re.match(r"MOL\b|MACO\b|MC\b", e):  # molho/maço (ex.: 'MOL 800GR', 'MOL 360G')
        return "MOLHO"
    if re.fullmatch(r"(?:CX|SC) [\d,]+(?:/[\d,]+)?", e):  # caixa/saco sem unidade = kg
        e += " KG"
    return e
