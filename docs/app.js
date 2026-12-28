// PREÇO À VI$TA — lista de cotações, cards, detalhe com histórico e configurações
// Depende de: util.js, grafico.js, auth.js (carregados antes)

const LS_ANON = 'cc-anon';  // preferências de quem não entrou (favoritos, mercado)

const UNIDADE = { kg: 'R$/kg', dz: 'R$/dúzia', un: 'R$/un' };
const PERIODOS = [
    { rot: '1 mês', dias: 30 },
    { rot: '3 meses', dias: 91 },
    { rot: '1 ano', dias: 365 }
];
const periodosDe = ids => PERIODOS.filter(p => !p.so || ids.every(id => id === p.so));
// cor de cada praça nos gráficos de comparação (boa leitura no fundo claro e no escuro)
const CORES = ['#22c55e', '#3b82f6', '#f97316', '#ec4899', '#a855f7', '#14b8a6', '#FFDF00', '#ef4444'];
const corMercado = id => CORES[Math.max(0, dados.mercados.findIndex(m => m.id === id)) % CORES.length];
const comEstado = n => n.replace(/\(([A-Z]{2})\)\s*$/, (t, uf) => `(${estado(uf)})`);   // 'Vitória (ES)' -> 'Vitória (Espírito Santo)'
const nomeCurto = m => comEstado(m.nome.replace(/^CEASA\s*-\s*/i, ''));
const cidade = id => nomeCurto(mercadoPor(id)).replace(/\s*\([^)]*\)\s*$/, '');   // 'Vitória (ES)' -> 'Vitória'
// nome da cidade na pastilha de preço (favoritos misturam praças)
const etiquetaCidade = (id, extra = '') => `<span class="flex items-start gap-1 text-[10px] font-bold text-slate-300 leading-tight min-w-0 ${extra}"><span class="w-2 h-2 rounded-full shrink-0 mt-px" style="background:${corMercado(id)}"></span><span>${esc(cidade(id))}</span></span>`;

let dados = null;               // { gerado_em, mercados, itens }
let favoritos = [];
let categoriaAtual = 'todos';
let mercadosSel = ['ES'];       // praças marcadas no filtro de local (uma ou mais)
let apenasFavoritos = false;
let periodoDias = 30;           // abre em 1 mês
let det = null;                 // { key, mercs } quando a tela de detalhe está aberta
let scrollLista = 0;

// ---------- preferências (por usuário, ou do aparelho se não houver login) ----------
function salvarPrefs() {
    const p = { favs: favoritos, mercados: mercadosSel, mercado: mercadosSel[0] };
    if (Auth.usuario()) Auth.gravarPrefs(p); else gravarLS(LS_ANON, p);
}
function carregarPrefs() {
    const p = Auth.usuario()
        ? (Auth.lerPrefs() || {})
        : lerLS(LS_ANON, { favs: lerLS('favs_ceasa_v2', []), mercado: lerLS('mercado_ceasa', 'ES') });
    favoritos = Array.isArray(p.favs) ? p.favs : [];
    const u = Auth.usuario(), semPraca = !(Array.isArray(p.mercados) && p.mercados.length) && !p.mercado;
    const perto = u && semPraca && typeof pracaDoTelefone === 'function' ? pracaDoTelefone(u.tel) : null;
    mercadosSel = perto ? [perto] : Array.isArray(p.mercados) && p.mercados.length ? p.mercados : [p.mercado || 'ES'];
    if (dados) {
        const chaves = new Set(dados.itens.map(i => i.k));
        // favoritos salvos antes da união dos produtos passam para a chave nova
        favoritos = [...new Set(favoritos.map(k => Unir.chaveAtual(dados, k, c => chaves.has(c))).filter(Boolean))];
        mercadosSel = dados.mercados.map(m => m.id).filter(id => mercadosSel.includes(id));   // ordem do site
        if (!mercadosSel.length) mercadosSel = [dados.mercados[0].id];
    }
}
// chamadas pelo auth.js
// cadastro novo: a primeira praça selecionada é a mais próxima do DDD do celular
function aoCriarUsuario(tel) {
    const perto = typeof pracaDoTelefone === 'function' ? pracaDoTelefone(tel) : null;
    if (perto) mercadosSel = [perto];
    return { favs: favoritos, mercados: mercadosSel, mercado: mercadosSel[0] };
}
function aoMudarUsuario() {
    carregarPrefs();
    apenasFavoritos = false;
    sincronizarUI();
    if (det) fecharDetalhe(true);
    renderizarGrid();
}

function sincronizarUI() {
    const u = Auth.usuario();
    const b = el('btn-conta');
    b.innerHTML = u
        ? `<span class="font-black text-base leading-none">${esc(u.nome.trim().charAt(0).toUpperCase() || '?')}</span>`
        : '<i class="fa-solid fa-user"></i>';
    b.title = u ? 'Minha conta' : 'Entrar';
    atualizarBotaoMercados();
}

