"""CEASA-DF (Brasília) — PDF "Preço no Atacado" do dia na página Informações do Mercado.

  https://www.portal.ceasadf.com.br/informacao-mercado  -> link storage/files/<aaaa>/<mm>/atacado.pdf
O arquivo é trocado a cada dia (sem histórico); a data vem do PDF.
Se o site mudar, rode:  python -m coleta.run --discover DF
"""
import base64
import io
import os
import re
from html import unescape
from urllib.parse import urljoin

from .ba import ColetorBA

URL = os.environ.get("CEASA_DF_URL", "https://www.portal.ceasadf.com.br/informacao-mercado")


class ColetorDF(ColetorBA):
    id = "DF"
    nome = "CEASA - Brasília (DF)"
    uf = "DF"
    url_lista = URL

    def _pdf_url(self, page):
        html = self._abrir(page, URL)
        m = re.search(r'href="([^"]*atacado[^"]*\.pdf)"', html, re.I)
        return urljoin(URL, unescape(m.group(1))) if m else None

    def discover(self, page, pasta):
        import pdfplumber
        u = self._pdf_url(page)
        print("[DF] PDF:", u)
        r = page.request.get(u, timeout=90000)
        b = r.body()
        (pasta / "DF_atacado.pdf").write_bytes(b)
        s = base64.b64encode(b).decode()
        for i in range(0, len(s), 4000):
            print(f"B64 DF_atacado {s[i:i + 4000]}")
        with pdfplumber.open(io.BytesIO(b)) as pdf:
            print("[DF] páginas:", len(pdf.pages))
            for ln in (pdf.pages[0].extract_text() or "").splitlines()[:40]:
                print("    TXT", ln)
