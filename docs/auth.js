// Login: cadastro, entrada e recuperação de acesso.
// Com firebase-config.js preenchido, usa o Firebase (celular + senha; Firestore) e os acessos
// valem em qualquer aparelho. Sem ele, usa o modo local antigo (localStorage, só neste aparelho).

// SHA-256 em JavaScript puro. O navegador só oferece crypto.subtle em páginas seguras
// (https ou localhost); em http pela rede local (ex.: celular) usamos esta versão.
function sha256js(texto) {
    const rr = (v, a) => (v >>> a) | (v << (32 - a));
    const by = Array.from(new TextEncoder().encode(texto));
    const bits = by.length * 8;
    by.push(0x80);
    while (by.length % 64 !== 56) by.push(0);
    for (const w of [Math.floor(bits / 4294967296), bits >>> 0]) for (let s = 24; s >= 0; s -= 8) by.push((w >>> s) & 255);
    const K = [], H = [];
    for (let c = 2; K.length < 64; c++) {
        let primo = true;
        for (let d = 2; d * d <= c; d++) if (c % d === 0) { primo = false; break; }
        if (!primo) continue;
        if (H.length < 8) H.push((Math.sqrt(c) % 1) * 4294967296 | 0);
        K.push((Math.cbrt(c) % 1) * 4294967296 | 0);
    }
    for (let i = 0; i < by.length; i += 64) {
        const w = new Array(64);
        for (let t = 0; t < 16; t++) w[t] = (by[i + 4 * t] << 24) | (by[i + 4 * t + 1] << 16) | (by[i + 4 * t + 2] << 8) | by[i + 4 * t + 3];
        for (let t = 16; t < 64; t++) {
            const s0 = rr(w[t - 15], 7) ^ rr(w[t - 15], 18) ^ (w[t - 15] >>> 3);
            const s1 = rr(w[t - 2], 17) ^ rr(w[t - 2], 19) ^ (w[t - 2] >>> 10);
            w[t] = (w[t - 16] + s0 + w[t - 7] + s1) | 0;
        }
        let [a, b, c, d, e, f, g, h] = H;
        for (let t = 0; t < 64; t++) {
            const S1 = rr(e, 6) ^ rr(e, 11) ^ rr(e, 25), ch = (e & f) ^ (~e & g);
            const t1 = (h + S1 + ch + K[t] + w[t]) | 0;
            const S0 = rr(a, 2) ^ rr(a, 13) ^ rr(a, 22), mj = (a & b) ^ (a & c) ^ (b & c);
            const t2 = (S0 + mj) | 0;
            h = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b; b = a; a = (t1 + t2) | 0;
        }
        [a, b, c, d, e, f, g, h].forEach((v, k) => { H[k] = (H[k] + v) | 0; });
    }
    return H.map(v => (v >>> 0).toString(16).padStart(8, '0')).join('');
}

async function hashSenha(sal, senha) {
    const txt = sal + senha;
    if (window.crypto && crypto.subtle) {
        const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(txt));
        return Array.from(new Uint8Array(buf)).map(x => x.toString(16).padStart(2, '0')).join('');
    }
    return sha256js(txt);
}

// Telas de exclusão de conta (usadas pelo login local e pelo da nuvem)
function telaExcluir(erro, ocupado) {
    const INPUT = 'w-full bg-mata-950 border border-mata-700 rounded-xl px-4 py-3 text-lg text-slate-100 focus:outline-none focus:ring-2 focus:ring-rose-400 mb-4';
    return `<div class="flex items-center justify-between px-4 h-14 border-b border-mata-800 bg-mata-900 sticky top-0">
                <span class="font-bold text-white">Excluir minha conta</span>
                <button onclick="fecharFolha()" aria-label="Fechar" class="text-slate-400 hover:text-white p-2"><i class="fa-solid fa-xmark text-lg"></i></button>
            </div>
            <div class="px-5 py-6">
                <p class="text-slate-200 text-base">Isto apaga <b>de vez</b> o seu cadastro: nome, celular, favoritos e preferências.
                   Não dá para desfazer. Os preços do app continuam disponíveis sem entrar.</p>
                ${erro ? `<div role="alert" class="bg-rose-500/15 text-rose-300 rounded-xl px-3 py-2.5 text-base mt-4">${esc(erro)}</div>` : ''}
                <label class="block text-base text-slate-300 mt-5 mb-1.5" for="xpw">Para confirmar, digite a sua senha</label>
                <input id="xpw" type="password" class="${INPUT}" autocomplete="current-password" onkeydown="if(event.key==='Enter')Auth.excluirConfirmar()">
                <button class="w-full bg-rose-600 hover:bg-rose-500 text-white font-bold rounded-xl py-4 text-lg disabled:opacity-60" onclick="Auth.excluirConfirmar()"${ocupado ? ' disabled' : ''}>
                    ${ocupado ? '<i class="fa-solid fa-spinner fa-spin mr-2"></i>Excluindo…' : 'Excluir minha conta'}</button>
                <button class="w-full text-slate-300 underline py-3 text-base" onclick="abrirConfiguracoes()">Cancelar</button>
            </div>`;
}
function telaExcluida() {
    return `<div class="flex items-center justify-between px-4 h-14 border-b border-mata-800 bg-mata-900 sticky top-0">
                <span class="font-bold text-white">Conta excluída</span>
                <button onclick="fecharFolha()" aria-label="Fechar" class="text-slate-400 hover:text-white p-2"><i class="fa-solid fa-xmark text-lg"></i></button>
            </div>
            <div class="px-5 py-6"><p class="text-slate-200 text-base">Pronto: o seu cadastro foi apagado. Você pode continuar usando o app sem entrar,
                ou criar um acesso novo quando quiser.</p>
                <button class="w-full bg-ouro text-mata-950 font-bold rounded-xl py-4 text-lg mt-5" onclick="fecharFolha()">Fechar</button></div>`;
}