// ---------- dados ----------
// A lista de localidades vem do dados.json: cada CEASA coletada aparece sozinha
// O filtro de local aceita várias praças (caixas de marcar) para comparar preços
// Ordem da lista: região (IBGE) > estado (alfabético) > capital primeiro > demais cidades (alfabético)
const REGIOES = [
    ['Norte', ['AC', 'AM', 'AP', 'PA', 'RO', 'RR', 'TO']],
    ['Nordeste', ['AL', 'BA', 'CE', 'MA', 'PB', 'PE', 'PI', 'RN', 'SE']],
    ['Centro-Oeste', ['DF', 'GO', 'MS', 'MT']],
    ['Sudeste', ['ES', 'MG', 'RJ', 'SP']],
    ['Sul', ['PR', 'RS', 'SC']]
];
// capital de cada UF (e nomes pelos quais a CEASA da capital aparece)
const CAPITAIS = {
    AC: ['Rio Branco'], AL: ['Maceió'], AM: ['Manaus'], AP: ['Macapá'], BA: ['Salvador'], CE: ['Fortaleza', 'Maracanaú'],
    DF: ['Brasília'], ES: ['Vitória'], GO: ['Goiânia'], MA: ['São Luís'], MG: ['Belo Horizonte', 'Grande BH'],
    MS: ['Campo Grande'], MT: ['Cuiabá'], PA: ['Belém'], PB: ['João Pessoa'], PE: ['Recife'], PI: ['Teresina'],
    PR: ['Curitiba'], RJ: ['Rio de Janeiro'], RN: ['Natal'], RO: ['Porto Velho'], RR: ['Boa Vista'],
    RS: ['Porto Alegre'], SC: ['Florianópolis', 'São José'], SE: ['Aracaju'], SP: ['São Paulo'], TO: ['Palmas']
};
const semAcento = t => (t || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const ufDe = m => m.uf || ((m.nome.match(/\(([A-Z]{2})\)\s*$/) || [])[1]) || '';
const ehCapital = m => (CAPITAIS[ufDe(m)] || []).some(c => semAcento(m.nome).includes(semAcento(c)));
// [{ regiao, estados: [{ uf, mercados: [m] }] }]; praças sem UF conhecida ficam em "Outros", no fim
function mercadosPorRegiao() {
    const porUf = {};
    dados.mercados.forEach(m => (porUf[ufDe(m)] = porUf[ufDe(m)] || []).push(m));
    const ordenar = ms => ms.slice().sort((a, b) => (ehCapital(b) - ehCapital(a)) || nomeCurto(a).localeCompare(nomeCurto(b), 'pt'));
    const usadas = new Set(), out = [];
    for (const [regiao, ufs] of REGIOES) {
        const estados = ufs.filter(uf => porUf[uf]).map(uf => (usadas.add(uf), { uf, mercados: ordenar(porUf[uf]) }));
        if (estados.length) out.push({ regiao, estados });
    }
    const resto = dados.mercados.filter(m => !usadas.has(ufDe(m)));
    if (resto.length) out.push({ regiao: 'Outros', estados: [{ uf: '', mercados: ordenar(resto) }] });
    return out;
}

function montarMercados() {
    const linha = m => {
        const nome = ufDe(m) ? nomeCurto(m).replace(/\s*\([^)]*\)\s*$/, '') : nomeCurto(m), p = periodicidade(m);
        return `<div>
            <label class="flex items-center gap-2.5 pl-5 pr-1 py-1 rounded-lg hover:bg-mata-800 cursor-pointer text-sm text-slate-200">
                <input type="checkbox" value="${esc(m.id)}" onchange="marcarMercado(this)" class="w-4 h-4 accent-[#FFDF00] shrink-0">
                <span class="w-2.5 h-2.5 rounded-full shrink-0" style="background:${corMercado(m.id)}"></span>
                <span class="truncate">${esc(nome)}</span>${p.rot !== 'diária' ? `<span class="text-[10px] font-semibold text-slate-400 shrink-0">${p.rot}</span>` : ''}${ehCapital(m) ? '<span class="ml-auto text-[10px] font-semibold text-ouro ico-campo uppercase shrink-0">capital</span>' : ''}
                <button type="button" onclick="notaPraca(event, '${esc(m.id)}')" aria-expanded="false" aria-controls="nota-${esc(m.id)}"
                    aria-label="Periodicidade dos preços de ${esc(nome)}" title="Periodicidade"
                    class="${ehCapital(m) ? '' : 'ml-auto'} w-8 h-8 shrink-0 flex items-center justify-center rounded-md text-slate-400 hover:text-ouro">
                    <i class="fa-regular fa-circle-question"></i></button>
            </label>
            <p id="nota-${esc(m.id)}" class="hidden ml-11 mr-3 mb-1.5 px-2.5 py-1.5 rounded-lg bg-mata-800 text-[11px] leading-snug text-slate-300">${p.txt}</p>
        </div>`;
    };
    // Cada estado mostra só a capital; as outras praças ficam atrás da setinha (expande/recolhe)
    const blocoEstado = e => {
        const caps = e.mercados.filter(ehCapital);
        const prim = caps.length ? caps : e.mercados.slice(0, 1);
        const resto = e.mercados.filter(m => !prim.includes(m));
        const chave = e.uf || 'outros';
        const aberto = UF_ABERTAS.has(chave);
        const seta = resto.length ? `<button type="button" id="btn-uf-${esc(chave)}" onclick="expandirUF(event, '${esc(chave)}')" aria-expanded="${aberto}"
                aria-label="${aberto ? 'Recolher' : 'Mostrar'} outras praças de ${esc(estado(e.uf) || 'Outros')}"
                class="ml-auto flex items-center gap-1 text-[11px] font-semibold text-slate-400 hover:text-ouro px-2 py-0.5 rounded-md">
                +${resto.length} <i class="fa-solid fa-chevron-down text-[10px] transition-transform ${aberto ? 'rotate-180' : ''}"></i></button>` : '';
        return `${e.uf ? `<div class="flex items-center px-3 pt-1"><p class="text-[11px] font-semibold text-slate-400">${esc(estado(e.uf))}</p>${seta}</div>` : (seta ? `<div class="flex px-3 pt-1">${seta}</div>` : '')}
            ${prim.map(linha).join('')}
            ${resto.length ? `<div id="uf-${esc(chave)}" class="${aberto ? '' : 'hidden'}">${resto.map(linha).join('')}</div>` : ''}`;
    };
    el('pop-mercados').innerHTML = `
        <div class="flex items-center justify-between gap-2 px-3 pt-2 pb-1">
            <p class="text-[11px] font-semibold text-slate-400 uppercase tracking-wide">Locais</p>
            <div class="flex gap-1.5">
                <button type="button" onclick="marcarTodosMercados(true)" class="text-[11px] font-semibold px-2 py-1 rounded-md bg-mata-800 hover:bg-mata-700 text-slate-200">Marcar todos</button>
                <button type="button" onclick="marcarTodosMercados(false)" class="text-[11px] font-semibold px-2 py-1 rounded-md bg-mata-800 hover:bg-mata-700 text-slate-200">Desmarcar todos</button>
            </div>
        </div>
        <p id="aviso-mercados" class="hidden px-3 pb-1 text-[11px] font-semibold text-rose-400">Marque pelo menos um local.</p>
        <div class="max-h-[60vh] overflow-y-auto">
        ${mercadosPorRegiao().map(r => `
            <p class="px-3 pt-2.5 pb-0.5 text-xs font-bold text-verde-claro uppercase tracking-wide">${esc(r.regiao)}</p>
            ${r.estados.map(blocoEstado).join('')}`).join('')}
        </div>
        <button onclick="fecharMercados()" class="w-full mt-1 bg-ouro text-mata-950 font-bold rounded-lg py-2 text-sm">Pronto</button>`;
}
// Periodicidade de cada praça, deduzida das datas dos boletins (serve para qualquer praça nova)
function periodicidade(m) {
    const ds = (m.datas || []).slice(-13), dia = iso => { const [a, b, c] = iso.split('-').map(Number); return Date.UTC(a, b - 1, c) / 864e5; };
    const gaps = ds.slice(1).map((d, i) => dia(d) - dia(ds[i])).sort((a, b) => a - b);
    const med = gaps.length ? gaps[Math.floor(gaps.length / 2)] : null;
    const h = new Date(), hoje = dia(`${h.getFullYear()}-${String(h.getMonth() + 1).padStart(2, '0')}-${String(h.getDate()).padStart(2, '0')}`);
    const ha = Math.round(hoje - dia(m.data));
    const ultimo = `Último boletim: ${dataBR(m.data, true)}${ha > 1 ? ` (há ${ha} dias)` : ha === 1 ? ' (ontem)' : ' (hoje)'}.`;
    if (med == null) return { rot: 'diária', txt: ultimo };
    if (med <= 3) return { rot: 'diária', txt: `Preços diários, nos dias de mercado (em geral, de segunda a sexta). ${ultimo}` };
    if (med <= 8) return { rot: 'semanal', txt: `Preços semanais: a praça publica um boletim por semana, não um por dia. ${ultimo}` };
    return { rot: 'irregular', txt: `Publicação irregular: em média um boletim a cada ${med} dias. ${ultimo}` };
}
function notaPraca(ev, id) {
    ev.preventDefault();
    ev.stopPropagation();
    const n = el('nota-' + id), b = ev.currentTarget;
    if (!n) return;
    const abrir = n.classList.contains('hidden');
    n.classList.toggle('hidden', !abrir);
    b.setAttribute('aria-expanded', abrir);
}
// estados com as praças do interior abertas no seletor de locais
const UF_ABERTAS = new Set();
function expandirUF(ev, uf) {
    ev.preventDefault();
    ev.stopPropagation();
    const abrir = !UF_ABERTAS.has(uf);
    abrir ? UF_ABERTAS.add(uf) : UF_ABERTAS.delete(uf);
    const div = el('uf-' + uf);
    if (div) div.classList.toggle('hidden', !abrir);
    const b = ev.currentTarget;
    b.setAttribute('aria-expanded', abrir);
    b.querySelector('i')?.classList.toggle('rotate-180', abrir);
}
function atualizarBotaoMercados() {
    const b = el('btn-mercado-rot');
    if (!b) return;
    const ms = dados ? mercadosSel.map(mercadoPor).filter(Boolean) : [];
    b.textContent = apenasFavoritos ? '📍 Todos os locais'
        : ms.length === 1 ? '📍 ' + nomeCurto(ms[0])
        : ms.length ? '📍 ' + (ms.length <= 3 ? ms.map(m => sig(m.id)).join(', ') : `${ms.length} locais`) : '📍 Local';
    el('pop-mercados').querySelectorAll('input').forEach(c => {
        c.checked = mercadosSel.includes(c.value);
        const grupo = c.closest('[id^="uf-"]');   // praça do interior marcada: deixa o estado aberto
        if (c.checked && grupo && grupo.classList.contains('hidden')) {
            grupo.classList.remove('hidden');
            UF_ABERTAS.add(grupo.id.slice(3));
            const b = el('btn-uf-' + grupo.id.slice(3));
            if (b) { b.setAttribute('aria-expanded', 'true'); b.querySelector('i')?.classList.add('rotate-180'); }
        }
    });
}
function abrirMercados(ev) {
    ev.stopPropagation();
    if (apenasFavoritos) return;
    atualizarBotaoMercados();
    el('pop-mercados').classList.toggle('hidden');
}
// "Desmarcar todos" deixa a lista vazia enquanto o quadro está aberto, para escolher do zero;
// se fechar sem marcar nenhum, volta a seleção anterior
let mercadosAntes = null;
function fecharMercados() {
    el('pop-mercados').classList.add('hidden');
    if (!mercadosSel.length) aplicarMercados(mercadosAntes && mercadosAntes.length ? mercadosAntes : [dados.mercados[0].id]);
    mercadosAntes = null;
}
function aplicarMercados(ids) {
    mercadosSel = dados.mercados.map(m => m.id).filter(x => ids.includes(x));
    const aviso = el('aviso-mercados');
    if (aviso) aviso.classList.toggle('hidden', mercadosSel.length > 0);
    if (!mercadosSel.length) { el('pop-mercados').querySelectorAll('input').forEach(c => { c.checked = false; }); return; }
    salvarPrefs();
    atualizarBotaoMercados();
    renderizarGrid();
    if (det && det.comp && typeof sincronizarComp === 'function') sincronizarComp();   // filtro usado na comparação
}
function marcarTodosMercados(marcar) {
    if (!marcar && mercadosSel.length) mercadosAntes = mercadosSel.slice();
    aplicarMercados(marcar ? dados.mercados.map(m => m.id) : []);
}
function marcarMercado(cx) {
    const id = cx.value;
    if (!cx.checked && mercadosSel.length === 1 && mercadosSel[0] === id) mercadosAntes = mercadosSel.slice();
    aplicarMercados(cx.checked ? [...mercadosSel, id] : mercadosSel.filter(x => x !== id));
}
document.addEventListener('click', (e) => {
    const p = el('pop-mercados');
    if (p && !p.classList.contains('hidden') && !p.contains(e.target)) fecharMercados();
});

