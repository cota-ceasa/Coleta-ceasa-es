"""Registro das CEASAs coletadas. Para adicionar uma: crie ceasas/xx.py e inclua aqui."""
from .ba import ColetorBA
from .ce import COLETORES_CE
from .df import ColetorDF
from .es import ColetorES
from .go import ColetorGO
from .mg import COLETORES_MG
from .ms import ColetorMS  # noqa: F401  desativado: Campo Grande vem do Prohort (CGR)
from .mt import ColetorMT
from .rn import ColetorRN
from .se import ColetorSE
from .pe import ColetorPE
from .pr import COLETORES_PR
from .prohort import COLETORES_PROHORT, InspecaoProhort
from .rj import ColetorRJ
from .rs import ColetorRS
from .sc import ColetorSC
from .sp import ColetorSP

REGISTRO = {c.id: c for c in (ColetorES(), ColetorBA(), ColetorRJ(), ColetorSP(), ColetorRS(), ColetorSC(), ColetorPE(), *COLETORES_CE, ColetorGO(), ColetorDF(), ColetorMT(), ColetorRN(), ColetorSE(), *COLETORES_MG, *COLETORES_PR, *COLETORES_PROHORT)}
# só para --discover (ainda não coletam)
# outras praças do mesmo sistema do ES (Noroeste e Cachoeiro): só inspeção até confirmar se publicam
_ESN = type("ColetorESN", (ColetorES,), {"id": "ESN", "nome": "CEASA - Noroeste (ES)", "mercado_chave": "NOROESTE"})()
_ESC = type("ColetorESC", (ColetorES,), {"id": "ESC", "nome": "CEASA - Cachoeiro de Itapemirim (ES)",
                                         "mercado_chave": "CACHOEIRO"})()
INSPECAO = {c.id: c for c in (InspecaoProhort(), _ESN, _ESC)}
