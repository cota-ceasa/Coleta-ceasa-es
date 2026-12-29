"""Banco da coleta: Postgres (Neon/Supabase) quando existe DATABASE_URL; senão um arquivo
SQLite local (coleta.db) para testar no seu computador sem criar conta em nada.

Usa as tabelas ceasa, boletim, linha_bruta e cotacao (colunas ceasa_id, pdf_sha256, ...),
no mesmo formato das que já existem no Neon. Não depende de chaves/índices das tabelas:
"gravar" é sempre apagar o dia e inserir de novo."""
import datetime as dt
import json
import os
from pathlib import Path

SCHEMA = Path(__file__).with_name("schema.sql")
SQLITE_ARQ = os.environ.get("COLETA_SQLITE", "coleta.db")
DIAS_RETENTAR = 4   # boletim "sem dados" de datas recentes é tentado de novo (o site pode publicar depois)


class Conexao:
    def __init__(self, raw, postgres, url=None):
        self.raw, self.pg, self.url = raw, postgres, url
        self.escrita_pendente = False   # houve INSERT/UPDATE/DELETE desde o último commit
        self.celulas_array = False   # no Neon antigo, linha_bruta.celulas é text[]
        self.bytes = 0               # estimativa de bytes trafegados (coleta/uso.py)
        import time
        self.inicio = time.time()

    def _sql(self, sql):
        return sql if self.pg else sql.replace("%s", "?")

    def d(self, data):
        """date -> o que o banco espera (Postgres: date; SQLite: texto ISO)."""
        return data if self.pg else data.isoformat()

    def _perdida(self, e):
        """Conexão caiu (ex.: Neon encerra a sessão parada numa transação aberta)?"""
        if not self.pg:
            return False
        import psycopg
        return isinstance(e, psycopg.OperationalError) or self.raw.closed

    def _reconectar(self):
        try:
            self.raw.close()
        except Exception:
            pass
        print("[db] conexão com o banco caiu; reconectando")
        self.raw = _conectar_pg(self.url)

    def _rodar(self, fn, sql):
        """Executa; se a conexão caiu e não há escrita sem commit a perder, reconecta e repete uma vez."""
        escrita = sql.lstrip().split(None, 1)[0].upper() in ("INSERT", "UPDATE", "DELETE")
        for tentativa in (1, 2):
            cur = self.raw.cursor()
            try:
                fn(cur)
                break
            except Exception as e:
                if tentativa == 1 and self._perdida(e) and not self.escrita_pendente:
                    self._reconectar()
                    continue
                try:
                    self.raw.rollback()   # sem isso o Postgres recusa todos os comandos seguintes
                except Exception:
                    pass
                self.escrita_pendente = False
                raise
        if escrita:
            self.escrita_pendente = True
        return cur

    def executar(self, sql, params=()):
        self.bytes += 2048
        return self._rodar(lambda cur: cur.execute(self._sql(sql), params), sql)

    def varios(self, sql, lista):
        self.bytes += 2048 * max(1, len(lista) // 500)
        if lista:
            self._rodar(lambda cur: cur.executemany(self._sql(sql), lista), sql)

    def consultar(self, sql, params=()):
        linhas = self.executar(sql, params).fetchall()
        # resposta: 7 bytes por linha + 4 por campo + o texto do valor; x1,15 de TLS/protocolo
        self.bytes += int(sum(7 + sum(4 + len(str(v)) for v in r) for r in linhas) * 1.15)
        return linhas

    def commit(self):
        self.raw.commit()
        self.escrita_pendente = False

    def close(self):
        self.raw.close()


def _data(v):
    return v if isinstance(v, dt.date) else dt.date.fromisoformat(str(v)[:10])


def _conectar_pg(url):
    """Conecta no Postgres. Se a rede do runner não alcançar o endereço IPv6 do servidor
    ('Network is unreachable'), tenta de novo forçando IPv4 (hostaddr), mantendo o nome do host
    para o TLS/SNI."""
    import socket
    from urllib.parse import urlparse

    import psycopg  # instalado via requirements.txt

    try:
        return psycopg.connect(url)
    except psycopg.OperationalError as e:
        host = urlparse(url).hostname
        try:
            ipv4 = sorted({a[4][0] for a in socket.getaddrinfo(host, None, socket.AF_INET)}) if host else []
        except socket.gaierror:
            ipv4 = []
        if not ipv4:
            raise
        print(f"[db] conexão falhou ({str(e).splitlines()[0][:120]}); tentando por IPv4 {ipv4[0]}")
        return psycopg.connect(url, hostaddr=ipv4[0])


def conectar():
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        conn = Conexao(_conectar_pg(url), True, url)
    else:
        import sqlite3
        print(f"[db] DATABASE_URL não definida: usando o arquivo local {SQLITE_ARQ}")
        conn = Conexao(sqlite3.connect(SQLITE_ARQ), False)
    sem_comentarios = "\n".join(l.split("--")[0] for l in SCHEMA.read_text(encoding="utf-8").splitlines())
    for cmd in sem_comentarios.split(";"):
        if cmd.strip():
            conn.executar(cmd)
    conn.commit()
    if conn.pg:
        tipo = conn.consultar(
            "SELECT data_type FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = 'linha_bruta' AND column_name = 'celulas'")
        conn.celulas_array = bool(tipo) and tipo[0][0] == "ARRAY"
    return conn


def registrar_ceasas(conn, coletores):
    for c in coletores:
        cur = conn.executar("UPDATE ceasa SET nome = %s, uf = %s WHERE id = %s", (c.nome, c.uf, c.id))
        if cur.rowcount == 0:
            conn.executar("INSERT INTO ceasa (id, nome, uf, ativo) VALUES (%s, %s, %s, TRUE)", (c.id, c.nome, c.uf))
    conn.commit()


# Boletim que falhou (erro ou "sem dados") mais de MAX_FALHAS vezes depois do horário esperado não virá
# mais: a data é ignorada naquela praça. Para tentar de novo: Run workflow com "rebaixar".
MAX_FALHAS = 10
# horário esperado = 21:00 (Brasília) do dia do boletim. O monitor (25/11 a 29/12/2026) viu publicações até
# 20:34; falhas antes disso não contam, porque o boletim ainda pode sair.
HORA_ESPERADA = dt.time(21, 0)
BRT = dt.timezone(dt.timedelta(hours=-3))


def passou_do_horario(data, agora=None):
    agora = agora or dt.datetime.now(BRT)
    return agora >= dt.datetime.combine(data, HORA_ESPERADA, BRT)


def datas_resolvidas(conn, ceasa):
    """Datas que não precisam ser baixadas de novo: 'ok', 'sem_dados' com mais de DIAS_RETENTAR dias e as
    que falharam mais de MAX_FALHAS vezes depois do horário esperado."""
    corte = dt.date.today() - dt.timedelta(days=DIAS_RETENTAR)
    linhas = conn.consultar(
        "SELECT data FROM boletim WHERE ceasa_id = %s AND (status = 'ok' OR (status = 'sem_dados' AND data < %s)"
        " OR COALESCE(tentativas, 0) > %s)",
        (ceasa, conn.d(corte), MAX_FALHAS))
    return {_data(r[0]) for r in linhas}


def gravar_boletim(conn, ceasa, data, status, hash=None, linhas=None, erro=None):
    agora = dt.datetime.now(dt.timezone.utc)
    agora = agora if conn.pg else agora.strftime("%Y-%m-%d %H:%M:%S")
    d = conn.d(data)
    tent = 1 if status in ("erro", "sem_dados") and passou_do_horario(data) else 0   # falhas que contam
    cur = conn.executar(
        "UPDATE boletim SET status = %s, pdf_sha256 = %s, erro = %s, normalizado = FALSE, coletado_em = %s, "
        "tentativas = CASE WHEN %s = 1 THEN COALESCE(tentativas, 0) + 1 ELSE COALESCE(tentativas, 0) END "
        "WHERE ceasa_id = %s AND data = %s",
        (status, hash, erro, agora, tent, ceasa, d))
    if cur.rowcount == 0:
        conn.executar(
            "INSERT INTO boletim (ceasa_id, data, status, pdf_sha256, erro, tentativas, normalizado, coletado_em) "
            "VALUES (%s, %s, %s, %s, %s, %s, FALSE, %s)",
            (ceasa, d, status, hash, erro, tent, agora))
    if linhas is not None:
        conn.executar("DELETE FROM linha_bruta WHERE ceasa_id = %s AND data = %s", (ceasa, d))
        conn.varios(
            "INSERT INTO linha_bruta (ceasa_id, data, pagina, ordem, metodo, celulas) VALUES (%s, %s, %s, %s, %s, %s)",
            [(ceasa, d, pag, i, met, list(cel) if conn.celulas_array else json.dumps(cel, ensure_ascii=False))
             for i, (pag, _ordem, met, cel) in enumerate(linhas)])
    conn.commit()


def pendentes_normalizacao(conn, ceasa):
    return [_data(r[0]) for r in conn.consultar(
        "SELECT data FROM boletim WHERE ceasa_id = %s AND status = 'ok' AND normalizado = FALSE ORDER BY data",
        (ceasa,))]


def linhas(conn, ceasa, data):
    """[(pagina, ordem, metodo, [celulas])] na ordem original."""
    out = []
    for pag, ordem, met, cel in conn.consultar(
            "SELECT pagina, ordem, metodo, celulas FROM linha_bruta WHERE ceasa_id = %s AND data = %s "
            "ORDER BY pagina, ordem", (ceasa, conn.d(data))):
        if isinstance(cel, str):
            cel = json.loads(cel)
        out.append((pag, ordem, met, ["" if c is None else str(c) for c in cel]))
    return out


def gravar_cotacoes(conn, ceasa, data, cotacoes):
    d = conn.d(data)
    conn.executar("DELETE FROM cotacao WHERE ceasa_id = %s AND data = %s", (ceasa, d))
    conn.varios(
        "INSERT INTO cotacao (ceasa_id, data, produto, detalhe, embalagem, minimo, comum, maximo, "
        "situacao, conferencia) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        [(ceasa, d, c["produto"], c["detalhe"], c["embalagem"], c["minimo"], c["comum"], c["maximo"],
          c["situacao"], c["conferencia"]) for c in cotacoes])
    conn.executar("UPDATE boletim SET normalizado = TRUE WHERE ceasa_id = %s AND data = %s", (ceasa, d))
    conn.commit()