const mercadoPor = (id) => dados.mercados.find(m => m.id === id);
const itemPorChave = (k) => {
    const achar = c => dados.itens.find(i => i.k === c);
    return achar(k) || achar(Unir.chaveAtual(dados, k, c => !!achar(c)));   // link antigo
};

const memo = new Map();
function serie(it, mid) {   // [{d, v}] só com os dias em que o item foi cotado
    const chave = it.k + '#' + mid;
    if (memo.has(chave)) return memo.get(chave);
    const datas = mercadoPor(mid).datas, pts = [];
    it.m[mid].h.forEach((v, i) => { if (v != null) pts.push({ d: datas[i], v }); });
    memo.set(chave, pts);
    return pts;
}
// Frescor do dado: o app não pode deixar um preço antigo parecer o de hoje.
//  velho      = a última cotação do item não está entre os 3 últimos boletins do mercado (lista esmaecida)
//  muitoVelho = mais de 30 dias antes do boletim mais recente (some da lista; só na busca ou nos favoritos)
const DIAS_LISTA = 30;
function frescor(it, mid) {
    const m = mercadoPor(mid), dt = it.m[mid].dt || m.data;
    return { dt, velho: !m.datas.slice(-3).includes(dt), muitoVelho: dt < somarDias(m.data, -DIAS_LISTA) };
}

function variacao(it, mid) {   // variação em relação à cotação anterior
    const pts = serie(it, mid), n = pts.length;
    const l = it.m[mid].com, a = n > 1 ? pts[n - 2].v : null;
    return { l, a, c: a ? (l - a) / a * 100 : null, pts };
}
async function carregarDados() {
    try {
        // indo para uma análise ou voltando dela: usa a cópia já guardada no aparelho (sem esperar a rede)
        const navegando = /[?&]v=(anual|comp)/.test(location.search) || (history.state && history.state.det);
        let resp = null;
        if (navegando && 'caches' in window) {
            try { resp = await caches.match('dados.json', { ignoreSearch: true }); } catch (e) { resp = null; }
        }
        if (!resp) resp = await fetch('dados.json', { cache: 'no-cache' });
        if (!resp.ok) throw new Error(resp.status);
        dados = Unir.aplicar(await resp.json());   // junta produtos repetidos (unir.js)
        montarMercados();
        carregarPrefs();
        salvarPrefs();
        sincronizarUI();
        renderizarGrid();
        restaurarNavegacao();
    } catch (e) {
        console.error('Falha ao carregar dados.json', e);
        mostrarVazio('<i class="fa-solid fa-triangle-exclamation text-2xl text-ouro mb-3"></i>' +
            '<p class="font-semibold text-slate-200">Não foi possível carregar as cotações.</p>' +
            '<p class="text-sm mt-1">Verifique sua conexão e tente novamente.</p>' +
            '<button onclick="location.reload()" class="mt-4 bg-ouro text-mata-950 font-semibold px-4 py-2 rounded-xl text-sm">Tentar de novo</button>');
        el('info-boletim').textContent = 'Cotações indisponíveis';
    }
}

function mostrarVazio(html) {
    el('grid-produtos').innerHTML = '';
    const v = el('estado-vazio');
    v.innerHTML = html;
    v.classList.remove('hidden');
}

// ---------- lista ----------
// Busca tolerante (digitada ou por voz): ignora acentos e aceita pequenos erros de digitação ("tomte" acha "tomate")
// palavras que existem no catálogo: buscadas sem tolerância ("abacate" não traz "abacaxi")
let catalogo = { de: null, txt: '' };
const noCatalogo = (w) => {
    if (catalogo.de !== dados) catalogo = { de: dados, txt: dados.itens.map(i => norm(i.p + ' ' + i.d + ' ' + Unir.textoOriginal(i))).join(' | ') };
    return catalogo.txt.includes(w);
};
function casaBusca(it, busca) {
    if (!busca) return true;
    const alvo = norm(it.p + ' ' + it.d + ' ' + it.d.replace(/\bLonga Vida\b/g, 'LV') + ' ' + Unir.textoOriginal(it));   // aceita também a abreviação mostrada no card
    const palavras = alvo.split(/[\s\-\/]+/);
    // vírgula separa alternativas ("tomate, batata" = tomate ou batata); dentro de cada uma valem todas as palavras
    return busca.split(',').map(s => s.trim()).filter(Boolean).some(g => g.split(' ').filter(Boolean).every(w => {
        if (alvo.includes(w)) return true;
        if (noCatalogo(w)) return false;
        const tol = w.length < 4 ? 0 : w.length < 7 ? 1 : 2;
        return tol > 0 && palavras.some(t => distancia(w, t) <= tol || (t.length > w.length && distancia(w, t.slice(0, w.length)) <= tol));
    }));
}

