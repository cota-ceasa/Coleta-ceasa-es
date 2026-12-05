// PREÇO À VI$TA — anúncio do Google AdSense no rodapé, trocado só por AÇÃO do cliente.
//
// Regra do AdSense: é proibido recarregar o anúncio sozinho (por tempo). Pode trocar quando a pessoa
// faz algo que muda o conteúdo da tela: abrir/fechar um produto, trocar praça ou tipo, buscar,
// ligar favoritos. Aqui a troca só acontece se houve um toque/tecla do cliente nos últimos segundos
// e no máximo 1 vez a cada 30 s (evita anúncio que some antes de ser visto).
//
// PARA LIGAR: preencha CLIENTE (ca-pub-...) e SLOT com os dados do bloco de anúncio criado no AdSense.
// Vazio = continua o patrocinado fixo do rodapé. Se o Google não tiver anúncio para mostrar
// (status "unfilled"), o patrocinado fixo volta no lugar.
// Depende de: util.js, app.js (carregados antes)
(() => {
    const ADSENSE = {
        CLIENTE: '',   // ex.: 'ca-pub-1234567890123456'
        SLOT: '',      // ex.: '1234567890'  (bloco de display, tamanho fixo 320x50)
        TESTE: false   // true = anúncios de teste do Google (adtest), para conferir o layout sem contar impressão
    };
    const INTERVALO_MIN = 30000;    // ms entre trocas
    const JANELA_GESTO = 2500;      // a troca precisa vir até 2,5 s depois de um toque/tecla do cliente

    const rodape = el('rodape-patrocinio');
    if (!rodape || !ADSENSE.CLIENTE || !ADSENSE.SLOT) return;
    const fixo = rodape.innerHTML;   // patrocinado atual: reserva quando não houver anúncio

    // carrega a biblioteca do AdSense uma vez
    const s = document.createElement('script');
    s.async = true;
    s.crossOrigin = 'anonymous';
    s.src = `https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=${encodeURIComponent(ADSENSE.CLIENTE)}`;
    document.head.appendChild(s);

    // espaço com altura fixa: a tela não "pula" quando o anúncio chega
    rodape.classList.remove('py-2.5', 'px-4');
    rodape.classList.add('py-1', 'px-2');
    rodape.style.minHeight = '62px';

    let ultimo = 0, gesto = 0, timerBusca = null, timerVazio = null;
    ['pointerdown', 'keydown'].forEach(ev => document.addEventListener(ev, () => { gesto = Date.now(); }, { capture: true, passive: true }));

    function mostrar() {
        ultimo = Date.now();
        clearTimeout(timerVazio);
        rodape.innerHTML = `
            <div class="flex items-center justify-center gap-2">
                <span class="text-[9px] uppercase tracking-wider font-bold opacity-70 [writing-mode:vertical-rl] rotate-180">Publicidade</span>
                <ins class="adsbygoogle" style="display:inline-block;width:320px;height:50px"
                     data-ad-client="${esc(ADSENSE.CLIENTE)}" data-ad-slot="${esc(ADSENSE.SLOT)}"${ADSENSE.TESTE ? ' data-adtest="on"' : ''}></ins>
            </div>`;
        try { (window.adsbygoogle = window.adsbygoogle || []).push({}); } catch (e) { voltarFixo(); return; }
        // sem anúncio do Google (ou bloqueador): volta o patrocinado fixo
        timerVazio = setTimeout(() => {
            const ins = rodape.querySelector('ins.adsbygoogle');
            if (!ins || ins.dataset.adStatus === 'unfilled' || !ins.dataset.adsbygoogleStatus) voltarFixo();
        }, 4000);
    }
    function voltarFixo() {
        rodape.classList.add('py-2.5', 'px-4');
        rodape.innerHTML = fixo;
    }

    // troca só por ação do cliente, com a tela visível, fora do tour e respeitando o intervalo
    function trocar() {
        if (Date.now() - gesto > JANELA_GESTO) return;
        if (Date.now() - ultimo < INTERVALO_MIN) return;
        if (document.visibilityState !== 'visible' || document.getElementById('tour')) return;
        mostrar();
    }

    // ações do cliente que mudam o conteúdo da tela
    const embrulhar = (nome, depois) => {
        const orig = window[nome];
        if (typeof orig !== 'function') return;
        window[nome] = function (...args) {
            const r = orig.apply(this, args);
            depois();
            return r;
        };
    };
    ['abrirDetalhe', 'fecharDetalhe', 'aplicarMercados', 'filtrarCategoria', 'toggleFiltroFavoritos', 'limparFiltros']
        .forEach(n => embrulhar(n, trocar));
    // busca: troca quando a pessoa para de digitar (não a cada letra)
    embrulhar('filtrarProdutos', () => {
        clearTimeout(timerBusca);
        const g = gesto;
        timerBusca = setTimeout(() => { if (gesto === g) { gesto = Date.now(); trocar(); } }, 1500);
    });

    // primeiro anúncio quando a página abre (carregamento da página é permitido)
    if (document.readyState === 'complete') mostrar(); else addEventListener('load', mostrar, { once: true });
})();