def renormalizar(conn, ceasa):
    """Marca todos os boletins para serem normalizados de novo (use depois de melhorar o parser)."""
    conn.executar("UPDATE boletim SET normalizado = FALSE WHERE ceasa_id = %s AND status = 'ok'", (ceasa,))
    conn.commit()


def cotacoes_validadas(conn):
    f = lambda v: None if v is None else float(v)
    return [(str(_data(r[0])), r[1], r[2], r[3], r[4], f(r[5]), f(r[6]), f(r[7]), r[8], r[9]) for r in conn.consultar(
        "SELECT data, ceasa_id, produto, detalhe, embalagem, minimo, comum, maximo, situacao, conferencia "
        "FROM cotacao WHERE conferencia = 'validado' ORDER BY data, ceasa_id, produto, detalhe")]


def rotulos(conn):
    return {r[0]: r[1] for r in conn.consultar("SELECT id, nome FROM ceasa ORDER BY id")}


DIAS_LINHAS_BRUTAS = int(os.environ.get("DIAS_LINHAS_BRUTAS") or 90)


def podar_linhas_brutas(conn, dias=DIAS_LINHAS_BRUTAS):
    """Apaga as linhas brutas (texto lido do PDF/página) de boletins já padronizados com mais de
    'dias' dias, para caber no plano gratuito do Neon (1 GB). As cotações ficam; só deixa de ser possível
    repadronizar esses boletins sem baixar de novo (--rebaixar). Compacta a tabela se apagou muito."""
    corte = conn.d(dt.date.today() - dt.timedelta(days=dias))
    cur = conn.executar("DELETE FROM linha_bruta AS l WHERE l.data < %s AND EXISTS (SELECT 1 FROM boletim b "
                        "WHERE b.ceasa_id = l.ceasa_id AND b.data = l.data AND b.normalizado)", (corte,))
    n = cur.rowcount or 0
    conn.commit()
    if n and conn.pg and n >= 20000:
        conn.raw.autocommit = True   # VACUUM não roda dentro de transação
        try:
            conn.executar("VACUUM FULL linha_bruta")
        finally:
            conn.raw.autocommit = False
    return n