function renderizarGrid() {
    if (!dados) return;
    const grid = el('grid-produtos');
    const busca = norm(el('input-busca').value.trim());
    // nos favoritos valem todas as praças, sem filtro de grupo ou local (só a busca por texto)
    const ms = apenasFavoritos ? dados.mercados.map(m => m.id) : mercadosSel;

    const filtrados = dados.itens.filter(i => {
        if (apenasFavoritos) return favoritos.includes(i.k) && casaBusca(i, busca);
        const em = ms.filter(id => i.m[id]);
        if (!em.length) return false;
        if (categoriaAtual !== 'todos' && i.g !== categoriaAtual) return false;
        // dado velho demais (na busca, só some a 2ª, 3ª... que hoje não existe mais em nenhuma praça marcada)
        if ((!busca || i.n > 1) && !favoritos.includes(i.k) && em.every(id => frescor(i, id).muitoVelho)) return false;
        return casaBusca(i, busca);
    });

    const merc = ms.map(mercadoPor);
    // várias praças (ou favoritos): sem a lista de datas por praça, cada card já mostra a data quando é antiga
    el('info-boletim').innerHTML = merc.length === 1
        ? `<i class="fa-regular fa-calendar mr-1 text-ouro ico-campo"></i>Cotação mais recente: <strong class="text-slate-200">${dataBR(merc[0].data, true)}</strong>`
        : '';
    el('filtros-lista').classList.toggle('hidden', apenasFavoritos);   // grupo e local não valem nos favoritos
    atualizarBotaoMercados();
    el('info-contagem').textContent = `${filtrados.length} ${filtrados.length === 1 ? 'produto' : 'produtos'}`;
    el('fav-count-badge').textContent = favoritos.length;
    const btnFav = el('btn-fav-header');
    btnFav.setAttribute('aria-pressed', apenasFavoritos);
    btnFav.classList.toggle('bg-ouro', apenasFavoritos);
    btnFav.classList.toggle('text-mata-950', apenasFavoritos);
    btnFav.classList.toggle('text-ouro', !apenasFavoritos);
    el('ico-fav-header').setAttribute('fill', apenasFavoritos ? 'currentColor' : 'none');
    el('chip-fav').classList.toggle('hidden', !apenasFavoritos);
    el('chip-fav').classList.toggle('inline-flex', apenasFavoritos);

    grid.innerHTML = '';
    if (!filtrados.length) {
        mostrarVazio(apenasFavoritos && !favoritos.length
            ? '<i class="fa-regular fa-star text-2xl text-ouro mb-3"></i><p class="font-semibold text-slate-200">Você ainda não tem favoritos.</p><p class="text-sm mt-1">Toque na estrela de um produto para acompanhá-lo aqui.</p>'
            : '<i class="fa-solid fa-magnifying-glass text-2xl mb-3"></i><p class="font-semibold text-slate-200">Nenhum produto encontrado.</p><p class="text-sm mt-1">Tente outro termo ou tipo de produto.</p>');
        return;
    }
    el('estado-vazio').classList.add('hidden');

    const frag = document.createDocumentFragment();
    // várias praças (marcadas ou nos favoritos): cada pastilha de preço diz a cidade
    const comLocal = apenasFavoritos || ms.length > 1;
    filtrados.forEach(i => frag.appendChild(criarCard(i, ms.filter(id => i.m[id]), comLocal)));
    grid.appendChild(frag);
}

const ESTRELA = (cheia, tam = 'w-6 h-6') => `<svg viewBox="0 0 24 24" class="${tam}" fill="${cheia ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path class="contorno-estrela" d="M12 2.5l2.9 6.1 6.6.9-4.8 4.6 1.2 6.6L12 17.5l-5.9 3.2 1.2-6.6L2.5 9.5l6.6-.9z" fill="none" stroke="#9A7D00" stroke-width="3.8" clip-path="url(#fora-estrela)"/><path d="M12 2.5l2.9 6.1 6.6.9-4.8 4.6 1.2 6.6L12 17.5l-5.9 3.2 1.2-6.6L2.5 9.5l6.6-.9z"/></svg>`;

// Mais de uma praça: um bloco de preço por praça, para comparar
function criarCardMulti(item, ids, comLocal) {
    const isFav = favoritos.includes(item.k);
    const detalhe = item.d.replace(/\bLonga Vida\b/g, 'LV');
    const apoio = [UNIDADE[item.u], item.e !== 'kg' ? esc(item.e) : ''].filter(Boolean).join(' · ');
    const blocos = ids.map(id => {
        const c = item.m[id], m = mercadoPor(id), fr = frescor(item, id), { c: vp } = variacao(item, id);
        const data = c.dt && c.dt !== m.data ? `<span class="text-ouro text-[10px] font-bold ml-1"><i class="fa-regular fa-clock"></i> ${dataCurta(c.dt)}</span>` : '';
        return `<div class="bg-mata-950 border border-mata-800 rounded-lg px-2 py-1.5 min-w-0 ${fr.velho ? 'opacity-60' : ''}">
            ${comLocal
                ? etiquetaCidade(id) + (data ? `<span class="block -ml-1 leading-tight">${data}</span>` : '')
                : `<span class="text-[11px] font-bold text-slate-300 flex items-center gap-1 whitespace-nowrap min-w-0"><span class="w-2 h-2 rounded-full shrink-0" style="background:${corMercado(id)}"></span><span class="truncate">${esc(sig(id))}</span>${data}</span>`}
            <span class="block text-[15px] font-bold whitespace-nowrap leading-tight mt-0.5 ${fr.velho ? 'text-slate-500' : 'text-verde-claro'}">R$ ${preco(c.com)}</span>${varMini(vp)}
        </div>`;
    }).join('');
    const card = document.createElement('div');
    card.dataset.act = 'abrir';
    card.dataset.arg = item.k;
    card.tabIndex = 0;
    card.setAttribute('role', 'button');
    card.setAttribute('aria-label', `Ver histórico de ${item.p} ${item.d}`);
    card.className = 'bg-mata-900 border border-mata-800 rounded-xl pl-1.5 pr-3 py-2 flex items-start gap-2 hover:border-verde/60 transition-colors cursor-pointer focus:outline-none focus:ring-2 focus:ring-ouro';
    card.innerHTML = `
        <button data-act="fav" data-arg="${esc(item.k)}" aria-pressed="${isFav}" aria-label="${isFav ? 'Remover dos favoritos' : 'Adicionar aos favoritos'}" class="${isFav ? 'text-ouro' : 'text-ouro/70 hover:text-ouro'} transition-colors p-2 shrink-0">${ESTRELA(isFav, 'w-5 h-5')}</button>
        <div class="min-w-0 flex-1 pt-1">
            <h3 class="font-bold text-white text-[15px] leading-tight">${esc(item.p)}${detalhe ? ` <span class="font-semibold text-slate-300">${esc(detalhe)}</span>` : ''}</h3>
            <p class="text-[11px] text-slate-400 mt-0.5 leading-snug">${apoio}</p>
            <div class="grid grid-cols-3 gap-1.5 mt-2">${blocos}</div>
        </div>`;
    return card;
}
// variação compacta (texto colorido, sem fundo) para os blocos por praça
function varMini(c) {
    if (c == null || !isFinite(c)) return '';
    const k = c > 0.05 ? 'up' : c < -0.05 ? 'dn' : 'fl';
    const cls = { up: 'text-verde-claro', dn: 'text-rose-400', fl: 'text-slate-400' }[k];
    return `<span class="block text-[10px] font-bold leading-tight ${cls}">${k === 'up' ? '▲ +' : k === 'dn' ? '▼ −' : '■ '}${Math.abs(c).toFixed(1).replace('.', ',')}%</span>`;
}

