// PREÇO À VI$TA — busca por voz (reconhecimento de fala do próprio navegador, sem servidor)
// Fala livre ("tomate e batata em Vitória e São Paulo", "frutas em BH", "meus favoritos")
// vira filtros: produtos (busca com vírgula = "ou"), praças, tipo de produto e favoritos.
// Depende de: util.js, app.js (dados, aplicarMercados, renderizarGrid...)

const Reconhecedor = window.SpeechRecognition || window.webkitSpeechRecognition;

const UF_NOMES = {
    AC: ['acre'], AL: ['alagoas'], AM: ['amazonas'], AP: ['amapa'], BA: ['bahia'], CE: ['ceara'],
    DF: ['distrito federal'], ES: ['espirito santo'], GO: ['goias'], MA: ['maranhao'], MG: ['minas gerais', 'minas', 'bh', 'beaga'],
    MS: ['mato grosso do sul'], MT: ['mato grosso'], PA: [], PB: ['paraiba'], PE: ['pernambuco'], PI: ['piaui'],
    PR: ['parana'], RJ: ['rio de janeiro', 'rio'], RN: ['rio grande do norte'], RO: ['rondonia'], RR: ['roraima'],
    RS: ['rio grande do sul'], SC: ['santa catarina'], SE: ['sergipe'], SP: ['sao paulo'], TO: ['tocantins']
};
const GRUPOS_FALA = [
    ['frutas', ['fruta']], ['folhosas', ['folhosa', 'verdura', 'folha']], ['legumes', ['legume']],
    ['raizes', ['raiz', 'tuberculo']], ['temperos', ['tempero', 'erva']], ['ovos_graos', ['grao']],
    ['pescados', ['pescado', 'peixe']], ['carnes_laticinios', ['carne', 'laticinio', 'queijo']],
    ['flores', ['flor']]
];
const TODAS_PRACAS = ['todas as pracas', 'todos os locais', 'todas as cidades', 'todos os lugares', 'todas as ceasas'];

// palavra no singular (aproximado, já sem acento): tomates->tomate, limoes->limao, raizes->raiz, folhas->folha
function singular(w) {
    if (w.length < 4) return w;
    if (/oes$|aes$/.test(w)) return w.slice(0, -3) + 'ao';
    if (/ns$/.test(w)) return w.slice(0, -2) + 'm';
    if (/[rz]es$/.test(w)) return w.slice(0, -2);
    return w.endsWith('s') ? w.slice(0, -1) : w;
}
const tokens = (s) => norm(s).replace(/[^a-z0-9\s-]/g, ' ').split(/[\s-]+/).filter(Boolean);
const igual = (falada, alvo) => {
    const a = singular(falada), b = singular(alvo);
    if (a === b) return true;
    const tol = b.length < 5 ? 0 : b.length < 8 ? 1 : 2;
    return tol > 0 && distancia(a, b) <= tol;
};

// procura frases (listas de palavras) na fala; as mais longas primeiro e cada palavra falada só é usada uma vez
function acharFrases(fala, frases, usadas) {
    const achadas = [];
    frases.slice().sort((x, y) => y.ws.length - x.ws.length).forEach(f => {
        for (let i = 0; i + f.ws.length <= fala.length; i++) {
            if (f.ws.every((w, j) => !usadas.has(i + j) && igual(fala[i + j], w))) {
                f.ws.forEach((_, j) => usadas.add(i + j));
                achadas.push({ ...f, pos: i });
            }
        }
    });
    return achadas.sort((a, b) => a.pos - b.pos);
}

function interpretarFala(texto) {
    const fala = tokens(texto), usadas = new Set();
    const r = { produtos: [], mercados: [], grupo: null, favoritos: false, todas: false };

    if (TODAS_PRACAS.some(t => norm(texto).includes(t))) r.todas = true;
    if (fala.some(w => /^favorit/.test(w))) r.favoritos = true;

    // praças: cidade do nome, sigla e nome do estado
    const frasesMerc = [];
    dados.mercados.forEach(m => {
        const uf = ufDe(m), nomes = [cidade(m.id), ...(UF_NOMES[uf] || [])];
        if (uf) nomes.push(uf);
        (CAPITAIS[uf] || []).forEach(c => nomes.push(c));
        new Set(nomes.map(n => tokens(n).join(' '))).forEach(n => n && frasesMerc.push({ id: m.id, ws: n.split(' ') }));
    });
    // siglas de 2 letras só valem escritas como sigla (evita "es" de "pêssegos"…)
    acharFrases(fala, frasesMerc.filter(f => f.ws.join('').length > 2), usadas).forEach(f => r.mercados.push(f.id));
    fala.forEach((w, i) => {
        if (usadas.has(i) || w.length !== 2) return;
        const m = frasesMerc.find(f => f.ws.length === 1 && f.ws[0] === w && f.ws[0].length === 2 && texto.includes(w.toUpperCase()));
        if (m) { usadas.add(i); r.mercados.push(m.id); }
    });

    // produtos: nome completo ("batata doce") e nome geral ("banana" = todas as bananas)
    const nomes = new Set();
    dados.itens.forEach(i => i.p.split('/').forEach(p => {
        const ws = tokens(p);
        if (!ws.length) return;
        nomes.add(ws.join(' '));
        nomes.add(ws[0]);
    }));
    const frasesProd = [...nomes].filter(n => n.length > 2).map(n => ({ ws: n.split(' ') }));
    acharFrases(fala, frasesProd, usadas).forEach(f => {
        const t = f.ws.join(' ');
        if (!r.produtos.includes(t)) r.produtos.push(t);
    });

    // tipo de produto ("frutas", "verduras"…) só quando não citou produto
    if (!r.produtos.length) {
        const g = GRUPOS_FALA.find(([, ps]) => fala.some((w, i) => !usadas.has(i) && ps.some(p => igual(w, p))));
        if (g) r.grupo = g[0];
    }
    r.mercados = [...new Set(r.mercados)];
    return r;
}

