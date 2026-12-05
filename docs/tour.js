// PREÇO À VI$TA — tour de boas-vindas (só na primeira visita, se a pessoa topar)
// Uma mãozinha animada percorre os controles de verdade da lista, passo a passo.
// Não muda a página: só desenha uma camada por cima. Depende de: util.js, app.js, voz.js
(() => {
    const K_TOUR = 'cc-tour';   // 'visto' | 'recusado'
    const calmo = matchMedia('(prefers-reduced-motion: reduce)').matches;

    const css = document.createElement('style');
    css.textContent = `
    #tour{position:fixed;inset:0;z-index:70;pointer-events:auto}
    #tour .t-luz{position:fixed;border-radius:14px;box-shadow:0 0 0 9999px rgba(2,10,6,.72);outline:3px solid #FFDF00;outline-offset:3px;
        transition:all .55s cubic-bezier(.4,0,.2,1);pointer-events:none}
    #tour .t-mao{position:fixed;width:44px;height:44px;margin:-6px 0 0 -14px;font-size:38px;color:#FFDF00;pointer-events:none;
        filter:drop-shadow(0 3px 4px rgba(0,0,0,.6));transition:left .8s cubic-bezier(.4,0,.2,1),top .8s cubic-bezier(.4,0,.2,1)}
    #tour .t-mao.toque{animation:t-toque .9s ease-in-out 2}
    #tour .t-onda{position:fixed;width:16px;height:16px;margin:-8px 0 0 -8px;border-radius:50%;border:3px solid #FFDF00;opacity:0;pointer-events:none}
    #tour .t-onda.vai{animation:t-onda .9s ease-out 2}
    @keyframes t-toque{0%,100%{transform:scale(1)}45%{transform:scale(.82) translateY(4px)}}
    @keyframes t-onda{0%{opacity:.9;transform:scale(.4)}100%{opacity:0;transform:scale(3.2)}}
    #tour .t-balao{position:fixed;left:50%;width:min(360px,calc(100vw - 24px));transform:translateX(-50%);background:#0a1f13;color:#f1f5f9;
        border:1px solid #1c4630;border-radius:18px;padding:16px 16px 12px;box-shadow:0 12px 30px rgba(0,0,0,.5);
        transition:top .55s cubic-bezier(.4,0,.2,1),opacity .3s;font:15px/1.45 system-ui,-apple-system,sans-serif}
    #tour .t-passo{font-size:12px;font-weight:700;color:#3BD777}
    #tour .t-tit{font-size:18px;font-weight:800;margin:2px 0 4px;color:#fff}
    #tour .t-txt{color:#cbd5e1}
    #tour .t-pontos{display:flex;gap:5px;margin:12px 0 10px}
    #tour .t-pontos i{width:7px;height:7px;border-radius:9px;background:#1c4630;transition:all .3s}
    #tour .t-pontos i.on{width:20px;background:#FFDF00}
    #tour .t-bts{display:flex;gap:8px;align-items:center}
    #tour button{font:inherit;border:0;border-radius:12px;cursor:pointer;min-height:44px}
    #tour .t-pular{background:none;color:#94a3b8;text-decoration:underline;padding:0 8px}
    #tour .t-voltar{background:#12301e;color:#e2e8f0;padding:0 14px;margin-left:auto;font-weight:700}
    #tour .t-prox{background:#FFDF00;color:#000;padding:0 18px;font-weight:800}
    #tour .t-voltar[hidden]{display:none}
    #tour .t-convite{position:fixed;inset:0;display:flex;align-items:center;justify-content:center;background:rgba(2,10,6,.72);padding:16px}
    #tour .t-convite > div{background:#0a1f13;border:1px solid #1c4630;border-radius:22px;padding:24px 20px 16px;max-width:360px;text-align:center;
        color:#f1f5f9;font:15px/1.5 system-ui,-apple-system,sans-serif;animation:t-sobe .45s ease-out}
    #tour .t-convite .t-prox{width:100%;margin-top:16px;font-size:16px}
    #tour .t-convite .t-pular{display:block;width:100%;margin-top:4px}
    @keyframes t-sobe{from{opacity:0;transform:translateY(24px) scale(.96)}to{opacity:1;transform:none}}
    @media (prefers-reduced-motion: reduce){#tour *{transition:none!important;animation:none!important}}`;
    document.head.appendChild(css);

    const vozOk = () => { const b = el('btn-voz'); return b && !b.classList.contains('hidden'); };
    const primeiroCard = () => document.querySelector('#grid-produtos > [data-act="abrir"]');

    // cada passo: alvo, texto e (opcional) uma demonstração animada
    const PASSOS = () => [
        { alvo: () => el('select-categoria'), tit: 'Escolha o tipo de produto',
          txt: 'Frutas, legumes, folhosas… A lista mostra só o tipo escolhido.' },
        { alvo: () => el('btn-mercado'), tit: 'Escolha a praça',
          txt: 'É a Ceasa onde o preço foi cotado. Você pode marcar várias praças para comparar.' },
        { alvo: () => el('input-busca'), tit: 'Ou procure pelo nome',
          txt: 'Digite o produto. Pode escrever com erro ou sem acento que o app entende.', demo: digitar },
        vozOk() && { alvo: () => el('btn-voz'), tit: 'Prefere falar?',
          txt: 'Toque no microfone e diga, por exemplo: “tomate e batata em Vitória”.' },
        { alvo: primeiroCard, tit: 'Leia o preço do dia',
          txt: 'Em verde, o preço mais recente. ▲ subiu e ▼ caiu em relação à cotação anterior. Toque no produto para ver o gráfico e o histórico.' },
        { alvo: () => primeiroCard() && primeiroCard().querySelector('[data-act="fav"]'), tit: 'Guarde seus favoritos',
          txt: 'Toque na estrela dos produtos que você compra sempre.' },
        { alvo: () => el('btn-fav-header'), tit: 'Seus favoritos num toque',
          txt: 'Aqui aparecem só os produtos com estrela, de todas as praças.' },
        typeof alternarTema === 'function' && el('btn-tema') && { alvo: () => el('btn-tema'), tit: 'Fundo claro ou escuro',
          txt: 'Toque aqui para trocar o fundo. O escuro descansa a vista de madrugada; o claro fica melhor no sol.', demo: piscarTema },
        { alvo: () => el('btn-conta'), tit: 'Entre com seu celular',
          txt: 'Assim seus favoritos ficam guardados. Pronto, agora é com você!' }
    ].filter(Boolean);

    // demonstração: digita "tomate" letra por letra e filtra a lista de verdade; desfaz ao sair do passo
    let buscaAntes = null, timers = [];
    function digitar() {
        const c = el('input-busca');
        buscaAntes = c.value;
        const palavra = 'tomate';
        c.value = '';
        [...palavra].forEach((_, i) => timers.push(setTimeout(() => { c.value = palavra.slice(0, i + 1); filtrarProdutos(); }, calmo ? 0 : 900 + i * 170)));
    }
    // demonstração: troca o fundo e volta, para a pessoa ver os dois (termina no tema que ela usava)
    let trocasTema = 0;
    function piscarTema() {
        const t = (ms) => timers.push(setTimeout(() => { alternarTema(); trocasTema++; }, calmo ? 0 : ms));
        t(1000);
        t(2800);
    }
    function desfazerDemo() {
        timers.forEach(clearTimeout); timers = [];
        if (trocasTema % 2) alternarTema();   // saiu no meio: volta ao tema de antes
        trocasTema = 0;
        if (buscaAntes !== null) { el('input-busca').value = buscaAntes; buscaAntes = null; filtrarProdutos(); }
    }

    let raiz = null, passos = [], n = 0;
    const H = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };

    function convidar() {
        raiz = H('div'); raiz.id = 'tour';
        raiz.innerHTML = `<div class="t-convite" role="dialog" aria-modal="true" aria-labelledby="t-c-tit"><div>
            <div style="font-size:44px;line-height:1" aria-hidden="true">👋</div>
            <p id="t-c-tit" class="t-tit" style="margin-top:10px">Primeira vez por aqui?</p>
            <p class="t-txt">Quer um tour rápido? Em menos de 1 minuto mostramos como consultar os preços.</p>
            <button class="t-prox" data-t="sim">Sim, me mostre</button>
            <button class="t-pular" data-t="nao">Agora não</button></div></div>`;
        document.body.appendChild(raiz);
        raiz.querySelector('[data-t="sim"]').focus();
        raiz.addEventListener('click', e => {
            const t = e.target.closest('[data-t]');
            if (!t) return;
            if (t.dataset.t === 'sim') iniciar(); else fechar('recusado');
        });
    }

    function iniciar() {
        passos = PASSOS().filter(p => p.alvo());
        if (!passos.length) return fechar('visto');
        if (raiz) raiz.remove();
        raiz = H('div'); raiz.id = 'tour';
        raiz.setAttribute('role', 'dialog'); raiz.setAttribute('aria-modal', 'true'); raiz.setAttribute('aria-label', 'Tour do app');
        raiz.append(H('div', 't-luz'), H('div', 't-onda'), H('i', 't-mao fa-solid fa-hand-pointer'));
        const b = H('div', 't-balao');
        b.innerHTML = `<div class="t-passo"></div><div class="t-tit"></div><div class="t-txt" aria-live="polite"></div>
            <div class="t-pontos">${passos.map(() => '<i></i>').join('')}</div>
            <div class="t-bts"><button class="t-pular" data-t="pular">Pular</button>
            <button class="t-voltar" data-t="voltar">Voltar</button><button class="t-prox" data-t="prox">Próximo</button></div>`;
        raiz.append(b);
        document.body.appendChild(raiz);
        const m = raiz.querySelector('.t-mao');
        m.style.left = '50%'; m.style.top = '110%';   // a mão entra por baixo
        raiz.addEventListener('click', e => {
            const t = e.target.closest('[data-t]');
            if (!t) return;
            if (t.dataset.t === 'pular') fechar('visto');
            else if (t.dataset.t === 'voltar') ir(n - 1);
            else if (n === passos.length - 1) fechar('visto');
            else ir(n + 1);
        });
        n = 0;
        window.scrollTo(0, 0);
        setTimeout(() => ir(0), 60);
    }

    function ir(i) {
        if (i < 0 || i >= passos.length) return;
        desfazerDemo();
        n = i;
        const p = passos[i], alvo = p.alvo();
        if (!alvo) return ir(i + 1);
        alvo.scrollIntoView({ block: 'center', behavior: calmo ? 'auto' : 'smooth' });
        const b = raiz.querySelector('.t-balao');
        b.querySelector('.t-passo').textContent = `Passo ${i + 1} de ${passos.length}`;
        b.querySelector('.t-tit').textContent = p.tit;
        b.querySelector('.t-txt').textContent = p.txt;
        b.querySelectorAll('.t-pontos i').forEach((d, k) => d.classList.toggle('on', k === i));
        b.querySelector('.t-voltar').hidden = i === 0;
        b.querySelector('.t-prox').textContent = i === passos.length - 1 ? 'Começar' : 'Próximo';
        setTimeout(() => { posicionar(true); if (p.demo) p.demo(); }, calmo ? 0 : 380);
        b.querySelector('.t-prox').focus({ preventScroll: true });
    }

    // luz sobre o alvo, mão até o centro dele (com toque) e balão acima ou abaixo, onde couber
    function posicionar(tocar) {
        if (!raiz || !passos.length) return;
        const alvo = passos[n].alvo();
        if (!alvo) return;
        const r = alvo.getBoundingClientRect(), pad = 6;
        Object.assign(raiz.querySelector('.t-luz').style, {
            left: r.left - pad + 'px', top: r.top - pad + 'px', width: r.width + pad * 2 + 'px', height: r.height + pad * 2 + 'px' });
        const cx = r.left + Math.min(r.width / 2, 60), cy = r.top + r.height / 2;
        const m = raiz.querySelector('.t-mao'), o = raiz.querySelector('.t-onda');
        m.style.left = cx + 'px'; m.style.top = cy + 'px';
        o.style.left = cx + 'px'; o.style.top = cy + 'px';
        if (tocar) setTimeout(() => {
            [m, o].forEach(e => { e.classList.remove('toque', 'vai'); void e.offsetWidth; });
            m.classList.add('toque'); o.classList.add('vai');
        }, calmo ? 0 : 800);
        const b = raiz.querySelector('.t-balao'), bh = b.offsetHeight, vh = innerHeight;
        const embaixo = r.bottom + 56 + bh < vh;
        b.style.top = (embaixo ? r.bottom + 52 : Math.max(12, r.top - bh - 20)) + 'px';
    }

    function fechar(estado) {
        desfazerDemo();
        gravarLS(K_TOUR, estado);
        if (raiz) raiz.remove();
        raiz = null;
    }

    addEventListener('resize', () => posicionar(false));
    addEventListener('scroll', () => posicionar(false), { passive: true });
    document.addEventListener('keydown', e => {
        if (!raiz || !passos.length || !raiz.querySelector('.t-balao')) return;
        if (e.key === 'ArrowRight') ir(n + 1);
        else if (e.key === 'ArrowLeft') ir(n - 1);
        else if (e.key === 'Escape') fechar('visto');
    });

    // para rever pelo menu de configurações
    window.abrirTour = () => { if (typeof fecharFolha === 'function') fecharFolha(); if (det) fecharDetalhe(); if (apenasFavoritos) toggleFiltroFavoritos(); iniciar(); };

    // primeira visita: espera os produtos aparecerem na lista e convida
    if (!lerLS(K_TOUR, null)) {
        let tentativas = 0;
        const t = setInterval(() => {
            if (++tentativas > 60) return clearInterval(t);
            const pronto = primeiroCard() && !det && el('folha').classList.contains('hidden');
            if (pronto) { clearInterval(t); setTimeout(convidar, 600); }
        }, 500);
    }
})();