function criarCard(item, ids, comLocal) {
    if (ids.length > 1) return criarCardMulti(item, ids, comLocal);
    const mid = ids[0], mercado = mercadoPor(mid);
    const c = item.m[mid];
    const { c: varPct, pts } = variacao(item, mid);
    const isFav = favoritos.includes(item.k);
    const detalhe = item.d.replace(/\bLonga Vida\b/g, 'LV');   // abreviação para caber na linha
    const sit = c.s;
    const fr = frescor(item, mid), velho = fr.velho;
    const tom = velho ? 'text-slate-500' : sit === 'firme' ? 'text-verde-claro' : sit === 'fraco' ? 'text-rose-400' : 'text-slate-400';
    // linha de apoio: unidade · embalagem · situação do mercado · (cotação antiga)
    const apoio = [
        UNIDADE[item.u],
        item.e !== 'kg' ? esc(item.e) : '',
        sit ? `<span class="${tom} font-semibold">${esc(sit)}</span>` : '',
        c.dt && c.dt !== mercado.data
            ? `<span class="${velho ? 'text-ouro font-extrabold' : 'text-ouro/90'}"><i class="fa-regular fa-clock"></i> ${c.dt.slice(0, 4) === mercado.data.slice(0, 4) ? dataCurta(c.dt) : dataBR(c.dt)}</span>` : ''
    ].filter(Boolean).join(' · ');

    const card = document.createElement('div');
    card.dataset.act = 'abrir';
    card.dataset.arg = item.k;
    card.tabIndex = 0;
    card.setAttribute('role', 'button');
    card.setAttribute('aria-label', `Ver histórico de ${item.p} ${item.d}`);
    card.className = 'bg-mata-900 border border-mata-800 rounded-xl pl-1.5 pr-3 py-2 flex items-center gap-2 hover:border-verde/60 transition-colors cursor-pointer focus:outline-none focus:ring-2 focus:ring-ouro';
    card.innerHTML = `
        <button data-act="fav" data-arg="${esc(item.k)}" aria-pressed="${isFav}" aria-label="${isFav ? 'Remover dos favoritos' : 'Adicionar aos favoritos'}" class="${isFav ? 'text-ouro' : 'text-ouro/70 hover:text-ouro'} transition-colors p-2 shrink-0">${ESTRELA(isFav, 'w-5 h-5')}</button>
        <div class="min-w-0 flex-1">
            <h3 class="font-bold ${velho ? 'text-slate-400' : 'text-white'} text-[15px] leading-tight">${esc(item.p)}${detalhe ? ` <span class="font-semibold ${velho ? 'text-slate-500' : 'text-slate-300'}">${esc(detalhe)}</span>` : ''}</h3>
            <p class="text-[11px] ${velho ? 'text-slate-500' : 'text-slate-400'} mt-0.5 leading-snug">${apoio}</p>
        </div>
        ${Graf.mini(pts.slice(-22).map(p => p.v), velho)}
        <div class="text-right shrink-0 min-w-[78px]">
            ${comLocal ? etiquetaCidade(mid, 'justify-end mb-1') : ''}
            <div class="text-lg font-bold ${velho ? 'text-slate-500' : 'text-verde-claro'} leading-none">R$ ${preco(c.com)}</div>
            <div class="mt-1 ${velho ? 'opacity-50' : ''}">${chipVar(varPct)}</div>
        </div>`;
    return card;
}

// ---------- detalhe (histórico no tempo) ----------
function mostrarVista(qual) {
    el('vista-lista').classList.toggle('hidden', qual !== 'lista');
    el('vista-detalhe').classList.toggle('hidden', qual !== 'detalhe');
}

function abrirDetalhe(key) {
    const it = itemPorChave(key);
    if (!it) return;
    // abre com as mesmas praças mostradas no card (nos favoritos: todas as que têm o produto)
    const todas = dados.mercados.map(m => m.id).filter(id => it.m[id]);
    let mercs = apenasFavoritos ? todas : mercadosSel.filter(id => it.m[id]);
    if (!mercs.length) mercs = todas.slice(0, 1);
    scrollLista = window.scrollY;
    Graf.zoomH = null;
    det = { key, mercs };
    history.pushState({ det: key }, '');
    mostrarVista('detalhe');
    renderDetalhe();
    window.scrollTo(0, 0);
}
function fecharDetalhe(semScroll) {
    det = null;
    mostrarVista('lista');
    if (!semScroll) { renderizarGrid(); window.scrollTo(0, scrollLista); }
}
function voltar() {
    if (det && det.pagina) return voltarDaAnalise();
    if (history.state && history.state.det) history.back(); else fecharDetalhe();
}

// ---------- análises em página própria (anual e comparação entre praças) ----------
// Abrem por link de verdade (?v=anual&k=... / ?v=comp&k=...): é uma troca de página, o momento em que o
// AdSense pode mostrar a vinheta (anúncio de tela inteira). O estado da lista e do detalhe vai no
// sessionStorage e volta ao carregar, tanto na página da análise quanto ao voltar para o detalhe.
const K_NAV = 'cc-nav';
function linkAnalise(tipo) { return `?v=${tipo}&k=${encodeURIComponent(det.key)}`; }
function guardarNavegacao() {
    try {
        sessionStorage.setItem(K_NAV, JSON.stringify({
            key: det.key, mercs: det.mercs, cat: categoriaAtual, busca: el('input-busca').value,
            fav: apenasFavoritos, per: periodoDias, scroll: scrollLista, ms: mercadosSel
        }));
    } catch (e) { /* sem sessionStorage: a análise abre com o padrão */ }
}
function lerNavegacao() {
    try { return JSON.parse(sessionStorage.getItem(K_NAV) || 'null'); } catch (e) { return null; }
}
function voltarDaAnalise() {
    // veio do próprio app: volta para a página anterior (o detalhe); link aberto direto: fica nesta página
    let doApp = false;
    try { doApp = new URL(document.referrer).pathname === location.pathname && history.length > 1; } catch (e) { /* sem referrer */ }
    if (doApp) { history.back(); return; }
    det.pagina = false;
    history.replaceState({ det: det.key }, '', location.pathname);
    if (det.anual) fecharAnual(); else if (det.comp) fecharComparar();
}
// chamada depois de carregar os dados: abre a análise pedida no endereço ou refaz o detalhe ao voltar
function restaurarNavegacao() {
    const q = new URLSearchParams(location.search), v = q.get('v'), k = q.get('k');
    const nav = lerNavegacao();
    const chave = (v === 'anual' || v === 'comp') && k ? k : (history.state && history.state.det) || null;
    const it = chave && itemPorChave(chave);
    if (!it) return;
    const daqui = nav && nav.key === chave ? nav : null;
    if (daqui) {
        categoriaAtual = daqui.cat || 'todos';
        el('select-categoria').value = categoriaAtual;
        el('input-busca').value = daqui.busca || '';
        apenasFavoritos = !!daqui.fav;
        periodoDias = daqui.per || periodoDias;
        scrollLista = daqui.scroll || 0;
        renderizarGrid();
    }
    const todas = dados.mercados.map(m => m.id).filter(id => it.m[id]);
    let mercs = (daqui && daqui.mercs || mercadosSel).filter(id => it.m[id]);
    if (!mercs.length) mercs = todas.slice(0, 1);
    Graf.zoomH = null;
    det = { key: chave, mercs };
    mostrarVista('detalhe');
    if (v === 'anual' || v === 'comp') {
        det.pagina = true;
        if (!history.state || !history.state.det) history.replaceState({ det: chave }, '');
        if (v === 'anual') { ANUAL.zoom = null; det.anual = { mid: det.mercs[0] }; renderAnual(); }
        else {
            det.comp = montarComp(it, (PERIODOS.find(p => p.dias === periodoDias) || PERIODOS[0]).dias);
            renderComparar();
        }
    } else {
        renderDetalhe();
    }
    window.scrollTo(0, 0);
}
window.addEventListener('popstate', () => {
    if (!det) return;
    if (det.anual) fecharAnual(); else if (det.comp) fecharComparar(); else fecharDetalhe();   // análise/comparação -> volta ao detalhe
});

