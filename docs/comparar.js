/* PREÇO À VI$TA — Comparação histórica entre praças (até 5)
 * Abre a partir do detalhe de um produto. Uma linha por praça com o preço comum ao longo do tempo:
 * preço diário (1 e 3 meses) ou média semanal (1 ano). Mesmos períodos do detalhe (até 1 ano);
 * mais que isso, só sob consulta.
 * Abaixo, um quadro por praça com média, menor, maior e última cotação do período.
 * Item cotado numa praça só: avisa e oferece comparar com produtos semelhantes (mesmo produto e
 * mesma unidade de preço, de qualquer tipo/classificação) nas outras praças. Nesse modo, cada outra
 * praça usa UM tipo só: o de preço mais próximo do item nos últimos 30 dias (tipos muito diferentes,
 * como Breda e Avocado, distorcem uma média). O usuário pode trocar o tipo de cada praça.
 */
const COMP = {
    MAX: 5,
    get PERIODOS() { return PERIODOS; }   // os mesmos do detalhe do produto (app.js): 1 mês, 3 meses, 1 ano
};

const pracasDoItem = (it) => dados.mercados.map(m => m.id).filter(id => it.m[id]);
const normNome = (t) => (t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase();

// Semelhantes do item (que está numa praça só): { praça: [itens] } nas outras praças,
// com o mesmo nome de produto e a mesma unidade de preço (tipos e classificações diferentes entram juntos)
function semelhantesDoItem(it, origem) {
    const nome = normNome(it.p), grupos = {}, fora = new Set([].concat(origem));   // praça ou lista de praças do item
    for (const x of dados.itens) {
        if (x === it || x.u !== it.u || normNome(x.p) !== nome) continue;
        for (const id of Object.keys(x.m)) if (!fora.has(id)) (grupos[id] = grupos[id] || []).push(x);
    }
    return grupos;
}
// preço médio recente (últimos 30 dias de cotação; se não houver, as 5 últimas)
function precoRecente(x, id) {
    const p = serie(x, id);
    if (!p.length) return null;
    const ini = somarDias(p[p.length - 1].d, -30);
    const r = p.filter(q => q.d >= ini), use = r.length ? r : p.slice(-5);
    return use.reduce((a, q) => a + q.v, 0) / use.length;
}
// em cada praça, o tipo cujo preço recente é mais próximo do item de origem (proporcionalmente)
function tipoMaisProximo(lista, id, ref) {
    let melhor = lista[0], dist = Infinity;
    for (const x of lista) {
        const v = precoRecente(x, id);
        const d = v && ref ? Math.abs(Math.log(v / ref)) : Infinity;
        if (d < dist) { dist = d; melhor = x; }
    }
    return melhor;
}
// série de uma praça na comparação: o próprio item ou, no modo semelhantes, o tipo escolhido daquela praça
function serieComp(c, it, id) {
    if (!c.sim || c.sim.origens.includes(id)) return serie(it, id);
    return serie(c.sim.escolha[id], id);
}
const nomeTipo = (x) => [x.d || 'sem tipo', x.e !== 'kg' ? x.e : ''].filter(Boolean).join(' ');
// troca o tipo usado numa praça (select do quadro "Produtos semelhantes")
document.addEventListener('change', (e) => {
    const s = e.target.closest('[data-comp-tipo]');
    if (!s || !det.comp || !det.comp.sim) return;
    const x = det.comp.sim.grupos[s.dataset.compTipo].find(i => i.k === s.value);
    if (!x) return;
    det.comp.sim.escolha[s.dataset.compTipo] = x;
    Graf.zoomH = null;
    renderComparar();
});
const pracasComp = (c, it) => c.sim ? c.sim.ids : pracasDoItem(it);

// segunda-feira da semana de uma data ISO
function inicioSemanaISO(d) {
    const t = new Date(d + 'T12:00:00');
    t.setDate(t.getDate() - (t.getDay() + 6) % 7);
    return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, '0')}-${String(t.getDate()).padStart(2, '0')}`;
}
// [{d, v}] diário -> média por semana ou por mês ({d: início do período, v: média})
function agregarComp(pts, porMes) {
    const acc = new Map();
    for (const { d, v } of pts) {
        const k = porMes ? d.slice(0, 7) + '-01' : inicioSemanaISO(d);
        const a = acc.get(k) || [0, 0];
        a[0] += v; a[1]++;
        acc.set(k, a);
    }
    return [...acc.entries()].sort((a, b) => (a[0] < b[0] ? -1 : 1)).map(([d, [s, n]]) => ({ d, v: s / n }));
}

// Praças da comparação: as do CLIENTE (marcadas no filtro de locais) que têm o item ou, se não têm,
// o mesmo produto de outro tipo (aí o cliente escolhe o tipo no quadro "Produtos semelhantes").
// O filtro do cliente nunca é alterado aqui. Se sobrar espaço (até COMP.MAX), as capitais mais próximas
// aparecem como SUGESTÕES para tocar e incluir. Se as praças do cliente derem só uma linha,
// a primeira sugestão entra no gráfico para haver comparação.
function montarComp(it, dias, antes) {
    const origens = pracasDoItem(it), grupos = semelhantesDoItem(it, origens);
    const minhas = mercadosSel.filter(id => origens.includes(id) || grupos[id]);
    const c = { ids: [], dias, aviso: '', unica: false, extras: (antes && antes.extras) || [] };
    if (antes && antes.sim) c.sim = antes.sim;
    const sem = mercadosSel.filter(id => !minhas.includes(id));
    c.ids = minhas.slice(0, COMP.MAX);
    // nenhuma praça do cliente tem o produto: parte da praça do detalhe (ou da primeira que tem o item)
    if (!c.ids.length) c.ids = (det.mercs || []).filter(id => origens.includes(id)).slice(0, 1);
    if (!c.ids.length) c.ids = origens.slice(0, 1);
    // sugestões já tocadas pelo cliente continuam no gráfico enquanto houver espaço
    for (const id of c.extras) if (c.ids.length < COMP.MAX && !c.ids.includes(id)) c.ids.push(id);
    if (c.ids.length < 2) {
        const sug = sugestoesComp(c, it)[0];
        if (sug) c.ids.push(sug);
    }
    if (c.ids.some(id => !origens.includes(id)) && !c.sim) prepararSim(c, it);
    c.ids = dados.mercados.map(m => m.id).filter(id => c.ids.includes(id));
    c.unica = origens.length < 2 && !Object.keys(grupos).length;   // nem o item nem semelhantes em outra praça
    c.aviso = [sem.length ? `${sem.map(sig).join(', ')}: sem cotação de ${it.p}.` : '',
               minhas.length > COMP.MAX ? `Máximo de ${COMP.MAX} praças: mostrando as ${COMP.MAX} primeiras marcadas.` : ''].filter(Boolean).join(' ');
    return c;
}
// coordenadas (lat, lon) das capitais: reserva para praça ou DDD sem coordenada própria
const COORD_UF = {
    AC: [-9.97, -67.81], AL: [-9.67, -35.74], AM: [-3.12, -60.02], AP: [0.03, -51.07], BA: [-12.97, -38.50],
    CE: [-3.73, -38.52], DF: [-15.79, -47.88], ES: [-20.32, -40.34], GO: [-16.69, -49.26], MA: [-2.53, -44.30],
    MG: [-19.92, -43.94], MS: [-20.46, -54.62], MT: [-15.60, -56.10], PA: [-1.46, -48.50], PB: [-7.12, -34.86],
    PE: [-8.05, -34.88], PI: [-5.09, -42.80], PR: [-25.43, -49.27], RJ: [-22.91, -43.17], RN: [-5.79, -35.21],
    RO: [-8.76, -63.90], RR: [2.82, -60.67], RS: [-30.03, -51.23], SC: [-27.59, -48.55], SE: [-10.91, -37.07],
    SP: [-23.55, -46.63], TO: [-10.18, -48.33]
};
// estado de cada DDD (o 61 também atende parte de GO; fica DF)
const UF_DDD = {};
[['SP', '11 12 13 14 15 16 17 18 19'], ['RJ', '21 22 24'], ['ES', '27 28'], ['MG', '31 32 33 34 35 37 38'],
 ['PR', '41 42 43 44 45 46'], ['SC', '47 48 49'], ['RS', '51 53 54 55'], ['DF', '61'], ['GO', '62 64'], ['TO', '63'],
 ['MT', '65 66'], ['MS', '67'], ['AC', '68'], ['RO', '69'], ['BA', '71 73 74 75 77'], ['SE', '79'], ['PE', '81 87'],
 ['AL', '82'], ['PB', '83'], ['RN', '84'], ['CE', '85 88'], ['PI', '86 89'], ['PA', '91 93 94'], ['AM', '92 97'],
 ['RR', '95'], ['AP', '96'], ['MA', '98 99']].forEach(([uf, ddds]) => ddds.split(' ').forEach(d => { UF_DDD[d] = uf; }));
// cidade principal de cada DDD (lat, lon): o local do cliente é a cidade-polo da área do DDD dele
const COORD_DDD = {
    11: [-23.55, -46.63], 12: [-23.18, -45.89], 13: [-23.96, -46.33], 14: [-22.31, -49.06], 15: [-23.50, -47.46],
    16: [-21.18, -47.81], 17: [-20.82, -49.38], 18: [-22.12, -51.39], 19: [-22.91, -47.06],
    21: [-22.91, -43.17], 22: [-21.75, -41.32], 24: [-22.52, -44.10], 27: [-20.32, -40.34], 28: [-20.85, -41.11],
    31: [-19.92, -43.94], 32: [-21.76, -43.35], 33: [-18.85, -41.95], 34: [-18.92, -48.28], 35: [-21.55, -45.43],
    37: [-20.14, -44.88], 38: [-16.73, -43.86],
    41: [-25.43, -49.27], 42: [-25.09, -50.16], 43: [-23.31, -51.16], 44: [-23.42, -51.94], 45: [-24.96, -53.46],
    46: [-26.23, -52.67], 47: [-26.30, -48.85], 48: [-27.59, -48.55], 49: [-27.10, -52.62],
    51: [-30.03, -51.23], 53: [-31.77, -52.34], 54: [-29.17, -51.18], 55: [-29.69, -53.81],
    61: [-15.79, -47.88], 62: [-16.69, -49.26], 63: [-10.18, -48.33], 64: [-17.80, -50.93], 65: [-15.60, -56.10],
    66: [-16.47, -54.64], 67: [-20.46, -54.62], 68: [-9.97, -67.81], 69: [-8.76, -63.90],
    71: [-12.97, -38.50], 73: [-14.79, -39.28], 74: [-9.41, -40.50], 75: [-12.27, -38.97], 77: [-14.86, -40.84],
    79: [-10.91, -37.07], 81: [-8.05, -34.88], 82: [-9.67, -35.74], 83: [-7.12, -34.86], 84: [-5.79, -35.21],
    85: [-3.73, -38.52], 86: [-5.09, -42.80], 87: [-9.39, -40.50], 88: [-7.21, -39.32], 89: [-7.08, -41.47],
    91: [-1.46, -48.50], 92: [-3.12, -60.02], 93: [-2.44, -54.71], 94: [-5.37, -49.12], 95: [2.82, -60.67],
    96: [0.03, -51.07], 97: [-3.35, -64.71], 98: [-2.53, -44.30], 99: [-5.53, -47.48]
};
// cidade de cada praça (lat, lon); praça fora da lista usa a capital do estado dela
const COORD_PRACA = {
    BA: [-12.97, -38.50], CE: [-3.87, -38.63], CRI: [-7.21, -39.32], TIA: [-3.73, -40.99], DF: [-15.79, -47.88],
    ES: [-20.32, -40.34], GO: [-16.69, -49.26], BH: [-19.93, -44.05], MG: [-19.93, -44.05], JF: [-21.76, -43.35],
    UDI: [-18.92, -48.28], CAR: [-19.79, -42.14], GV: [-18.85, -41.95], BAR: [-21.23, -43.77], UBA: [-19.75, -47.93],
    MS: [-20.46, -54.62], CGR: [-20.46, -54.62], MT: [-15.60, -56.10], PE: [-8.05, -34.88],
    CWB: [-25.43, -49.27], MGA: [-23.42, -51.94], LDA: [-23.31, -51.16], FOZ: [-25.55, -54.59], CVL: [-24.96, -53.46],
    MCZ: [-9.67, -35.74], JUA: [-9.41, -40.50], SLZ: [-2.53, -44.30], JPA: [-7.12, -34.86], PTS: [-7.02, -37.28],
    CRU: [-8.28, -35.98], CXS: [-29.17, -51.18], CPS: [-22.91, -47.06], ATB: [-21.21, -50.43], ARQ: [-21.79, -48.18],
    BAU: [-22.31, -49.06], FRA: [-20.54, -47.40], MRL: [-22.21, -49.95], PIR: [-22.73, -47.65], PPR: [-22.12, -51.39],
    RPO: [-21.18, -47.81], SJC: [-23.18, -45.89], SJR: [-20.82, -49.38], SOR: [-23.50, -47.46], PMW: [-10.18, -48.33],
    RJ: [-22.91, -43.17], RN: [-5.79, -35.21], RS: [-30.03, -51.23], SC: [-27.61, -48.63], SE: [-10.91, -37.07],
    SP: [-23.55, -46.63]
};
const coordTel = (tel) => {
    const t = String(tel || '').replace(/\D/g, ''), ddd = t.slice(0, 2);
    return t.length >= 10 ? COORD_DDD[ddd] || COORD_UF[UF_DDD[ddd]] || null : null;
};
// local do cliente: a cidade-polo do DDD do celular do cadastro (null sem cadastro ou DDD desconhecido)
function coordCliente() {
    const u = typeof Auth !== 'undefined' && Auth.usuario();
    return u ? coordTel(u.tel) : null;
}
const coordPraca = id => COORD_PRACA[id] || COORD_UF[ufDe(mercadoPor(id))];
// praça mais próxima da cidade-polo do DDD de um celular (empate: a capital); null se não souber
function pracaDoTelefone(tel) {
    const local = coordTel(tel);
    if (!local || !dados) return null;
    const lista = dados.mercados.map((m, ordem) => ({ id: m.id, km: kmCoord(coordPraca(m.id), local), cap: ehCapital(m) ? 0 : 1, ordem }))
        .filter(x => x.km < Infinity)
        .sort((a, b) => a.km - b.km || a.cap - b.cap || a.ordem - b.ordem);
    return lista.length ? lista[0].id : null;
}
function kmEntre(idA, idB) { return kmCoord(coordPraca(idA), coordPraca(idB)); }
function kmCoord(a, b) {
    if (!a || !b) return Infinity;
    const r = Math.PI / 180, dLat = (b[0] - a[0]) * r, dLon = (b[1] - a[1]) * r;
    const h = Math.sin(dLat / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dLon / 2) ** 2;
    return 12742 * Math.asin(Math.sqrt(h));
}
// sugestões fora do gráfico: só CAPITAIS com o item ou com o mesmo produto de outro tipo, das mais
// próximas para as mais distantes do cliente (DDD do cadastro) ou, sem cadastro, das praças dele
function sugestoesComp(c, it) {
    const origens = pracasDoItem(it), grupos = semelhantesDoItem(it, origens), vaga = COMP.MAX - c.ids.length;
    if (vaga <= 0) return [];
    // com cadastro: distância até a capital do estado do DDD do cliente; sem: até as praças dele
    const local = coordCliente(), ref = mercadosSel.length ? mercadosSel : c.ids;
    const dist = id => local ? kmCoord(coordPraca(id), local) : Math.min(...ref.map(r => kmEntre(id, r)));
    return dados.mercados.map(m => m.id)
        .filter(id => !c.ids.includes(id) && ehCapital(mercadoPor(id)) && (origens.includes(id) || grupos[id]))
        .map(id => ({ id, km: dist(id) }))
        .sort((a, b) => a.km - b.km)
        .slice(0, vaga).map(x => x.id);
}
function abrirComparar() {
    const it = itemPorChave(det.key);
    det.comp = montarComp(it, (PERIODOS.find(p => p.dias === periodoDias) || PERIODOS[0]).dias);
    Graf.zoomH = null;
    history.pushState({ det: det.key, comp: true }, '');
    renderComparar();
    window.scrollTo(0, 0);
}
// O filtro de locais da página principal (o mesmo botão e quadro) também fica nesta página:
// as praças marcadas nele são as comparadas (até 5).
const _casaFiltro = {};
function trazerFiltroLocal() {
    const alvo = el('comp-filtro-local'), f = el('btn-mercado') && el('btn-mercado').parentElement;
    if (!alvo || !f) return;
    if (!_casaFiltro.pai) { _casaFiltro.pai = f.parentElement; _casaFiltro.prox = f.nextSibling; }
    alvo.appendChild(f);
}
function devolverFiltroLocal() {
    const f = el('btn-mercado') && el('btn-mercado').parentElement;
    if (f && _casaFiltro.pai && f.parentElement !== _casaFiltro.pai) _casaFiltro.pai.insertBefore(f, _casaFiltro.prox);
}
// o cliente mudou o filtro de locais: refaz a comparação com as praças dele
function sincronizarComp() {
    const c = det && det.comp;
    if (!c) return;
    const it = itemPorChave(det.key);
    det.comp = montarComp(it, c.dias, { sim: c.sim, extras: (c.extras || []).filter(id => !mercadosSel.includes(id)) });
    Graf.zoomH = null;
    renderComparar();
}
// toque numa sugestão: entra no gráfico sem mexer no filtro do cliente
function incluirSugestaoComp(id) {
    const c = det.comp, it = itemPorChave(det.key);
    if (!c || c.ids.includes(id) || c.ids.length >= COMP.MAX) return;
    c.extras = [...(c.extras || []), id];
    c.ids = dados.mercados.map(m => m.id).filter(x => x === id || c.ids.includes(x));
    if (!pracasDoItem(it).includes(id) && !c.sim) prepararSim(c, it);
    Graf.zoomH = null;
    renderComparar();
}
function fecharComparar() {
    devolverFiltroLocal();
    det.comp = null;
    Graf.zoomH = null;
    Graf.fmtCurta = Graf.fmtLonga = null;
    renderDetalhe();
    window.scrollTo(0, 0);
}
function alternarPracaComp(id) {
    const c = det.comp, on = c.ids.includes(id);
    c.aviso = '';
    if (on) {
        if (c.ids.length === 1) return;
        c.ids = c.ids.filter(x => x !== id);
    } else if (c.ids.length >= COMP.MAX) {
        c.aviso = `Máximo de ${COMP.MAX} praças. Desmarque uma para incluir outra.`;
        return renderComparar();
    } else {
        c.ids = [...c.ids, id];
    }
    c.ids = dados.mercados.map(m => m.id).filter(x => c.ids.includes(x));
    Graf.zoomH = null;
    renderComparar();
}
// item numa praça só: troca o aviso pela comparação com os semelhantes das outras praças
// Também serve para INCLUIR outras praças quando o item existe em poucas: as praças com o mesmo
// produto (outro tipo/classificação) entram na lista para marcar/desmarcar; as marcadas continuam.
function prepararSim(c, it) {
    const origens = pracasDoItem(it), origem = origens[0];
    const grupos = semelhantesDoItem(it, origens);
    const ids = dados.mercados.map(m => m.id).filter(id => origens.includes(id) || grupos[id]);
    const ref = precoRecente(it, c.ids.find(id => origens.includes(id)) || origem), escolha = {};
    for (const id of Object.keys(grupos)) escolha[id] = tipoMaisProximo(grupos[id], id, ref);
    c.sim = { origem, origens, grupos, ids, escolha, ref };
}
function compararSemelhantes() {
    const c = det.comp, it = itemPorChave(det.key);
    prepararSim(c, it);
    c.unica = false;
    c.aviso = '';
    Graf.zoomH = null;
    renderComparar();
    window.scrollTo(0, 0);
}
function renderUnica(it) {
    const origem = pracasDoItem(it)[0], grupos = semelhantesDoItem(it, origem), outras = Object.keys(grupos);
    const detalhe = it.d.replace(/\bLonga Vida\b/g, 'LV');
    const nome = `${it.p}${detalhe ? ' ' + detalhe : ''}`;
    el('vista-detalhe').innerHTML = `
        <div class="flex items-center justify-between">
            <button data-act="voltar" class="text-slate-200 hover:text-white font-semibold py-2 pr-3 -ml-1"><i class="fa-solid fa-arrow-left mr-1.5"></i>Voltar</button>
        </div>
        <div class="bg-mata-900 border border-mata-800 rounded-2xl p-5 space-y-4">
            <p class="text-xs font-bold text-verde-claro uppercase tracking-wide"><i class="fa-solid fa-scale-balanced mr-1"></i>Comparação entre praças</p>
            <p class="text-white text-lg leading-snug">O produto <b>${esc(nome)}</b>, com esse nome, só tem cotação em <b>${esc(nomeCurto(mercadoPor(origem)))}</b>.</p>
            ${outras.length ? `
                <p class="text-slate-300">Gostaria de comparar com produtos semelhantes em outras praças? Encontramos <b>${esc(it.p)}</b> em ${outras.length} outra${outras.length > 1 ? 's' : ''} praça${outras.length > 1 ? 's' : ''} (${outras.map(sig).join(', ')}). Em cada praça usamos o tipo de preço mais parecido com o deste item no último mês, e você pode trocar.</p>
                <div class="flex gap-2">
                    <button data-act="comp-sim" class="flex-1 bg-ouro hover:brightness-95 text-black font-bold rounded-2xl py-3 transition">Sim, comparar</button>
                    <button data-act="voltar" class="flex-1 bg-mata-800 hover:bg-mata-700 text-white font-semibold rounded-2xl py-3 transition-colors">Não</button>
                </div>`
            : `<p class="text-slate-300">Também não encontramos produtos semelhantes (${esc(it.p)}, ${UNIDADE[it.u]}) em outras praças.</p>`}
        </div>`;
}

function periodoComp(dias) {
    det.comp.dias = +dias;
    det.comp.aviso = '';
    Graf.zoomH = null;
    renderComparar();
}

function renderComparar() {
    const y = window.scrollY;
    const c = det.comp, it = itemPorChave(det.key);
    devolverFiltroLocal();   // o innerHTML abaixo apagaria o filtro; ele volta para o lugar dele e é trazido de novo
    if (c.unica) { renderUnica(it); return window.scrollTo(0, y); }
    const todas = pracasComp(c, it);
    const fim = c.ids.map(id => { const p = serieComp(c, it, id); return p.length ? p[p.length - 1].d : ''; }).sort().pop();
    const ini = somarDias(fim, -c.dias);
    const semanal = c.dias > 91;   // 1 ano: média semanal; 1 e 3 meses: cada cotação
    const series = c.ids.map(id => {
        const bruto = serieComp(c, it, id).filter(p => p.d >= ini);
        return { id, cor: corMercado(id), bruto, pts: semanal ? agregarComp(bruto, false) : bruto };
    }).filter(s => s.pts.length);
    // rótulo do dia no gráfico: "Semana de dd/mm/aaaa" na média semanal; data normal nos demais
    Graf.fmtCurta = null;
    Graf.fmtLonga = semanal ? (d => `Semana de ${dataBR(d)}`) : null;

    const detalhe = it.d.replace(/\bLonga Vida\b/g, 'LV');
    const sub = [UNIDADE[it.u], it.e !== 'kg' ? it.e : ''].filter(Boolean).join(' · ');
    const box = 'bg-mata-900 border border-mata-800 rounded-2xl p-4';
    const est = series.map(s => {
        const v = s.bruto.map(p => p.v), u = s.bruto[s.bruto.length - 1];
        return { id: s.id, cor: s.cor, md: v.reduce((a, b) => a + b, 0) / v.length, mn: Math.min(...v), mx: Math.max(...v), n: v.length, u };
    });
    const maisBarata = est.length > 1 ? est.reduce((a, b) => (b.md < a.md ? b : a)) : null;
    const per = COMP.PERIODOS.find(p => p.dias === c.dias) || COMP.PERIODOS[COMP.PERIODOS.length - 1];

    el('vista-detalhe').innerHTML = `
        <div class="flex items-center justify-between">
            <button data-act="voltar" class="text-slate-200 hover:text-white font-semibold py-2 pr-3 -ml-1"><i class="fa-solid fa-arrow-left mr-1.5"></i>Voltar</button>
        </div>

        <div>
            <p class="text-xs font-bold text-verde-claro uppercase tracking-wide"><i class="fa-solid fa-scale-balanced mr-1"></i>Comparação entre praças</p>
            <h2 class="text-2xl font-bold text-white leading-tight mt-1">${esc(it.p)}${detalhe ? ` <span class="font-semibold text-slate-300">${esc(detalhe)}</span>` : ''}</h2>
            <p class="text-sm text-slate-400 mt-1">${esc(sub)} · preço comum</p>
        </div>
        ${c.sim && c.ids.some(id => !c.sim.origens.includes(id)) ? `<div class="flex items-start gap-2 rounded-xl border border-ouro/40 bg-ouro/10 px-3 py-2.5 text-xs text-slate-200 leading-snug" role="note">
            <i class="fa-solid fa-circle-info text-ouro mt-0.5"></i>
            <div class="flex-1"><p><b>Produtos semelhantes.</b> ${c.sim.origens.filter(id => c.ids.includes(id)).map(sig).join(', ') || sig(c.sim.origem)}: o próprio item${c.sim.ref ? ` (R$ ${preco(c.sim.ref)} no último mês)` : ''}. Nas outras praças, o tipo de preço mais próximo; troque se preferir outro:</p>
            <div class="mt-1.5 space-y-1.5">${c.ids.filter(id => !c.sim.origens.includes(id)).map(id => `<label class="flex items-center gap-2"><b class="w-28 shrink-0 truncate">${sig(id)}</b>
                <select data-comp-tipo="${id}" class="flex-1 min-w-0 bg-mata-900 border border-mata-700 rounded-lg px-2 py-1.5 text-xs text-slate-100 focus:outline-none focus:ring-2 focus:ring-ouro">
                    ${c.sim.grupos[id].map(x => { const v = precoRecente(x, id); return `<option value="${esc(x.k)}"${x === c.sim.escolha[id] ? ' selected' : ''}>${esc(nomeTipo(x))}${v ? ` · R$ ${preco(v)}` : ''}</option>`; }).join('')}
                </select></label>`).join('')}</div></div>
        </div>` : ''}

        <div>
            <div id="comp-filtro-local" class="relative"></div>
            <p class="text-xs ${c.aviso ? 'text-rose-400 font-semibold' : 'text-slate-500'} mt-1.5 px-1">${c.aviso || `Marque no filtro as praças para incluir ou excluir (até ${COMP.MAX}). No gráfico: ${c.ids.map(sig).join(', ')}.`}</p>
            ${(() => {
                const sug = sugestoesComp(c, it);
                return sug.length ? `<div class="mt-2 px-1"><p class="text-xs text-slate-400 mb-1.5">Capitais mais próximas para comparar (toque para incluir):</p>
                    <div class="flex flex-wrap gap-1.5">${sug.map(id => `<button data-act="comp-add" data-arg="${id}" class="flex-none px-3 py-1.5 rounded-full text-xs font-semibold border border-mata-700 bg-mata-900 text-slate-200 hover:border-verde/60 whitespace-nowrap"><i class="fa-solid fa-plus mr-1 text-[10px]"></i>${esc(sig(id))}</button>`).join('')}</div></div>` : '';
            })()}
        </div>

        <div class="flex flex-wrap gap-1.5" role="group" aria-label="Período da comparação">
            ${COMP.PERIODOS.map(p => `<button data-act="comp-per" data-arg="${p.dias}" aria-pressed="${p === per}" class="flex-none px-3 py-1.5 rounded-full text-xs font-semibold border whitespace-nowrap transition-colors ${p === per ? 'bg-ouro text-mata-950 border-ouro' : 'bg-mata-900 text-slate-300 border-mata-700 hover:border-verde/60'}">${p.rot}</button>`).join('')}
            <button data-act="mais" class="flex-none px-2.5 py-1.5 rounded-full text-xs font-semibold botao-ouro whitespace-nowrap transition-colors"><i class="fa-solid fa-lock mr-1 text-[10px]"></i>Mais dados sob consulta</button>
        </div>

        <div class="${box}">
            ${series.length ? Graf.historico('multi', series.map(({ id, cor, pts }) => ({ id, cor, pts }))) : '<p class="text-sm text-slate-400">Sem cotações neste período.</p>'}
            <p class="text-xs text-slate-500 mt-1">${semanal ? 'Média semanal do preço comum' : 'Preço comum'} de cada praça. Passe o cursor ou deslize o dedo no gráfico para ver os valores.</p>
        </div>

        <div class="${box}">
            <h3 class="font-bold text-white mb-2">Resumo do período (${per.rot.toLowerCase()})</h3>
            <table class="w-full text-sm">
                <tr class="text-xs text-slate-400"><th class="text-left font-semibold pb-1">Praça</th><th class="text-right font-semibold">Média</th><th class="text-right font-semibold">Menor</th><th class="text-right font-semibold">Maior</th><th class="text-right font-semibold">Última</th></tr>
                ${est.map(e => `<tr class="border-t border-mata-800">
                    <td class="py-2 font-bold text-white whitespace-nowrap"><span class="inline-block w-2.5 h-2.5 rounded-full mr-1.5" style="background:${e.cor}"></span>${sig(e.id)}</td>
                    <td class="text-right font-bold text-white">${preco(e.md)}${maisBarata && maisBarata.id === e.id ? ' <i class="fa-solid fa-arrow-down text-verde-claro text-[10px]" title="Menor média"></i>' : ''}</td>
                    <td class="text-right text-slate-200">${preco(e.mn)}</td>
                    <td class="text-right text-slate-200">${preco(e.mx)}</td>
                    <td class="text-right text-slate-200 whitespace-nowrap">${preco(e.u.v)}<span class="block text-[10px] text-slate-500">${dataCurta(e.u.d)}</span></td></tr>`).join('')}
            </table>
            ${maisBarata ? `<p class="text-xs text-slate-400 mt-2"><i class="fa-solid fa-arrow-down text-verde-claro mr-1"></i>Menor preço médio no período: <b class="text-white">${esc(nomeCurto(mercadoPor(maisBarata.id)))}</b>${est.filter(e => e.id !== maisBarata.id).map(e => ` · ${sig(e.id)} ${e.md > maisBarata.md ? '+' : ''}${((e.md / maisBarata.md - 1) * 100).toFixed(0)}%`).join('')}</p>` : ''}
        </div>`;
    trazerFiltroLocal();
    atualizarBotaoMercados();
    window.scrollTo(0, y);
}
