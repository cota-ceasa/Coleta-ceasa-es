"""Coleta diária: baixa boletins novos, guarda no banco, normaliza e gera docs/dados.json.

Uso:
    python -m coleta.run                          # todas as CEASAs, últimos 30 dias
    python -m coleta.run --ceasa ES --inicio 2026-01-01 --max 200
    python -m coleta.run --discover ES            # inspeciona o formulário (sem banco)
"""
import argparse
import datetime as dt
import hashlib
import os
import sys
from pathlib import Path

from . import db, juncao, uso
import time
from .ceasas import INSPECAO, REGISTRO
from . import cache_cotacoes
from .exportar import exportar

BRT = dt.timezone(dt.timedelta(hours=-3))  # Brasília (sem horário de verão)
SAIDA = Path("saida")  # boletins brutos e diagnósticos (vira artefato no GitHub Actions)


def agora():
    return dt.datetime.now(BRT).strftime("%H:%M:%S")


def log(*partes):
    print(f"{agora()}", *partes, flush=True)


def lista_datas(datas):
    """'2026-01-02, 2026-01-05, ...' em linhas de 8 datas, para o log ficar legível."""
    ds = [d.isoformat() for d in datas]
    return "\n".join("      " + ", ".join(ds[i:i + 8]) for i in range(0, len(ds), 8))


def normalizar_dia(conn, c, d, mapa):
    """Normaliza um boletim já gravado. True se gravou cotações; None se o parser não existe."""
    brutas = db.linhas(conn, c.id, d)
    if not brutas:  # boletim antigo sem linhas guardadas: mantém as cotações que já existem
        print(f"[{c.id}] {d}: sem linhas brutas guardadas, cotações existentes mantidas")
        return False
    cots = c.normalizar(brutas, d)
    if cots is None:
        return None
    db.gravar_cotacoes(conn, c.id, d, juncao.aplicar_em(cots, c.id, mapa))
    log(f"[{c.id}] normalizado {d}: {len(cots)} cotações ({sum(1 for x in cots if x['conferencia'] == 'validado')} validadas)")
    return True


def coletar(c, page, conn, inicio, fim, maximo, prazo=None, rebaixar=False):
    # rebaixar: baixa de novo o que já foi coletado no período (depois de corrigir o leitor de PDF)
    feitas = set() if rebaixar else db.datas_resolvidas(conn, c.id)
    mapa = juncao.carregar(conn)
    sem_parser = False
    c.inicio = inicio  # coletores que navegam por ano/mês (RJ) pulam o que é anterior
    no_site = c.datas(page)
    pend = [(d, ref) for d, ref in no_site if inicio <= d <= fim and d not in feitas]
    lote = pend[:maximo]
    log(f"[{c.id}] datas no site: {len(no_site)}"
        + (f" (de {min(d for d, _ in no_site)} a {max(d for d, _ in no_site)})" if no_site else ""))
    log(f"[{c.id}] período pedido: {inicio} a {fim} | já coletadas: {len([d for d in feitas if inicio <= d <= fim])} "
        f"| pendentes: {len(pend)}")
    if not lote:
        log(f"[{c.id}] nada a coletar: todas as datas do período já foram coletadas")
        return 0
    log(f"[{c.id}] NESTA EXECUÇÃO vou coletar {len(lote)} boletins, de {lote[0][0]} a {lote[-1][0]}:")
    print(lista_datas([d for d, _ in lote]), flush=True)
    if len(pend) > len(lote):
        log(f"[{c.id}] ficarão {len(pend) - len(lote)} pendentes (de {pend[len(lote)][0]} a {pend[-1][0]}) "
            f"para a próxima execução")
    cont = {"ok": 0, "sem_dados": 0, "erro": 0}
    seguidos = 0
    for n, (d, ref) in enumerate(lote, 1):
        if prazo and dt.datetime.now(BRT) >= prazo:
            # sobra tempo para normalizar, exportar e publicar antes do timeout do job
            log(f"[{c.id}] limite de tempo da execução atingido; o restante fica para a próxima.")
            break
        log(f"[{c.id}] ({n}/{len(lote)}) coletando {d} ...")
        t0 = dt.datetime.now()
        try:
            res = c.capturar(page, ref)
            seguidos = 0
        except Exception as e:  # noqa: BLE001
            seguidos += 1
            cont["erro"] += 1
            msg = str(e).strip() or f"{type(e).__name__} (sem mensagem)"
            db.gravar_boletim(conn, c.id, d, "erro", erro=msg[:500])
            log(f"[{c.id}] ({n}/{len(lote)}) {d} ERRO: {msg}")
            if seguidos >= 3:  # site provavelmente fora do ar: para e tenta na próxima execução
                log(f"[{c.id}] 3 erros seguidos; parando. Continua na próxima execução.")
                break
            continue
        seg = (dt.datetime.now() - t0).total_seconds()
        if not res:
            cont["sem_dados"] += 1
            db.gravar_boletim(conn, c.id, d, "sem_dados")
            log(f"[{c.id}] ({n}/{len(lote)}) {d} sem boletim no site ({seg:.0f}s)")
            continue
        bruto, ext, linhas = res
        pasta = SAIDA / c.id
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / f"{d}.{ext}").write_bytes(bruto)
        db.gravar_boletim(conn, c.id, d, "ok", hashlib.sha256(bruto).hexdigest(), linhas)
        cont["ok"] += 1
        log(f"[{c.id}] ({n}/{len(lote)}) {d} OK: {len(linhas)} linhas gravadas ({seg:.0f}s)")
        # normaliza já: se o job for interrompido, o que foi baixado já está em 'cotacao'
        if not sem_parser:
            try:
                sem_parser = normalizar_dia(conn, c, d, mapa) is None
            except Exception as e:  # noqa: BLE001  (fica pendente; normalizar() tenta no fim)
                log(f"[{c.id}] {d} falha ao normalizar agora ({e}); tenta de novo no fim")
        page.wait_for_timeout(1500)  # pausa educada com o servidor
    feitos = cont["ok"] + cont["sem_dados"] + cont["erro"]
    log(f"[{c.id}] RESUMO: {cont['ok']} coletados, {cont['sem_dados']} sem boletim, {cont['erro']} com erro "
        f"({feitos} de {len(lote)} tentados); faltam {len(pend) - cont['ok'] - cont['sem_dados']} no período")
    return len(pend) - cont["ok"] - cont["sem_dados"]