// Botões de praça do detalhe: marcar/desmarcar para incluir no gráfico de comparação
function botoesPracas(it) {
    // produto de uma praça só: o cabeçalho já diz qual é, o botão sobraria
    if (dados.mercados.filter(x => it.m[x.id]).length < 2) return '';
    return `<div class="flex flex-wrap gap-1.5 bg-mata-900 border border-mata-800 rounded-2xl p-1.5" role="group" aria-label="Praças no gráfico">
        ${dados.mercados.filter(x => it.m[x.id]).map(x => {
            const on = det.mercs.includes(x.id);
            return `<button data-act="merc" data-arg="${x.id}" aria-pressed="${on}" title="${esc(comEstado(x.nome))}" class="flex-1 basis-[22%] py-2.5 rounded-xl text-sm font-semibold transition-colors flex items-center justify-center gap-1.5 ${on ? 'bg-ouro text-mata-950' : 'text-slate-300 hover:bg-mata-800'}"><span class="w-2.5 h-2.5 rounded-full" style="background:${corMercado(x.id)}"></span>${sig(x.id)}</button>`;
        }).join('')}
    </div>
    ${Object.keys(it.m).length > 1 ? '<p class="text-xs text-slate-500 -mt-2 px-1">Toque nas praças para comparar no gráfico.</p>' : ''}`;
}
function botoesPeriodo(pers, per) {
    return `<div class="flex flex-wrap gap-1.5" role="group" aria-label="Período do gráfico">
            ${pers.map(p => `<button data-act="per" data-arg="${p.dias}" aria-pressed="${p === per}" class="flex-none px-2.5 py-1.5 rounded-full text-xs font-semibold border whitespace-nowrap transition-colors ${p === per ? 'bg-ouro text-mata-950 border-ouro' : 'bg-mata-900 text-slate-300 border-mata-700 hover:border-verde/60'}">${p.rot}</button>`).join('')}
            <button data-act="mais" class="flex-none px-2.5 py-1.5 rounded-full text-xs font-semibold botao-ouro whitespace-nowrap transition-colors"><i class="fa-solid fa-lock mr-1 text-[10px]"></i>Mais dados sob consulta</button>
        </div>`;
}

function renderDetalhe() {
    if (typeof devolverFiltroLocal === 'function') devolverFiltroLocal();
    if (det.comp) return renderComparar();   // zoom do gráfico na comparação redesenha por aqui
    Graf.fmtCurta = Graf.fmtLonga = null;
    if (det.mercs.length > 1) return renderDetalheMulti();
    const y = window.scrollY;
    const it = itemPorChave(det.key), mid = det.mercs[0], m = it.m[mid], merc = mercadoPor(mid);
    const { a, c, pts } = variacao(it, mid);
    const pers = periodosDe([mid]);
    const per = pers.find(p => p.dias === periodoDias) || pers[0];
    const ultimo = pts[pts.length - 1].d;
    let w = per.dias ? pts.filter(p => p.d >= somarDias(ultimo, -per.dias)) : pts;
    if (w.length < 2) w = pts.slice(-2);
    const vals = w.map(p => p.v);
    const mn = Math.min(...vals), mx = Math.max(...vals), md = vals.reduce((s, v) => s + v, 0) / vals.length;
    const fav = favoritos.includes(it.k);
    const detalhe = it.d.replace(/\bLonga Vida\b/g, 'LV');
    const sub = [comEstado(merc.nome), it.e !== 'kg' ? it.e : ''].filter(Boolean).join(' · ');
    const box = 'bg-mata-900 border border-mata-800 rounded-2xl p-4';
    const fr = frescor(it, mid);

    el('vista-detalhe').innerHTML = `
        <div class="flex items-center justify-between">
            <button data-act="voltar" class="text-slate-200 hover:text-white font-semibold py-2 pr-3 -ml-1"><i class="fa-solid fa-arrow-left mr-1.5"></i>Voltar</button>
            <button data-act="fav" data-arg="${esc(it.k)}" aria-pressed="${fav}" aria-label="${fav ? 'Remover dos favoritos' : 'Adicionar aos favoritos'}" class="${fav ? 'text-ouro' : 'text-ouro/70 hover:text-ouro'} p-1">${ESTRELA(fav)}</button>
        </div>

        <div>
            <h2 class="text-2xl font-bold text-white leading-tight">${esc(it.p)}${detalhe ? ` <span class="font-semibold text-slate-300">${esc(detalhe)}</span>` : ''}</h2>
            <p class="text-sm text-slate-400 mt-1">${esc(sub)}</p>
            ${m.o ? `<p class="text-xs text-slate-500 mt-0.5">No boletim: ${esc(m.o)}</p>` : ''}
            <p class="text-xs text-slate-500 mt-0.5">Cotação de ${dataBR(merc.data, true)}${m.dt ? ` · última cotação deste item: ${dataBR(m.dt)}` : ''}${periodicidade(merc).rot !== 'diária' ? ` · <b class="text-ouro">boletim ${periodicidade(merc).rot}</b>` : ''}</p>
        </div>

        ${botoesPracas(it)}

        <div>
            <div class="flex items-baseline gap-2"><span class="text-5xl font-bold text-verde-claro leading-none">${R$(m.com)}</span><span class="text-slate-400">${UNIDADE[it.u].replace('R$', '')}</span></div>
            ${it.u === 'kg' && m.com >= 20 ? `<p class="text-sm text-slate-400 mt-1">${R$(m.com / 10)} por 100 g</p>` : ''}
            <div class="mt-2 flex items-center gap-2 flex-wrap">${chipVar(c)}${a ? `<span class="text-sm text-slate-400">cotação anterior ${R$(a)}</span>` : ''}</div>
            ${fr.velho ? `<div class="mt-3 bg-ouro/10 text-ouro border border-ouro/30 rounded-xl px-3 py-2.5 text-sm"><i class="fa-solid fa-clock-rotate-left mr-1.5"></i><b>Dado antigo:</b> a última cotação deste item é de ${dataBR(fr.dt, true)}. Pode não refletir o preço de hoje.</div>` : ''}
            ${c != null && Math.abs(c) > 50 ? '<div class="mt-3 bg-ouro/10 text-ouro border border-ouro/30 rounded-xl px-3 py-2.5 text-sm"><i class="fa-solid fa-triangle-exclamation mr-1.5"></i>Variação muito acima do normal. Confira este preço antes de decidir.</div>' : ''}
        </div>

        ${botoesPeriodo(pers, per)}

        <div class="${box}">
            ${Graf.historico('um', w)}
            <p class="text-xs text-slate-500 mt-1">Passe o cursor ou deslize o dedo no gráfico para ver cada dia. Linha amarela tracejada: preço mais recente.</p>
        </div>

        <div class="${box}">
            <table class="w-full text-[15px]">
                <tr><td class="py-2.5 text-slate-300">Menor preço comum (${per.rot.toLowerCase()})</td><td class="text-right font-bold text-white">${R$(mn)}</td></tr>
                <tr class="border-t border-mata-800"><td class="py-2.5 text-slate-300">Maior preço comum (${per.rot.toLowerCase()})</td><td class="text-right font-bold text-white">${R$(mx)}</td></tr>
                <tr class="border-t border-mata-800"><td class="py-2.5 text-slate-300">Média (${per.rot.toLowerCase()})</td><td class="text-right font-bold text-white">${R$(md)}</td></tr>
                <tr class="border-t border-mata-800"><td class="py-2.5 text-slate-300">Mín. – Máx. do dia</td><td class="text-right font-bold text-white">${preco(m.min)} – ${preco(m.max)}</td></tr>
            </table>
        </div>
        <a data-act="anual" href="${linkAnalise('anual')}" class="w-full bg-ouro hover:brightness-95 text-black font-bold rounded-2xl py-3.5 flex items-center justify-center gap-2 shadow-sm transition"><i class="fa-solid fa-chart-line"></i>Análise anualizada e previsão de preços</a>
        <a data-act="comp" href="${linkAnalise('comp')}" class="w-full bg-mata-900 border border-mata-700 hover:bg-mata-800 text-white font-bold rounded-2xl py-3.5 flex items-center justify-center gap-2 transition-colors"><i class="fa-solid fa-scale-balanced text-verde-claro"></i>Comparar praças no histórico</a>`;
    window.scrollTo(0, y);
}

