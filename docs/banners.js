// PREÇO À VI$TA — banners estáticos (venda direta) nas páginas de detalhe do produto,
// análise anualizada e comparação de praças.
//
// "Estático": o banner é escolhido ao abrir a página e não troca sozinho. Mudar período, zoom
// ou praça na mesma página mantém o mesmo banner.
//
// PARA ANUNCIAR: coloque a imagem em docs/banners/ (proporção 3,2:1, ex.: 960x300 px, JPG ou WebP
// até ~80 KB) e adicione um item em BANNERS. Sem nenhum banner válido para a página, aparece o
// "Anuncie aqui" (venda do espaço).
//
// Campos de cada banner:
//   img      caminho da imagem (obrigatório)
//   link     endereço aberto no toque (obrigatório)
//   alt      descrição da imagem (acessibilidade)
//   onde     páginas: 'detalhe', 'anual', 'comp' (vazio = todas)
//   tipos    só para estes clientes: 'produtor', 'revendedor', 'mercado', 'outro' (vazio = todos)
//   ate      último dia da campanha, AAAA-MM-DD (vazio = sem fim)
// Depende de: util.js, app.js, anual.js, comparar.js (carregados antes)
const BANNERS = [
    // { img: 'banners/exemplo.jpg', link: 'https://exemplo.com.br', alt: 'Adubo X: 10% de desconto',
    //   onde: ['detalhe', 'comp'], tipos: ['produtor'], ate: '2027-03-31' },
];
const ANUNCIE_AQUI = {
    titulo: 'Anuncie aqui',
    texto: 'Sua marca para produtores, revendedores e mercados.',
    link: 'mailto:precoavista@gmail.com?subject=' + encodeURIComponent('Anunciar no PREÇO À VI$TA')
};

(() => {
    const escolhidos = {};   // página aberta -> banner sorteado (fica o mesmo enquanto a página está aberta)

    function pagina() {
        if (!det) return null;
        return det.anual ? 'anual' : det.comp ? 'comp' : 'detalhe';
    }
    function tipoCliente() {
        const u = typeof Auth !== 'undefined' && Auth.usuario();
        return (u && u.tipo) || '';
    }
    function validos(onde) {
        const hoje = new Date().toISOString().slice(0, 10), tipo = tipoCliente();
        return BANNERS.filter(b => b && b.img && b.link
            && (!b.onde || !b.onde.length || b.onde.includes(onde))
            && (!b.tipos || !b.tipos.length || b.tipos.includes(tipo))
            && (!b.ate || b.ate >= hoje));
    }
    function escolher(onde) {
        const chave = `${onde}|${det.key}`;
        if (!(chave in escolhidos)) {
            const v = validos(onde);
            escolhidos[chave] = v.length ? v[Math.floor(Math.random() * v.length)] : null;
        }
        return escolhidos[chave];
    }

    function html(b) {
        const rotulo = '<p class="text-[10px] uppercase tracking-wider font-bold text-slate-500 mb-1">Publicidade</p>';
        if (b) {
            return `${rotulo}<a href="${esc(b.link)}" target="_blank" rel="noopener sponsored" class="block rounded-2xl overflow-hidden border border-mata-800 bg-mata-900">
                <img src="${esc(b.img)}" alt="${esc(b.alt || 'Publicidade')}" loading="lazy" decoding="async" class="w-full block object-cover" style="aspect-ratio:32/10">
            </a>`;
        }
        return `${rotulo}<a href="${esc(ANUNCIE_AQUI.link)}" class="flex items-center gap-3 rounded-2xl border border-dashed border-ouro/40 bg-mata-900 px-4 py-3 hover:bg-mata-800 transition-colors" style="aspect-ratio:32/10;max-height:120px">
            <i class="fa-solid fa-bullhorn text-ouro text-2xl"></i>
            <span><span class="block font-bold text-white">${esc(ANUNCIE_AQUI.titulo)}</span><span class="block text-sm text-slate-400">${esc(ANUNCIE_AQUI.texto)}</span></span>
        </a>`;
    }

    // põe o banner na página aberta: antes dos botões de análise (detalhe) ou no fim (análises)
    function inserir() {
        const v = el('vista-detalhe'), onde = pagina();
        if (!v || !onde) return;
        const velho = el('banner-estatico');
        if (velho) velho.remove();
        const div = document.createElement('div');
        div.id = 'banner-estatico';
        div.innerHTML = html(escolher(onde));
        const antes = onde === 'detalhe' && v.querySelector('a[data-act="anual"]');
        if (antes && antes.parentElement === v) v.insertBefore(div, antes); else v.appendChild(div);
    }

    // sair da página libera um novo sorteio na próxima vez que ela abrir
    function limpar() { for (const k of Object.keys(escolhidos)) delete escolhidos[k]; }

    const embrulhar = (nome, depois) => {
        const orig = window[nome];
        if (typeof orig !== 'function') return;
        window[nome] = function (...args) {
            const r = orig.apply(this, args);
            depois();
            return r;
        };
    };
    ['renderDetalhe', 'renderDetalheMulti', 'renderAnual', 'renderComparar'].forEach(n => embrulhar(n, inserir));
    ['abrirDetalhe', 'fecharDetalhe', 'fecharAnual', 'fecharComparar'].forEach(n => embrulhar(n, () => { limpar(); if (det) inserir(); }));
})();