// aplica o que foi entendido na lista; devolve o texto do "Entendi: …"
function aplicarFala(texto) {
    const r = interpretarFala(texto);
    const nada = !r.produtos.length && !r.mercados.length && !r.grupo && !r.favoritos && !r.todas;
    if (nada) return null;
    apenasFavoritos = r.favoritos;
    el('input-busca').value = r.produtos.join(', ');
    categoriaAtual = r.grupo || 'todos';
    el('select-categoria').value = categoriaAtual;
    const ids = r.todas ? dados.mercados.map(m => m.id) : r.mercados;
    if (ids.length && !apenasFavoritos) aplicarMercados(ids); else renderizarGrid();

    const partes = [];
    if (r.favoritos) partes.push('favoritos');
    if (r.produtos.length) partes.push(r.produtos.map(p => p.replace(/(^|\s)\S/g, c => c.toUpperCase())).join(', '));
    if (r.grupo) partes.push(el('select-categoria').selectedOptions[0].textContent.replace(/^\S+\s/, ''));
    if (ids.length && !r.favoritos) partes.push(r.todas ? 'todas as praças' : ids.map(cidade).join(', '));
    return partes.join(' · ');
}

// ---------- botão do microfone ----------
let ouvindo = null;
function mostrarVoz(html) {
    const b = el('info-voz');
    b.innerHTML = html || '';
    b.classList.toggle('hidden', !html);
}
function pararVoz() { if (ouvindo) ouvindo.abort(); }

function buscarPorVoz() {
    if (ouvindo) { ouvindo.stop(); return; }
    if (!dados) return;
    const rec = new Reconhecedor();
    rec.lang = 'pt-BR';
    rec.interimResults = true;
    rec.maxAlternatives = 3;
    const btn = el('btn-voz'), campo = el('input-busca'), antes = campo.value;
    let final = null, parcial = '';

    rec.onstart = () => {
        ouvindo = rec;
        btn.classList.add('ouvindo');
        btn.setAttribute('aria-pressed', 'true');
        campo.value = '';
        campo.placeholder = 'Fale: "tomate e batata em Vitória"…';
        mostrarVoz('<i class="fa-solid fa-microphone mr-1"></i> Ouvindo… fale os produtos e as praças.');
    };
    rec.onresult = (e) => {
        const res = e.results[e.results.length - 1];
        if (res.isFinal) {
            // entre as alternativas, fica a que mais reconhece produtos e praças
            const alts = Array.from(res).map(a => a.transcript);
            const nota = t => { const r = interpretarFala(t); return r.produtos.length * 2 + r.mercados.length + !!r.grupo + r.favoritos + r.todas; };
            final = alts.reduce((m, t) => (nota(t) > nota(m) ? t : m), alts[0]);
        } else {
            parcial = res[0].transcript;
            campo.value = parcial;
        }
    };
    rec.onerror = (e) => {
        if (e.error === 'not-allowed' || e.error === 'service-not-allowed')
            mostrarVoz('<i class="fa-solid fa-microphone-slash mr-1"></i> Permita o uso do microfone para buscar por voz.');
        else if (e.error === 'network')
            mostrarVoz('<i class="fa-solid fa-wifi mr-1"></i> A busca por voz precisa de internet.');
        else if (e.error === 'no-speech')
            mostrarVoz('Não ouvi nada. Toque no microfone e fale de novo.');
    };
    rec.onend = () => {
        ouvindo = null;
        btn.classList.remove('ouvindo');
        btn.setAttribute('aria-pressed', 'false');
        campo.placeholder = 'Buscar por produto (ex: Tomate, Batata...)';
        const texto = final || parcial;
        if (!texto) { campo.value = antes; if (el('info-voz').textContent.startsWith('Ouvindo')) mostrarVoz(''); renderizarGrid(); return; }
        const entendi = aplicarFala(texto);
        if (entendi) mostrarVoz(`<i class="fa-solid fa-microphone mr-1"></i> Entendi: <strong class="text-slate-200">${esc(entendi)}</strong>`);
        else {
            campo.value = antes;
            renderizarGrid();
            mostrarVoz(`Não reconheci produtos nem praças em “${esc(texto)}”. Tente de novo.`);
        }
    };
    try { rec.start(); } catch (e) { ouvindo = null; }
}

// só mostra o microfone onde o navegador reconhece fala
if (Reconhecedor) el('btn-voz').classList.remove('hidden');