// Detalhe comparando várias praças: preço atual de cada uma, gráfico com uma linha por praça e tabela
function renderDetalheMulti() {
    const y = window.scrollY;
    const it = itemPorChave(det.key), ids = det.mercs;
    const pers = periodosDe(ids);
    const per = pers.find(p => p.dias === periodoDias) || pers[0];
    const fim = ids.map(id => { const p = serie(it, id); return p[p.length - 1].d; }).sort().pop();
    const ini = somarDias(fim, -per.dias);
    const series = ids.map(id => {
        const pts = serie(it, id);
        let w = pts.filter(p => p.d >= ini);
        if (!w.length) w = pts.slice(-1);
        return { id, cor: corMercado(id), pts: w };
    });
    const fav = favoritos.includes(it.k);
    const detalhe = it.d.replace(/\bLonga Vida\b/g, 'LV');
    const sub = [UNIDADE[it.u], it.e !== 'kg' ? it.e : ''].filter(Boolean).join(' · ');
    const box = 'bg-mata-900 border border-mata-800 rounded-2xl p-4';
    const est = series.map(s => {
        const v = s.pts.map(p => p.v);
        return { mn: Math.min(...v), mx: Math.max(...v), md: v.reduce((a, b) => a + b, 0) / v.length };
    });
    const cab = ids.map(id => `<th class="text-right pb-2 font-bold text-slate-300 text-sm"><span class="inline-flex items-center gap-1"><span class="w-2 h-2 rounded-full" style="background:${corMercado(id)}"></span>${sig(id)}</span></th>`).join('');
    const linha = (rot, f, first) => `<tr class="${first ? '' : 'border-t border-mata-800'}"><td class="py-2.5 text-slate-300 pr-2">${rot}</td>${ids.map((id, k) => `<td class="text-right font-bold text-white whitespace-nowrap pl-2">${f(id, k)}</td>`).join('')}</tr>`;
    const r = per.rot.toLowerCase();

    el('vista-detalhe').innerHTML = `
        <div class="flex items-center justify-between">
            <button data-act="voltar" class="text-slate-200 hover:text-white font-semibold py-2 pr-3 -ml-1"><i class="fa-solid fa-arrow-left mr-1.5"></i>Voltar</button>
            <button data-act="fav" data-arg="${esc(it.k)}" aria-pressed="${fav}" aria-label="${fav ? 'Remover dos favoritos' : 'Adicionar aos favoritos'}" class="${fav ? 'text-ouro' : 'text-ouro/70 hover:text-ouro'} p-1">${ESTRELA(fav)}</button>
        </div>

        <div>
            <h2 class="text-2xl font-bold text-white leading-tight">${esc(it.p)}${detalhe ? ` <span class="font-semibold text-slate-300">${esc(detalhe)}</span>` : ''}</h2>
            <p class="text-sm text-slate-400 mt-1">${esc(sub)} · comparando ${ids.length} praças</p>
        </div>

        ${botoesPracas(it)}

        <div class="grid grid-cols-2 gap-2">
            ${ids.map(id => {
                const m = it.m[id], merc = mercadoPor(id), { c } = variacao(it, id), fr = frescor(it, id);
                return `<div class="${box} !p-3 ${fr.velho ? 'opacity-70' : ''}">
                    <p class="text-xs font-semibold text-slate-400 flex items-center gap-1.5 truncate"><span class="w-2.5 h-2.5 rounded-full shrink-0" style="background:${corMercado(id)}"></span>${esc(nomeCurto(merc))}</p>
                    ${m.o ? `<p class="text-[11px] text-slate-500 truncate">${esc(m.o)}</p>` : ''}
                    <p class="text-2xl font-bold text-verde-claro leading-tight mt-1">${R$(m.com)}</p>
                    <div class="mt-1 flex items-center gap-1.5 flex-wrap">${chipVar(c)}<span class="text-[11px] ${fr.velho ? 'text-ouro font-bold' : 'text-slate-500'}">${dataCurta(fr.dt)}</span></div>
                </div>`;
            }).join('')}
        </div>

        ${botoesPeriodo(pers, per)}

        <div class="${box}">
            ${Graf.historico('multi', series)}
            <p class="text-xs text-slate-500 mt-1">Passe o cursor ou deslize o dedo no gráfico para ver o preço de cada praça no dia.</p>
        </div>

        <div class="${box} overflow-x-auto">
            <table class="w-full text-[15px]">
                <tr><th></th>${cab}</tr>
                ${linha(`Menor (${r})`, (id, k) => preco(est[k].mn), true)}
                ${linha(`Maior (${r})`, (id, k) => preco(est[k].mx))}
                ${linha(`Média (${r})`, (id, k) => preco(est[k].md))}
                ${linha('Mín. – Máx. do dia', id => `${preco(it.m[id].min)}–${preco(it.m[id].max)}`)}
            </table>
        </div>
        <a data-act="anual" href="${linkAnalise('anual')}" class="w-full bg-ouro hover:brightness-95 text-black font-bold rounded-2xl py-3.5 flex items-center justify-center gap-2 shadow-sm transition"><i class="fa-solid fa-chart-line"></i>Análise anualizada e previsão de preços</a>
        <a data-act="comp" href="${linkAnalise('comp')}" class="w-full bg-mata-900 border border-mata-700 hover:bg-mata-800 text-white font-bold rounded-2xl py-3.5 flex items-center justify-center gap-2 transition-colors"><i class="fa-solid fa-scale-balanced text-verde-claro"></i>Comparar praças no histórico</a>`;
    window.scrollTo(0, y);
}