def normalizar(conn, c):
    pend = db.pendentes_normalizacao(conn, c.id)
    mapa = juncao.carregar(conn)   # nomes antigos já juntados a um nome novo
    n = 0
    for d in pend:
        try:
            r = normalizar_dia(conn, c, d, mapa)
        except Exception as e:  # noqa: BLE001  (um boletim com problema não impede publicar os demais)
            log(f"[{c.id}] {d} FALHA ao normalizar ({str(e).splitlines()[0]}); fica pendente")
            print(f"::warning::[{c.id}] {d} falhou ao normalizar: {str(e).splitlines()[0]}")
            continue
        if r is None:
            print(f"[{c.id}] parser ainda não implementado: {len(pend)} boletins aguardando normalização")
            return
        n += r
    if n:
        log(f"[{c.id}] {n} boletins normalizados")


def carregar_historico(conn, alvo, limite, prazo, coletar_antigos):
    """Baixa boletins antigos. Cada praça tem o próprio ano de início (parâmetro historico_inicio_<ID>)
    e recua um ano quando completa o atual: um site fora do ar só atrasa a própria praça.
    coletar_antigos(c, desde) devolve quantos boletins ainda faltam no período."""
    geral = uso.parametro(conn, "historico_inicio", "2024-01-01")   # ponto de partida (era único para todas)
    for c in alvo:
        pode, txt = uso.situacao(conn, conn.bytes, time.time() - conn.inicio)
        if not pode:
            log(f"[histórico] parando: uso do Neon no teto -> {txt}")
            return
        if prazo and dt.datetime.now(BRT) >= prazo:
            log("[histórico] sem tempo nesta execução; continua na próxima")
            return
        chave = f"historico_inicio_{c.id}"
        hist = max(dt.date.fromisoformat(uso.parametro(conn, chave, geral)), limite)
        log(f"[histórico] {c.id}: carga desde {hist} (limite {limite})")
        try:
            falta = coletar_antigos(c, hist)
        except Exception as e:  # noqa: BLE001  (histórico é extra: não conta como falha)
            print(f"[{c.id}] histórico FALHOU: {e}")
            continue
        if not falta and hist > limite:
            novo = max(limite, hist.replace(year=hist.year - 1))
            uso.gravar_parametro(conn, chave, novo.isoformat())
            log(f"[histórico] {c.id}: completo desde {hist}; a próxima execução começa em {novo}")