// "Você é:" no cadastro (obrigatório). Guardado como tipo ('produtor' | 'revendedor' | 'mercado' | 'outro')
// e, em "Outro profissional", tipoOutro com o texto digitado.
const TIPOS_CLIENTE = [['produtor', 'Produtor Rural'], ['revendedor', 'Revendedor'], ['mercado', 'Dono de Mercado'], ['outro', 'Outro profissional']];
function campoTipoCliente(f, cls) {
    const op = TIPOS_CLIENTE.map(([v, t]) => `<label class="flex items-center gap-3 bg-mata-950 border border-mata-700 rounded-xl px-4 py-3 cursor-pointer has-[:checked]:border-ouro has-[:checked]:bg-mata-900">
            <input type="radio" name="tc" value="${v}" class="accent-amber-400 w-5 h-5"${f.tipo === v ? ' checked' : ''}
                   onchange="document.getElementById('tco-box').hidden = this.value !== 'outro'; if (this.value === 'outro') document.getElementById('tco').focus()">
            <span class="text-slate-100 ${cls.txt}">${t}</span></label>`).join('');
    return `<fieldset class="mb-4"><legend class="${cls.label}">Você é:</legend><div class="grid gap-2">${op}</div>
            <div id="tco-box" class="mt-2"${f.tipo === 'outro' ? '' : ' hidden'}>
                <label class="sr-only" for="tco">Qual profissão?</label>
                <input id="tco" class="${cls.input}" style="margin-bottom:0" maxlength="60" placeholder="Qual? Ex.: nutricionista, cozinheiro" value="${esc(f.tipoOutro || '')}">
            </div></fieldset>`;
}
// lê a escolha do formulário para f; devolve a mensagem de erro ou ''
function lerTipoCliente(f) {
    const r = document.querySelector('input[name="tc"]:checked');
    f.tipo = r ? r.value : '';
    f.tipoOutro = el('tco') ? el('tco').value.trim() : '';
    if (!f.tipo) return 'Escolha o que você é: Produtor Rural, Revendedor, Dono de Mercado ou Outro profissional.';
    if (f.tipo === 'outro' && !f.tipoOutro) return 'Escreva qual é a sua profissão.';
    return '';
}
const dadosTipoCliente = (f) => f.tipo === 'outro' ? { tipo: 'outro', tipoOutro: f.tipoOutro } : { tipo: f.tipo };

