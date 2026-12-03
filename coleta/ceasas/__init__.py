"""Registro das CEASAs coletadas. Para adicionar uma: crie ceasas/xx.py e inclua aqui."""
from .ba import ColetorBA
from .ce import COLETORES_CE
from .df import ColetorDF
from .es import ColetorES
from .go import ColetorGO
from .pe import ColetorPE
from .pr import COLETORES_PR
from .prohort import InspecaoProhort
from .rj import ColetorRJ
from .rs import ColetorRS
from .sc import ColetorSC
from .sp import ColetorSP

REGISTRO = {c.id: c for c in (ColetorES(), ColetorBA(), ColetorRJ(), ColetorSP(), ColetorRS(), ColetorSC(), ColetorPE(), *COLETORES_CE, ColetorGO(), ColetorDF(), *COLETORES_PR)}
# só para --discover (ainda não coletam)
INSPECAO = {c.id: c for c in (InspecaoProhort(),)}
