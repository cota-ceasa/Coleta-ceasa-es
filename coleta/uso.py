"""Uso do plano gratuito do Neon, medido pela própria coleta (o Neon não expõe isso sem chave de API).

Limites do plano Free (neon.com/faqs/free-plan-limits-and-quotas, dez/2026), por projeto:
  armazenamento 1 GB (contínuo) | transferência pública 5 GB/mês | 100 CU-horas/mês
  (compute desliga após 5 min sem uso; estourar transferência ou CU-horas suspende o banco até o mês seguinte)

Medição (estimativa conservadora):
  - transferência: bytes das respostas de SELECT (texto de cada campo + cabeçalhos do protocolo)
    x 1,15 (TLS/protocolo) + 2 KB por comando enviado;
  - compute: tempo conectado + 5 min de suspensão automática, a 0,5 CU (o mínimo do Free é 0,25);
  - armazenamento: pg_database_size, lido no fim de cada execução.
A carga do histórico (de madrugada) só roda enquanto o uso do mês está abaixo de LIMITE (60%) do
plano, proporcional ao dia do mês, e o banco abaixo de 60% do armazenamento.
"""
import calendar
import datetime as dt

COTA_TRANSF = 5 * 1024 ** 3
COTA_CUH = 100.0
COTA_ARMAZ = 1 * 1024 ** 3
LIMITE = 0.60
LIMITE_MES = 0.85     # carga do histórico: até 85% da cota MENSAL de transferência e compute (sem teto por dia)
LIMITE_ARMAZ = 0.90   # e até 90% do 1 GB do banco (no limite o Neon bloqueia gravações)
CU_MEDIO = 0.5
SQL_TABELA = """CREATE TABLE IF NOT EXISTS uso_banco (
    mes TEXT PRIMARY KEY, execucoes INTEGER NOT NULL DEFAULT 0, bytes BIGINT NOT NULL DEFAULT 0,
    segundos BIGINT NOT NULL DEFAULT 0, armazenamento BIGINT, atualizado TEXT)"""
SQL_PARAM = "CREATE TABLE IF NOT EXISTS parametro (chave TEXT PRIMARY KEY, valor TEXT)"


def mes_atual():
    return dt.date.today().strftime("%Y-%m")


# uso de dez/2026 antes desta medição existir (estimado pelos logs de 01-03/12: ~0,7 GB, ~10 CU-h)
INICIAL = {"2026-12": (700 * 1024 ** 2, 10 * 3600 / CU_MEDIO - 300 * 40, 40)}


def ler(conn):
    """{'bytes', 'segundos', 'execucoes', 'armazenamento'} do mês (sem a execução atual)."""
    conn.executar(SQL_TABELA)
    if conn.pg and mes_atual() in INICIAL and parametro(conn, f"uso_inicial_{mes_atual()}") is None:
        b, seg, ex = INICIAL[mes_atual()]
        conn.executar("INSERT INTO uso_banco (mes, execucoes, bytes, segundos) VALUES (%s, %s, %s, %s) "
                      "ON CONFLICT (mes) DO UPDATE SET execucoes = uso_banco.execucoes + EXCLUDED.execucoes, "
                      "bytes = uso_banco.bytes + EXCLUDED.bytes, segundos = uso_banco.segundos + EXCLUDED.segundos",
                      (mes_atual(), ex, int(b), int(seg)))
        gravar_parametro(conn, f"uso_inicial_{mes_atual()}", "1")
    r = conn.consultar("SELECT bytes, segundos, execucoes, armazenamento FROM uso_banco WHERE mes = %s", (mes_atual(),))
    b, s, e, a = (r[0] if r else (0, 0, 0, None))
    return {"bytes": int(b or 0), "segundos": int(s or 0), "execucoes": int(e or 0), "armazenamento": a}


def armazenamento(conn):
    if not conn.pg:
        return None
    return int(conn.consultar("SELECT pg_database_size(current_database())")[0][0])


def cuh(segundos, execucoes):
    return (segundos + 300 * execucoes) / 3600 * CU_MEDIO


def situacao(conn, extra_bytes=0, extra_seg=0):
    """Uso do mês (com a execução atual) e se a carga do histórico pode continuar."""
    u = ler(conn)
    # sem teto proporcional ao dia: a carga usa a cota do mês até LIMITE_MES (folga para a coleta diária)
    t = u["bytes"] + extra_bytes
    c = cuh(u["segundos"] + extra_seg, u["execucoes"] + 1)
    arm = armazenamento(conn) or u["armazenamento"] or 0
    lim_t, lim_c, lim_a = LIMITE_MES * COTA_TRANSF, LIMITE_MES * COTA_CUH, LIMITE_ARMAZ * COTA_ARMAZ
    pode = t < lim_t and c < lim_c and arm < lim_a
    txt = (f"transferência {t / 1024 ** 2:.0f} MB ({t / COTA_TRANSF:.0%} de 5 GB; teto {lim_t / 1024 ** 2:.0f} MB) | "
           f"compute ~{c:.1f} CU-h ({c / COTA_CUH:.0%}; teto {lim_c:.1f}) | "
           f"banco {arm / 1024 ** 2:.0f} MB ({arm / COTA_ARMAZ:.0%} de 1 GB; teto {lim_a / 1024 ** 2:.0f} MB)")
    return pode, txt


def tabelas(conn):
    """[(tabela, bytes com índices)] das maiores tabelas."""
    if not conn.pg:
        return []
    return conn.consultar("SELECT relname, pg_total_relation_size(relid) FROM pg_catalog.pg_statio_user_tables "
                          "ORDER BY 2 DESC LIMIT 8")


def registrar(conn, bytes_, segundos):
    ler(conn)   # garante a linha do mês (e o uso inicial estimado) antes de somar esta execução
    arm = armazenamento(conn)
    agora = dt.datetime.now().isoformat(timespec="seconds")
    if conn.pg:
        conn.executar("INSERT INTO uso_banco (mes, execucoes, bytes, segundos, armazenamento, atualizado) "
                      "VALUES (%s, 1, %s, %s, %s, %s) ON CONFLICT (mes) DO UPDATE SET "
                      "execucoes = uso_banco.execucoes + 1, bytes = uso_banco.bytes + EXCLUDED.bytes, "
                      "segundos = uso_banco.segundos + EXCLUDED.segundos, armazenamento = EXCLUDED.armazenamento, "
                      "atualizado = EXCLUDED.atualizado", (mes_atual(), bytes_, segundos, arm, agora))
    conn.commit()


def parametro(conn, chave, padrao=None):
    conn.executar(SQL_PARAM)
    r = conn.consultar("SELECT valor FROM parametro WHERE chave = %s", (chave,))
    return r[0][0] if r else padrao


def gravar_parametro(conn, chave, valor):
    conn.executar(SQL_PARAM)
    conn.executar("DELETE FROM parametro WHERE chave = %s", (chave,))
    conn.executar("INSERT INTO parametro (chave, valor) VALUES (%s, %s)", (chave, valor))
    conn.commit()