const AuthLocal = (() => {
    const K_USERS = 'cc-users', K_SESS = 'cc-sess';
    let usuario = null;                       // { id, nome } quando logado
    // telefone só com DDD + número: aceita +55, 55 e 0 na frente (ex.: +55 27 99999-9999)
    const normTel = (t) => {
        let d = (t || '').replace(/\D/g, '');
        if (d.length >= 12 && d.startsWith('55')) d = d.slice(2);
        if (d.length === 11 && d.startsWith('0') || d.length === 12 && d.startsWith('0')) d = d.slice(1);
        return d;
    };
    let modo = 'in', erro = '', f = { nome: '', tel: '', id: '', tipo: '', tipoOutro: '' }, recId = null;

    const usuarios = () => lerLS(K_USERS, {});
    const sal = () => Array.from(crypto.getRandomValues(new Uint8Array(8))).map(x => x.toString(16).padStart(2, '0')).join('');

    const INPUT = 'w-full bg-mata-950 border border-mata-700 rounded-xl px-4 py-3 text-base text-slate-100 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-ouro mb-4';
    const LABEL = 'block text-sm text-slate-300 mb-1.5';
    const BTN = 'w-full bg-ouro hover:bg-ouro-escuro text-mata-950 font-bold rounded-xl py-3.5 text-base mt-1';
    const LNK = 'w-full text-slate-300 underline py-3 text-sm';

    function topo(titulo, sub) {
        return `<div class="flex items-center justify-between px-4 h-14 border-b border-mata-800 bg-mata-900 sticky top-0">
                    <span class="font-black text-verde-claro">PREÇO À VI<span class="text-ouro logo-cifrao">$</span>TA</span>
                    <button onclick="fecharFolha()" aria-label="Fechar" class="text-slate-400 hover:text-white p-2"><i class="fa-solid fa-xmark text-lg"></i></button>
                </div>
                <div class="px-5 py-6"><h2 class="text-2xl font-bold text-white leading-tight">${titulo}</h2><p class="text-slate-400 mt-1 mb-5">${sub}</p>`;
    }
    const erroH = () => erro ? `<div role="alert" class="bg-rose-500/15 text-rose-300 rounded-xl px-3 py-2.5 text-sm mb-4">${esc(erro)}</div>` : '';

    function html() {
        if (modo === 'rec') {
            return topo('Recuperar acesso', 'Digite o nome e o telefone que você cadastrou.') + erroH() +
                `<label class="${LABEL}" for="rn">Seu nome</label><input id="rn" class="${INPUT}" autocomplete="off" value="${esc(f.nome)}">
                 <label class="${LABEL}" for="rw">Telefone com DDD</label><input id="rw" type="tel" inputmode="tel" class="${INPUT}" autocomplete="off" onkeydown="if(event.key==='Enter')Auth.achar()">
                 <button class="${BTN}" onclick="Auth.achar()">Recuperar</button>
                 <button class="${LNK}" onclick="Auth.modo('in')">← Voltar</button></div>`;
        }
        if (modo === 'rec2') {
            return topo('Acesso encontrado', 'Seu usuário é:') +
                `<div class="bg-mata-900 border border-mata-800 rounded-xl px-4 py-3 mb-4"><b class="text-2xl text-ouro">${esc(recId)}</b></div>
                 <p class="text-slate-400 text-sm mb-4">A senha antiga não pode ser mostrada. Crie uma nova.</p>${erroH()}
                 <label class="${LABEL}" for="np">Nova senha</label><input id="np" type="password" class="${INPUT}" autocomplete="new-password" onkeydown="if(event.key==='Enter')Auth.novaSenha()">
                 <button class="${BTN}" onclick="Auth.novaSenha()">Salvar e entrar</button></div>`;
        }
        const novo = modo === 'new';
        return topo(novo ? 'Criar acesso' : 'Entrar', novo ? 'Salve seus favoritos e preferências.' : 'Entre para ver seus produtos favoritos.') + erroH() +
            (novo ? `<label class="${LABEL}" for="nm">Seu nome</label><input id="nm" class="${INPUT}" autocomplete="name" value="${esc(f.nome)}">
                     <label class="${LABEL}" for="ph">Telefone com DDD</label><input id="ph" type="tel" inputmode="tel" class="${INPUT}" autocomplete="tel" placeholder="(27) 99999-9999" value="${esc(f.tel)}">
                     ${campoTipoCliente(f, { label: LABEL, input: INPUT, txt: 'text-base' })}` : '') +
            `<label class="${LABEL}" for="em">Usuário (e-mail ou apelido)</label><input id="em" class="${INPUT}" autocapitalize="none" autocomplete="username" value="${esc(f.id)}">
             <label class="${LABEL}" for="pw">Senha</label><input id="pw" type="password" class="${INPUT}" autocomplete="${novo ? 'new-password' : 'current-password'}" onkeydown="if(event.key==='Enter')Auth.enviar()">
             <button class="${BTN}" onclick="Auth.enviar()">${novo ? 'Criar acesso' : 'Entrar'}</button>
             <button class="${LNK}" onclick="Auth.modo('${novo ? 'in' : 'new'}')">${novo ? 'Já tenho acesso' : 'Criar um acesso novo'}</button>` +
            (novo ? '' : `<button class="${LNK}" style="margin-top:-6px" onclick="Auth.modo('rec')">Esqueci meu usuário ou senha</button>`) +
            `<p class="text-xs text-slate-500 mt-4">Os acessos ficam salvos só neste aparelho. No app real, o cadastro fica no servidor.</p></div>`;
    }

    function mostrar() { abrirFolha(html()); }
    function falha(m) { erro = m; mostrar(); }

    function entrar(id) {
        const u = usuarios()[id];
        usuario = { id, nome: u.nome, tipo: u.tipo || '', tel: u.tel || '' };
        gravarLS(K_SESS, id);
        fecharFolha();
        aoMudarUsuario();
    }

    return {
        nuvem: false,
        usuario: () => usuario,
        abrir(m) { modo = m || 'in'; erro = ''; mostrar(); },
        modo(m) { modo = m; erro = ''; mostrar(); },

        async enviar() {
            const novo = modo === 'new';
            const id = el('em').value.trim().toLowerCase(), pw = el('pw').value;
            f.id = id;
            let erroTipo = '';
            if (novo) { f.nome = el('nm').value.trim(); f.tel = el('ph').value; erroTipo = lerTipoCliente(f); }
            if (!id) return falha('Digite seu usuário.');
            if (!pw) return falha('Digite sua senha.');
            const u = usuarios();
            if (novo) {
                const tel = normTel(f.tel);
                if (!f.nome) return falha('Digite seu nome.');
                if (tel.length < 10 || tel.length > 11) return falha('Digite o telefone com DDD, por exemplo (27) 99999-9999 ou +55 27 99999-9999.');
                if (erroTipo) return falha(erroTipo);
                if (pw.length < 4) return falha('Use uma senha com pelo menos 4 caracteres.');
                if (u[id]) return falha('Esse usuário já existe. Use "Já tenho acesso".');
                const s = sal();
                u[id] = { nome: f.nome, ...dadosTipoCliente(f), salt: s, hash: await hashSenha(s, pw), tel, prefs: aoCriarUsuario(tel) };
                gravarLS(K_USERS, u);
                f = { nome: '', tel: '', id: '', tipo: '', tipoOutro: '' };
                entrar(id);
            } else {
                if (!u[id]) return falha('Usuário ou senha incorretos.');
                if (await hashSenha(u[id].salt, pw) !== u[id].hash) return falha('Usuário ou senha incorretos.');
                f = { nome: '', tel: '', id: '', tipo: '', tipoOutro: '' };
                entrar(id);
            }
        },

        achar() {
            const nm = el('rn').value.trim().toLowerCase(), tl = normTel(el('rw').value);
            f.nome = el('rn').value.trim();
            if (!nm || !tl) return falha('Preencha o nome e o telefone.');
            const u = usuarios();
            const achados = Object.keys(u).filter(k => u[k].tel === tl && u[k].nome.trim().toLowerCase() === nm);
            if (!achados.length) return falha('Não encontramos um acesso com esses dados.');
            recId = achados[0]; modo = 'rec2'; erro = ''; mostrar();
        },

        async novaSenha() {
            const pw = el('np').value;
            if (pw.length < 4) return falha('Use uma senha com pelo menos 4 caracteres.');
            const u = usuarios();
            u[recId].hash = await hashSenha(u[recId].salt, pw);
            gravarLS(K_USERS, u);
            entrar(recId);
        },

        sair() {
            usuario = null;
            gravarLS(K_SESS, null);
            fecharFolha();
            aoMudarUsuario();
        },

        // exclusão da conta (exigência da Play Store): pede a senha e apaga o cadastro deste aparelho
        excluir() { abrirFolha(telaExcluir('', false)); },
        async excluirConfirmar() {
            if (!usuario) return;
            const pw = el('xpw').value, u = usuarios(), id = usuario.id;
            if (!u[id] || await hashSenha(u[id].salt, pw) !== u[id].hash) return abrirFolha(telaExcluir('Senha incorreta.', false));
            delete u[id];
            gravarLS(K_USERS, u);
            usuario = null;
            gravarLS(K_SESS, null);
            aoMudarUsuario();
            abrirFolha(telaExcluida());
        },

        // restaura a sessão salva neste aparelho
        restaurar() {
            const id = lerLS(K_SESS, null);
            if (id && usuarios()[id]) usuario = { id, nome: usuarios()[id].nome, tipo: usuarios()[id].tipo || '', tel: usuarios()[id].tel || '' };
        },

        lerPrefs() { return usuario ? (usuarios()[usuario.id].prefs || {}) : null; },
        gravarPrefs(p) {
            if (!usuario) return;
            const u = usuarios();
            if (!u[usuario.id]) return;
            u[usuario.id].prefs = { ...(u[usuario.id].prefs || {}), ...p };
            gravarLS(K_USERS, u);
        }
    };
})();