def main():
    sys.stdout.reconfigure(line_buffering=True)   # no GitHub Actions o log aparece na hora, não só no fim
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--ceasa", nargs="*", help="IDs (padrão: todas do registro)")
    ap.add_argument("--onde", choices=["nuvem", "local", "todas"], default="todas",
                    help="nuvem = CEASAs que o GitHub consegue acessar; local = as que só abrem de\n"
                         "uma conexão comum (rodam no runner do seu computador)")
    ap.add_argument("--sem-exportar", action="store_true", help="não gera o dados.json (o runner local só grava no banco)")
    ap.add_argument("--inicio", help="AAAA-MM-DD (padrão: 30 dias atrás)")
    ap.add_argument("--max", type=int, default=40, help="máx. boletins novos por CEASA nesta execução")
    ap.add_argument("--json", default="docs/dados.json", help="arquivo de saída do app")
    ap.add_argument("--discover", metavar="ID", help="inspeciona o formulário de uma CEASA e sai")
    ap.add_argument("--diagnostico", action="store_true", help="testa se o site das CEASAs abre (computador x Android) e sai")
    ap.add_argument("--perfil", choices=["computador", "android"], default="computador", help="navegador que a coleta simula")
    ap.add_argument("--renormalizar", action="store_true", help="refaz a padronização de todos os boletins já baixados (sem baixar de novo)")
    ap.add_argument("--limite-min", type=float, default=float(os.environ.get("LIMITE_MIN") or 0),
                    help="para de baixar após N minutos (deixa folga p/ normalizar e publicar antes\n"
                         "do timeout do job). 0 = sem limite")
    ap.add_argument("--historico", default=os.environ.get("CARGA_INICIO") or None, metavar="AAAA-MM-DD",
                    help="depois da coleta normal, baixa também boletins antigos desde esta data")
    ap.add_argument("--max-historico", type=int, default=int(os.environ.get("CARGA_MAX") or 200),
                    help="máx. boletins antigos por praça em cada execução")
    ap.add_argument("--madrugada", action="store_true", default=os.environ.get("MADRUGADA") == "1",
                    help="execução da madrugada: além da coleta normal, faz a carga do histórico")
    ap.add_argument("--rebaixar", action="store_true", help="baixa de novo os boletins do período, mesmo os já coletados")
    ap.add_argument("--headed", action="store_true", help="mostra o navegador (uso local)")
    a = ap.parse_args()

    from playwright.sync_api import sync_playwright

    SAIDA.mkdir(exist_ok=True)
    if a.diagnostico:
        from . import diagnostico
        with sync_playwright() as p:
            diagnostico.rodar(p, SAIDA)
        return 0

    def contexto(browser, **kw):
        if a.perfil == "android":
            kw = {**browser_p.devices["Pixel 7"], **kw}   # celular Android simulado
        return browser.new_context(ignore_https_errors=True, **kw)

    if a.discover:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=not a.headed)
            browser_p = p
            if a.discover.startswith("http"):
                from .ceasas.web import InspecaoWeb
                c = InspecaoWeb(a.discover)
            else:
                c = REGISTRO.get(a.discover) or INSPECAO.get(a.discover)
            if c is None:
                raise SystemExit(f"sem coletor/inspeção '{a.discover}'. Disponíveis: {list(REGISTRO) + list(INSPECAO)}")
            c.discover(contexto(browser, **getattr(c, "contexto", {})).new_page(), SAIDA)
            browser.close()
        return 0

    if a.renormalizar:
        a.onde = "todas"  # não acessa site nenhum: refaz todas a partir do banco
    ids = a.ceasa or [i for i, c in REGISTRO.items()
                      if a.onde == "todas" or getattr(c, "local", False) == (a.onde == "local")]
    desconhecidas = [i for i in ids if i not in REGISTRO]
    if desconhecidas:
        raise SystemExit(f"CEASA sem coletor: {desconhecidas}. Disponíveis: {list(REGISTRO)}")
    alvo = [REGISTRO[i] for i in ids]
    hoje = dt.datetime.now(BRT).date()
    inicio = dt.date.fromisoformat(a.inicio) if a.inicio else hoje - dt.timedelta(days=30)

    prazo = dt.datetime.now(BRT) + dt.timedelta(minutes=a.limite_min) if a.limite_min > 0 else None
    conn = db.conectar()
    db.registrar_ceasas(conn, alvo)
    if a.renormalizar:
        for c in alvo:
            db.renormalizar(conn, c.id)
    falhas = 0
    with sync_playwright() as p:
        browser_p = p
        browser = p.chromium.launch(headless=not a.headed)
        for c in ([] if a.renormalizar else alvo):  # uma CEASA com problema não derruba as outras
            ctx = contexto(browser, accept_downloads=True, **getattr(c, "contexto", {}))  # o site usa certificado de IP
            try:
                # fontes que publicam com atraso (arquivo mensal do Prohort, planilha do MS, EMDAGRO) olham mais longe
                ini_c = inicio if a.inicio else hoje - dt.timedelta(days=getattr(c, "janela_dias", 30))
                coletar(c, ctx.new_page(), conn, ini_c, hoje, a.max, prazo, a.rebaixar)
            except Exception as e:  # noqa: BLE001
                falhas += 1
                print(f"[{c.id}] FALHOU: {e}")
            finally:
                ctx.close()
        # carga do histórico: cada praça recua um ano por vez, no próprio ritmo, e só enquanto o uso do
        # plano gratuito do Neon estiver abaixo dos tetos de coleta/uso.py
        try:
            limite_hist = dt.date.fromisoformat(a.historico) if a.historico else None
        except ValueError:   # ex.: CARGA_INICIO=parar
            limite_hist = None
        # a carga do histórico roda em TODAS as execuções agendadas (antes, só na madrugada), com o tempo que sobrar
        if (a.madrugada or os.environ.get("HISTORICO_SEMPRE", "1") == "1") and limite_hist and not a.renormalizar and not a.inicio:
            def coletar_antigos(c, hist):
                ctx = contexto(browser, accept_downloads=True, **getattr(c, "contexto", {}))
                try:
                    return coletar(c, ctx.new_page(), conn, hist, inicio - dt.timedelta(days=1), a.max_historico, prazo)
                finally:
                    ctx.close()
            carregar_historico(conn, alvo, limite_hist, prazo, coletar_antigos)
        browser.close()

    for c in alvo:
        normalizar(conn, c)
    if not a.sem_exportar:   # só na nuvem, com todas as praças normalizadas
        aplicar = os.environ.get("JUNCOES", "aplicar") != "simular"
        try:   # junção é melhoria: se falhar, o app ainda é publicado com os dados novos
            if aplicar:
                juncao.desfazer_bloqueadas(conn)      # reverte junções marcadas como erradas (NAO_JUNTAR)
            juncao.padronizar_legado(conn, aplicar)   # nomes antigos fora do padrão -> padrão (une as séries)
            df = cache_cotacoes.cotacoes(conn)        # cópia local + só os dias que mudaram no banco
            if juncao.detectar(conn, aplicar, cache_cotacoes.linhas_juncao(df)) and aplicar:
                df = None                             # junção mudou o banco: recarrega abaixo
        except Exception as e:  # noqa: BLE001
            falhas_juncao = e
            df = None
            log(f"[junção] FALHOU, publicando mesmo assim: {e}")
        else:
            falhas_juncao = None
        if df is None:
            df = cache_cotacoes.cotacoes(conn)
        exportar(conn, a.json, df)
    try:
        n = db.podar_linhas_brutas(conn)
        if n:
            log(f"[espaço] {n} linhas brutas com mais de {db.DIAS_LINHAS_BRUTAS} dias apagadas (cotações mantidas)")
    except Exception as e:  # noqa: BLE001
        log(f"[espaço] não consegui apagar linhas brutas antigas ({e})")
    try:
        uso.registrar(conn, conn.bytes, int(time.time() - conn.inicio))
        log(f"[uso do Neon no mês] {uso.situacao(conn)[1]}")
        log("[uso do Neon] maiores tabelas: " + ", ".join(f"{t} {b / 1024 ** 2:.0f} MB" for t, b in uso.tabelas(conn)))
    except Exception as e:  # noqa: BLE001
        log(f"[uso do Neon] não consegui registrar ({e})")
    conn.close()
    if not a.sem_exportar and falhas_juncao:   # aviso amarelo no GitHub, sem impedir a publicação
        print(f"::warning::junção de séries falhou: {falhas_juncao}")
    return 1 if (falhas == len(alvo) and not a.renormalizar) else 0  # erro só se todas falharem (o GitHub avisa por e-mail)


if __name__ == "__main__":
    sys.exit(main())