// ---------- ações ----------
function toggleFavorito(chave) {
    favoritos = favoritos.includes(chave) ? favoritos.filter(k => k !== chave) : [...favoritos, chave];
    salvarPrefs();
    if (det) (det.anual ? renderAnual : renderDetalhe)(); else { const y = window.scrollY; renderizarGrid(); window.scrollTo(0, y); }
}
function toggleFiltroFavoritos() {
    fecharMercados();
    if (det) fecharDetalhe(true);
    apenasFavoritos = !apenasFavoritos;
    renderizarGrid();
}
// Chip "Só favoritos ✕": limpa o filtro de favoritos e também a busca e o tipo de produto
function limparFiltros() {
    apenasFavoritos = false;
    categoriaAtual = 'todos';
    el('select-categoria').value = 'todos';
    el('input-busca').value = '';
    if (typeof mostrarVoz === 'function') mostrarVoz('');
    renderizarGrid();
}
// logo do topo: volta para a lista completa, sem busca nem filtros (as praças escolhidas continuam)
function irParaInicio(ev) {
    if (!dados) return;            // ainda sem dados: o link recarrega a página
    ev.preventDefault();
    fecharFolha();
    fecharMercados();
    if (det) {
        if (typeof devolverFiltroLocal === 'function') devolverFiltroLocal();
        Graf.zoomH = Graf.fmtCurta = Graf.fmtLonga = null;
        fecharDetalhe(true);
    }
    history.replaceState(null, '', location.pathname);
    limparFiltros();
    window.scrollTo(0, 0);
}
function filtrarCategoria(cat) { categoriaAtual = cat; renderizarGrid(); }
// detalhe: inclui/retira uma praça do gráfico (sempre fica pelo menos uma)
function alternarPracaDetalhe(id) {
    const on = det.mercs.includes(id);
    if (on && det.mercs.length === 1) return;
    const novo = on ? det.mercs.filter(x => x !== id) : [...det.mercs, id];
    det.mercs = dados.mercados.map(m => m.id).filter(x => novo.includes(x));
    renderDetalhe();
}
function filtrarProdutos() { if (typeof mostrarVoz === 'function') mostrarVoz(''); renderizarGrid(); }

// ---------- conta e configurações ----------
function abrirModalAuth(aba) {
    if (Auth.usuario()) abrirConfiguracoes(); else Auth.abrir(aba === 'new' ? 'new' : 'in');
}

function abrirConfiguracoes() {
    const u = Auth.usuario();
    const BT = 'w-full font-bold rounded-xl py-3.5 text-base';
    abrirFolha(`
        <div class="flex items-center justify-between px-4 h-14 border-b border-mata-800 bg-mata-900 sticky top-0">
            <span class="font-bold text-white">Configurações</span>
            <button onclick="fecharFolha()" aria-label="Fechar" class="text-slate-400 hover:text-white p-2"><i class="fa-solid fa-xmark text-lg"></i></button>
        </div>
        <div class="px-5 py-6 space-y-5">
            <div class="bg-mata-900 border border-mata-800 rounded-2xl p-4">
                ${u ? `<p class="text-slate-400 text-sm">Conectado como</p>
                       <p class="text-xl font-bold text-white mt-0.5">${esc(u.nome)}</p>
                       <p class="text-sm text-slate-400">${esc(u.id)}</p>
                       <button class="${BT} mt-4 border border-rose-400/40 text-rose-300 hover:bg-rose-500/10" onclick="Auth.sair()">Sair</button>
                       <button class="w-full text-rose-300/80 hover:text-rose-300 underline py-3 text-sm" onclick="Auth.excluir()">Excluir minha conta</button>`
                     : `<p class="text-slate-200 font-semibold">Você não está conectado</p>
                       <p class="text-sm text-slate-400 mt-1 mb-4">Entre para guardar seus favoritos e preferências${Auth.nuvem ? ' em qualquer aparelho' : ' neste aparelho'}.</p>
                       <button class="${BT} bg-ouro text-mata-950 hover:bg-ouro-escuro" onclick="Auth.abrir('in')">Entrar</button>
                       <button class="w-full text-slate-300 underline py-3 text-sm" onclick="Auth.abrir('new')">Criar um acesso novo</button>`}
            </div>

            ${u && Auth.aparelhos ? `<button class="w-full bg-mata-900 border border-mata-800 hover:bg-mata-800 rounded-2xl p-4 text-left flex items-center gap-3" onclick="Auth.aparelhos()">
                <i class="fa-solid fa-mobile-screen text-ouro text-xl"></i>
                <span><span class="block font-semibold text-white">Aparelhos conectados</span><span class="block text-sm text-slate-400">Sua conta vale em até 3 aparelhos. Veja e remova.</span></span>
            </button>` : ''}
            <button class="w-full bg-mata-900 border border-mata-800 hover:bg-mata-800 rounded-2xl p-4 text-left flex items-center gap-3" onclick="abrirTour()">
                <i class="fa-solid fa-hand-pointer text-ouro text-xl"></i>
                <span><span class="block font-semibold text-white">Ver o tour do app</span><span class="block text-sm text-slate-400">Passo a passo de como consultar os preços.</span></span>
            </button>

            <p class="text-xs text-slate-500">Dados: boletins diários do CEASA, atualizados em ${dados ? dataBR(dados.gerado_em.slice(0, 10)) : '—'}. ${Auth.nuvem ? 'Os acessos e favoritos ficam salvos na sua conta.' : 'Os acessos e favoritos ficam salvos só neste aparelho.'}</p>
        </div>`);
}

// ---------- eventos ----------
document.addEventListener('click', (e) => {
    const a = e.target.closest('[data-act]');
    if (!a) return;
    const arg = a.dataset.arg;
    switch (a.dataset.act) {
        case 'fav': toggleFavorito(arg); break;
        case 'abrir': abrirDetalhe(arg); break;
        case 'voltar': voltar(); break;
        case 'merc': Graf.zoomH = null; alternarPracaDetalhe(arg); break;
        case 'anual': case 'comp': guardarNavegacao(); return;   // link de verdade: o navegador abre a página da análise
        case 'comp-merc': alternarPracaComp(arg); break;
        case 'comp-per': periodoComp(arg); break;
        case 'comp-sim': compararSemelhantes(); break;
        case 'comp-add': incluirSugestaoComp(arg); break;
        case 'anual-merc': det.anual.mid = arg; ANUAL.zoom = null; renderAnual(); break;
        case 'anual-ano': alternarAnoAnual(arg); break;
        case 'mais': abrirFolha(`
            <div class="p-6 pt-16 text-center">
                <div class="bg-mata-900 border border-ouro/40 rounded-2xl p-6">
                    <i class="fa-solid fa-chart-line text-ouro text-3xl mb-3"></i>
                    <h3 class="text-xl font-bold text-white mb-2">Mais dados sob consulta</h3>
                    <p class="text-slate-300 leading-relaxed">Para mais dados e análises, entre em contato pelo email <a href="mailto:precoavista@gmail.com" class="botao-ouro font-semibold break-all">precoavista@gmail.com</a></p>
                    <button onclick="fecharFolha()" class="mt-5 w-full bg-ouro text-mata-950 font-bold py-3 rounded-xl">Fechar</button>
                </div>
            </div>`); break;
        case 'per': periodoDias = +arg; Graf.zoomH = null; renderDetalhe(); break;
    }
});
document.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && e.target.dataset && e.target.dataset.act === 'abrir') abrirDetalhe(e.target.dataset.arg);
});

// ---------- inicialização ----------
if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('sw.js').catch(err => console.warn('SW não registrado', err));
}
Auth.restaurar();
carregarPrefs();
sincronizarUI();
carregarDados();