// ---------- Firebase: login com TELEFONE e senha (sem e-mail) ----------
// Por trás, o Firebase usa um e-mail interno feito do telefone (tel-27999998888@cotasafra.app);
// o usuário nunca vê. O cadastro (nome, telefone, favoritos) fica em usuarios/{telefone} no Firestore.
// Esqueceu a senha: chama o suporte no WhatsApp; o dono exclui o acesso no Console do Firebase
// (Authentication) e a pessoa cria de novo com o mesmo telefone. Os favoritos continuam.
const AuthNuvem = (() => {
    const K_CACHE = 'cc-fb-sess';             // última sessão, para abrir o app já logado (e offline)
    const V = '10.14.1', SDK = ['app', 'auth', 'firestore'].map(m => `https://www.gstatic.com/firebasejs/${V}/firebase-${m}-compat.js`);
    let usuario = null, prefs = {}, fb = null, prontoP = null, timer = null;
    let modo = 'in', erro = '', ocupado = false, f = { nome: '', tel: '', tipo: '', tipoOutro: '' };

    const normTel = (t) => {
        let d = (t || '').replace(/\D/g, '');
        if (d.length >= 12 && d.startsWith('55')) d = d.slice(2);
        if (d.length === 11 && d.startsWith('0') || d.length === 12 && d.startsWith('0')) d = d.slice(1);
        return d;
    };
    const telValido = (t) => t.length === 10 || t.length === 11;
    const fmtTel = (t) => t.length === 11 ? `(${t.slice(0, 2)}) ${t.slice(2, 7)}-${t.slice(7)}` : t.length === 10 ? `(${t.slice(0, 2)}) ${t.slice(2, 6)}-${t.slice(6)}` : t;
    const emailDe = (t) => `tel-${t}@cotasafra.app`;
    const telDe = (email) => ((email || '').match(/^tel-(\d+)@/) || [])[1] || '';

    const carregarScript = (src) => new Promise((ok, falhou) => {
        const s = document.createElement('script');
        s.src = src; s.onload = ok; s.onerror = () => falhou(new Error('sem conexão'));
        document.head.appendChild(s);
    });
    function pronto() {
        if (!prontoP) prontoP = (async () => {
            for (const src of SDK) await carregarScript(src);
            const app = firebase.initializeApp(window.FIREBASE_CONFIG);
            fb = { auth: app.auth(), db: app.firestore() };
            return fb;
        })().catch(e => { prontoP = null; throw e; });
        return prontoP;
    }
    const docUsuario = (tel) => fb.db.collection('usuarios').doc(tel);

    const MSG = {
        'auth/email-already-in-use': 'Esse telefone já tem cadastro. Toque em "Já tenho acesso".',
        'auth/weak-password': 'A senha precisa ter pelo menos 6 números ou letras.',
        'auth/invalid-credential': 'Telefone ou senha errados.',
        'auth/wrong-password': 'Telefone ou senha errados.',
        'auth/user-not-found': 'Telefone ou senha errados.',
        'auth/invalid-email': 'Confira o telefone com DDD.',
        'auth/too-many-requests': 'Muitas tentativas. Espere alguns minutos e tente de novo.',
        'auth/network-request-failed': 'Sem internet agora. Tente de novo quando tiver sinal.'
    };
    const traduzir = (e) => MSG[e && e.code] || (e && e.message === 'sem conexão' ? MSG['auth/network-request-failed'] : 'Não deu certo. Tente de novo.');

    const INPUT = 'w-full bg-mata-950 border border-mata-700 rounded-xl px-4 py-3 text-lg text-slate-100 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-ouro mb-4';
    const LABEL = 'block text-base text-slate-300 mb-1.5';
    const BTN = 'w-full bg-ouro hover:bg-ouro-escuro text-mata-950 font-bold rounded-xl py-4 text-lg mt-1 disabled:opacity-60';
    const LNK = 'w-full text-slate-300 underline py-3 text-base';
    function topo(titulo, sub) {
        return `<div class="flex items-center justify-between px-4 h-14 border-b border-mata-800 bg-mata-900 sticky top-0">
                    <span class="font-black text-verde-claro">PREÇO À VI<span class="text-ouro logo-cifrao">$</span>TA</span>
                    <button onclick="fecharFolha()" aria-label="Fechar" class="text-slate-400 hover:text-white p-2"><i class="fa-solid fa-xmark text-lg"></i></button>
                </div>
                <div class="px-5 py-6"><h2 class="text-2xl font-bold text-white leading-tight">${titulo}</h2><p class="text-slate-400 text-base mt-1 mb-5">${sub}</p>`;
    }
    const erroH = () => erro ? `<div role="alert" class="bg-rose-500/15 text-rose-300 rounded-xl px-3 py-2.5 text-base mb-4">${esc(erro)}</div>` : '';
    const botao = (txt, acao) => `<button class="${BTN}" onclick="${acao}"${ocupado ? ' disabled' : ''}>${ocupado ? '<i class="fa-solid fa-spinner fa-spin mr-2"></i>Aguarde…' : txt}</button>`;
    const campoTel = () => `<label class="${LABEL}" for="ph">Seu celular com DDD</label><input id="ph" type="tel" inputmode="tel" class="${INPUT}" autocomplete="tel" placeholder="(27) 99999-9999" value="${esc(f.tel)}">`;
    const linkZap = (tel) => {
        const num = String(window.WHATSAPP_SUPORTE || '').replace(/\D/g, '');
        if (!num) return '';
        const txt = `Olá! Esqueci a senha do PREÇO À VI$TA. Meu celular de cadastro é ${tel ? fmtTel(tel) : '...'}.`;
        return `https://wa.me/${num.length <= 11 ? '55' + num : num}?text=${encodeURIComponent(txt)}`;
    };

    function html() {
        if (modo === 'rec') {
            const tel = normTel(f.tel), zap = linkZap(tel);
            return topo('Esqueci minha senha', 'Fale com a gente pelo WhatsApp. Liberamos o seu celular e você cria uma senha nova. Seus favoritos não se perdem.') +
                campoTel() +
                (zap ? `<a href="${esc(zap)}" target="_blank" rel="noopener" onclick="this.href=Auth.zap()" class="${BTN} flex items-center justify-center gap-2 no-underline" style="background:#25D366;color:#05120b"><i class="fa-brands fa-whatsapp text-2xl"></i>Chamar no WhatsApp</a>`
                     : `<p class="text-slate-300 text-base">Fale com quem te indicou o app para liberar o seu celular.</p>`) +
                `<button class="${LNK}" onclick="Auth.modo('in')">← Voltar</button></div>`;
        }
        const novo = modo === 'new';
        return topo(novo ? 'Criar acesso' : 'Entrar', novo ? 'Só precisa do seu nome, celular e uma senha. Não precisa de e-mail.' : 'Use o celular e a senha do seu cadastro.') + erroH() +
            (novo ? `<label class="${LABEL}" for="nm">Seu nome</label><input id="nm" class="${INPUT}" autocomplete="name" value="${esc(f.nome)}">` : '') +
            campoTel() +
            (novo ? campoTipoCliente(f, { label: LABEL, input: INPUT, txt: 'text-lg' }) : '') +
            `<label class="${LABEL}" for="pw">${novo ? 'Crie uma senha (mínimo 6 números ou letras)' : 'Senha'}</label><input id="pw" type="password" class="${INPUT}" autocomplete="${novo ? 'new-password' : 'current-password'}" onkeydown="if(event.key==='Enter')Auth.enviar()">
             ${botao(novo ? 'Criar acesso' : 'Entrar', 'Auth.enviar()')}
             <button class="${LNK}" onclick="Auth.modo('${novo ? 'in' : 'new'}')">${novo ? 'Já tenho acesso' : 'Criar um acesso novo'}</button>` +
            (novo ? '' : `<button class="${LNK}" style="margin-top:-6px" onclick="Auth.modo('rec')">Esqueci minha senha</button>`) + '</div>';
    }
    function mostrar() { abrirFolha(html()); }
    function falha(m) { erro = m; ocupado = false; mostrar(); }
    const guardarSessao = () => gravarLS(K_CACHE, usuario ? { ...usuario, prefs } : null);

    function salvarNuvem() {
        clearTimeout(timer);
        const tel = usuario && usuario.tel;
        if (!tel) return;
        timer = setTimeout(async () => {
            try { await pronto(); await docUsuario(tel).set({ prefs, atualizado: firebase.firestore.FieldValue.serverTimestamp() }, { merge: true }); }
            catch (e) { console.warn('Preferências não salvas na nuvem', e); }
        }, 800);
    }

    // ---------- limite de aparelhos por conta ----------
    // Cada aparelho tem um código aleatório guardado nele (K_ID). A conta guarda os aparelhos em
    // usuarios/{celular}.aparelhos = { código: { nome, criado, ultimo } }, no máximo MAX_APARELHOS
    // (a regra do Firestore também barra o 4º). K_REG lembra que este aparelho já foi registrado:
    // se ele some da lista, foi removido por outro aparelho e é desconectado.
    const MAX_APARELHOS = 3, K_ID = 'cc-aparelho', K_REG = 'cc-aparelho-reg';
    let pendente = null;   // login parado no limite: { user, novo, ap }
    function idAparelho() {
        let id = lerLS(K_ID, null);
        if (!id) { id = Array.from(crypto.getRandomValues(new Uint8Array(12))).map(x => x.toString(16).padStart(2, '0')).join(''); gravarLS(K_ID, id); }
        return id;
    }
    function nomeAparelho() {
        const ua = navigator.userAgent || '';
        const modelo = ((ua.match(/Android[^;]*;\s*([^;)]+?)(?:\sBuild|\))/) || [])[1] || '').trim();
        const so = /iPhone/.test(ua) ? 'iPhone' : /iPad/.test(ua) ? 'iPad' : /Android/.test(ua) ? (modelo.length > 2 ? modelo : 'Celular Android')
                 : /Windows/.test(ua) ? 'Computador Windows' : /Mac OS X/.test(ua) ? 'Mac' : /Linux/.test(ua) ? 'Computador Linux' : 'Aparelho';
        const nav = /EdgA?\//.test(ua) ? 'Edge' : /SamsungBrowser/.test(ua) ? 'Samsung Internet' : /CriOS|Chrome\//.test(ua) ? 'Chrome' : /FxiOS|Firefox\//.test(ua) ? 'Firefox' : /Safari\//.test(ua) ? 'Safari' : '';
        return [so.trim(), nav].filter(Boolean).join(' · ').slice(0, 60);
    }
    const quando = (t) => {
        const d = t && (t.toDate ? t.toDate() : new Date(t));
        return d && !isNaN(d) ? d.toLocaleDateString('pt-BR') : '—';
    };
    // confere/registra este aparelho na conta; lança { code: 'aparelho/limite' | 'aparelho/removido' }
    async function conferirAparelho(ref, tel, d, explicito) {
        const ap = d.aparelhos || {}, meu = idAparelho(), ts = firebase.firestore.FieldValue.serverTimestamp();
        if (ap[meu]) {
            gravarLS(K_REG, tel);
            const ult = ap[meu].ultimo && ap[meu].ultimo.toMillis ? ap[meu].ultimo.toMillis() : 0;
            if (Date.now() - ult > 12 * 3600e3) ref.set({ aparelhos: { [meu]: { ultimo: ts } } }, { merge: true }).catch(() => {});
            return;
        }
        if (!explicito && lerLS(K_REG, null) === tel) throw { code: 'aparelho/removido' };
        if (Object.keys(ap).length >= MAX_APARELHOS) throw { code: 'aparelho/limite', ap };
        await ref.set({ aparelhos: { [meu]: { nome: nomeAparelho(), criado: ts, ultimo: ts } } }, { merge: true });
        gravarLS(K_REG, tel);
    }
    function telaLimite(ap, msg) {
        const lista = Object.entries(ap).sort((a, b) => (b[1].ultimo && b[1].ultimo.toMillis ? b[1].ultimo.toMillis() : 0) - (a[1].ultimo && a[1].ultimo.toMillis ? a[1].ultimo.toMillis() : 0));
        return topo('Limite de aparelhos', `Sua conta pode ser usada em até ${MAX_APARELHOS} aparelhos. Para entrar neste, remova um dos que já estão conectados.`) +
            (msg ? `<div role="alert" class="bg-rose-500/15 text-rose-300 rounded-xl px-3 py-2.5 text-base mb-4">${esc(msg)}</div>` : '') +
            `<div class="space-y-2 mb-4">${lista.map(([id, a]) => `<div class="flex items-center gap-3 bg-mata-950 border border-mata-700 rounded-xl px-4 py-3">
                <i class="fa-solid ${/Computador|Mac/.test(a.nome || '') ? 'fa-laptop' : 'fa-mobile-screen'} text-slate-400 text-xl"></i>
                <span class="flex-1 min-w-0"><span class="block text-white font-semibold truncate">${esc(a.nome || 'Aparelho')}</span><span class="block text-sm text-slate-400">Último uso: ${quando(a.ultimo)}</span></span>
                <button class="text-rose-300 border border-rose-400/40 rounded-lg px-3 py-2 text-sm font-semibold${ocupado ? ' opacity-60' : ''}" onclick="Auth.removerAparelho('${esc(id)}')"${ocupado ? ' disabled' : ''}>Remover</button>
            </div>`).join('')}</div>
            <button class="${LNK}" onclick="Auth.cancelarLimite()">Cancelar</button></div>`;
    }
    const telaRemovido = () => topo('Aparelho desconectado', 'Este aparelho foi removido da sua conta em outro aparelho. Entre de novo para usar sua conta aqui.') +
        `<button class="${BTN}" onclick="Auth.abrir('in')">Entrar</button><button class="${LNK}" onclick="fecharFolha()">Agora não</button></div>`;

    // lê o cadastro; num cadastro novo (ou refeito depois de "esqueci a senha"), grava nome e telefone
    // sem apagar favoritos antigos. explicito = login digitado agora (não é a sessão guardada)
    async function aoEntrar(user, novo, explicito) {
        const tel = telDe(user.email), ref = docUsuario(tel);
        let d = {}, lido = false;
        try { const snap = await ref.get(); d = snap.exists ? snap.data() : {}; lido = true; } catch (e) { console.warn(e); }
        if (lido) {
            try { await conferirAparelho(ref, tel, d, explicito || !!novo); }
            catch (e) { if (e && e.code === 'aparelho/limite') pendente = { user, novo }; throw e; }
        }
        if (novo) {
            const extra = { nome: novo.nome, tipo: novo.tipo, tel, uid: user.uid, entrou: firebase.firestore.FieldValue.serverTimestamp() };
            if (novo.tipoOutro) extra.tipoOutro = novo.tipoOutro;
            if (!d.prefs) extra.prefs = novo.prefs;
            if (!d.criado) extra.criado = firebase.firestore.FieldValue.serverTimestamp();
            await ref.set(extra, { merge: true });
            d = { ...d, ...extra };
        }
        usuario = { uid: user.uid, tel, id: fmtTel(tel), nome: d.nome || user.displayName || fmtTel(tel), tipo: d.tipo || '' };
        prefs = d.prefs || {};
        guardarSessao();
    }

    return {
        nuvem: true,
        usuario: () => usuario,
        abrir(m) { modo = m || 'in'; erro = ''; mostrar(); pronto().catch(() => {}); },
        modo(m) { if (el('ph')) f.tel = el('ph').value; modo = m; erro = ''; mostrar(); },
        zap: () => linkZap(normTel(el('ph') ? el('ph').value : f.tel)),

        async enviar() {
            if (ocupado) return;
            const novo = modo === 'new', pw = el('pw').value;
            f.tel = el('ph').value;
            const erroTipo = novo ? lerTipoCliente(f) : '';
            if (novo) f.nome = el('nm').value.trim();
            const tel = normTel(f.tel);
            if (novo && !f.nome) return falha('Digite seu nome.');
            if (!telValido(tel)) return falha('Digite o celular com DDD, por exemplo (27) 99999-9999.');
            if (erroTipo) return falha(erroTipo);
            if (!pw) return falha('Digite a senha.');
            if (novo && pw.length < 6) return falha('A senha precisa ter pelo menos 6 números ou letras.');
            ocupado = true; erro = ''; mostrar();
            try {
                const { auth } = await pronto();
                if (novo) {
                    const { user } = await auth.createUserWithEmailAndPassword(emailDe(tel), pw);
                    await user.updateProfile({ displayName: f.nome }).catch(() => {});
                    await aoEntrar(user, { nome: f.nome, ...dadosTipoCliente(f), prefs: aoCriarUsuario(tel) }, true);
                } else {
                    const { user } = await auth.signInWithEmailAndPassword(emailDe(tel), pw);
                    await aoEntrar(user, null, true);
                }
                ocupado = false; f = { nome: '', tel: '', tipo: '', tipoOutro: '' };
                fecharFolha();
                aoMudarUsuario();
            } catch (e) {
                if (e && e.code === 'aparelho/limite') { ocupado = false; return abrirFolha(telaLimite(e.ap)); }
                falha(traduzir(e));
            }
        },

        // tela de limite: remove um aparelho da conta e termina de entrar neste
        async removerAparelho(id) {
            if (!pendente || ocupado) return;
            const { user, novo } = pendente, tel = telDe(user.email);
            ocupado = true;
            try {
                await pronto();
                await docUsuario(tel).update({ ['aparelhos.' + id]: firebase.firestore.FieldValue.delete() });
                await aoEntrar(user, novo, true);
                pendente = null; ocupado = false; f = { nome: '', tel: '', tipo: '', tipoOutro: '' };
                fecharFolha();
                aoMudarUsuario();
            } catch (e) {
                ocupado = false;
                if (e && e.code === 'aparelho/limite') return abrirFolha(telaLimite(e.ap));
                let ap = {};
                try { ap = ((await docUsuario(tel).get()).data() || {}).aparelhos || {}; } catch (x) { /* sem rede */ }
                abrirFolha(telaLimite(ap, traduzir(e)));
            }
        },
        async cancelarLimite() {
            pendente = null; ocupado = false;
            fecharFolha();
            try { const { auth } = await pronto(); await auth.signOut(); } catch { /* já saiu */ }
        },

        // configurações: aparelhos conectados, com remover (menos este)
        async aparelhos() {
            if (!usuario) return;
            abrirFolha(topo('Aparelhos conectados', 'Carregando…') + '</div>');
            let ap = {};
            try { await pronto(); ap = ((await docUsuario(usuario.tel).get()).data() || {}).aparelhos || {}; } catch (e) { /* sem rede */ }
            const meu = idAparelho();
            abrirFolha(topo('Aparelhos conectados', `Sua conta pode ser usada em até ${MAX_APARELHOS} aparelhos (${Object.keys(ap).length} em uso).`) +
                `<div class="space-y-2 mb-4">${Object.entries(ap).map(([id, a]) => `<div class="flex items-center gap-3 bg-mata-950 border border-mata-700 rounded-xl px-4 py-3">
                    <i class="fa-solid ${/Computador|Mac/.test(a.nome || '') ? 'fa-laptop' : 'fa-mobile-screen'} text-slate-400 text-xl"></i>
                    <span class="flex-1 min-w-0"><span class="block text-white font-semibold truncate">${esc(a.nome || 'Aparelho')}${id === meu ? ' <span class="text-ouro text-sm">(este)</span>' : ''}</span><span class="block text-sm text-slate-400">Último uso: ${quando(a.ultimo)}</span></span>
                    ${id === meu ? '' : `<button class="text-rose-300 border border-rose-400/40 rounded-lg px-3 py-2 text-sm font-semibold" onclick="Auth.tirarAparelho('${esc(id)}')">Remover</button>`}
                </div>`).join('') || '<p class="text-slate-400">Nenhum aparelho registrado ainda.</p>'}</div>
                <button class="${LNK}" onclick="abrirConfiguracoes()">← Voltar</button></div>`);
        },
        async tirarAparelho(id) {
            if (!usuario) return;
            try { await pronto(); await docUsuario(usuario.tel).update({ ['aparelhos.' + id]: firebase.firestore.FieldValue.delete() }); } catch (e) { console.warn(e); }
            this.aparelhos();
        },

        achar() { this.modo('rec'); },

        async sair() {
            clearTimeout(timer);
            usuario = null; prefs = {};
            guardarSessao();
            fecharFolha();
            aoMudarUsuario();
            try { const { auth } = await pronto(); await auth.signOut(); } catch { /* já saiu localmente */ }
        },

        // exclusão da conta (exigência da Play Store): confirma a senha, apaga o cadastro no Firestore
        // (usuarios/{celular}) e o acesso no Firebase Authentication
        excluir() { abrirFolha(telaExcluir('', false)); },
        async excluirConfirmar() {
            if (!usuario || ocupado) return;
            const pw = el('xpw').value, tel = usuario.tel;
            if (!pw) return abrirFolha(telaExcluir('Digite a sua senha.', false));
            ocupado = true; abrirFolha(telaExcluir('', true));
            try {
                const { auth } = await pronto();
                const user = auth.currentUser;
                if (!user) throw { code: 'auth/user-not-found' };
                await user.reauthenticateWithCredential(firebase.auth.EmailAuthProvider.credential(emailDe(tel), pw));
                await docUsuario(tel).delete();
                await user.delete();
                clearTimeout(timer);
                usuario = null; prefs = {}; ocupado = false;
                guardarSessao();
                aoMudarUsuario();
                abrirFolha(telaExcluida());
            } catch (e) {
                ocupado = false;
                abrirFolha(telaExcluir(traduzir(e), false));
            }
        },

        restaurar() {
            const c = lerLS(K_CACHE, null);
            if (c && c.tel) { usuario = { uid: c.uid, tel: c.tel, id: c.id, nome: c.nome, tipo: c.tipo || '' }; prefs = c.prefs || {}; }
            pronto().then(({ auth }) => {
                // só a primeira resposta interessa: depois, entrar e sair já atualizam o estado
                const parar = auth.onAuthStateChanged(async (user) => {
                    parar();
                    const antes = usuario && usuario.uid;
                    if (user) {
                        try { await aoEntrar(user); }
                        catch (e) {
                            pendente = null;
                            usuario = null; prefs = {}; guardarSessao(); gravarLS(K_REG, null); aoMudarUsuario();
                            auth.signOut().catch(() => {});
                            if (e && e.code === 'aparelho/removido') abrirFolha(telaRemovido());
                            else if (e && e.code === 'aparelho/limite') abrirFolha(topo('Limite de aparelhos', `Sua conta já está em ${MAX_APARELHOS} aparelhos. Entre de novo para escolher qual remover.`) + `<button class="${BTN}" onclick="Auth.abrir('in')">Entrar</button></div>`);
                            return;
                        }
                        if (antes === user.uid) { carregarPrefs(); sincronizarUI(); if (!det) renderizarGrid(); }
                        else aoMudarUsuario();
                    } else if (antes) {
                        usuario = null; prefs = {}; guardarSessao(); aoMudarUsuario();
                    }
                });
            }).catch(() => { /* offline: segue com a sessão guardada */ });
        },

        lerPrefs() { return usuario ? prefs : null; },
        gravarPrefs(p) {
            if (!usuario) return;
            prefs = { ...prefs, ...p };
            guardarSessao();
            salvarNuvem();
        }
    };
})();

const Auth = window.FIREBASE_CONFIG ? AuthNuvem : AuthLocal;
