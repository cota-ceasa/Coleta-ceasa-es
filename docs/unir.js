/* PREÇO À VI$TA — união de produtos repetidos (roda no app, logo depois de carregar o dados.json)
 *
 * O dados.json tem um item por produto|detalhe|embalagem: o mesmo abacate em "KG", "CX 20 KG" e "SC 25 KG"
 * virava 3 cards iguais. Aqui os itens do mesmo produto + variedade + unidade de preço (kg, un, dz) viram um só:
 *  - grafias parecidas são padronizadas (Ponca/Ponkam/Pocã -> Ponkan; Murcot/Morgote/Murkote -> Murcott);
 *  - tamanho, calibre e classificação (Grande, Boca 08 a 11, Extra, T 48 56...) saem do nome e viram a ordem
 *    de preço em cada praça: o mais caro é o 1ª (melhor), o segundo mais caro é o 2ª, e assim por diante;
 *  - origem não separa: importado de qualquer país é "Importado"; "Nacional" e "Sp" são o produto comum;
 *  - bandeja/pote com peso no nome ("Cereja 180g") vale pelo preço por kg; bandeja só se junta ao produto a granel
 *    nas frutas e no tomate: brócolis ou abobrinha em bandeja já vêm limpos e cortados, são outro produto;
 *  - NÃO se juntam: importado com nacional, nem caixa de papelão com as outras;
 *  - industrializados, carnes, flores e "Outros" só se juntam com o nome inteiro igual (500 ml não é 900 ml).
 *
 * A grafia original nunca se perde: o banco e o dados.json não mudam, e cada item unido traz
 *   it.m[praça].o     detalhe como está no boletim (da série que dá o preço atual)
 *   it.m[praça].orig  chaves originais (produto|detalhe|embalagem) de todas as séries unidas ali
 *   dados.troca       chave original -> chave nova (favoritos e links salvos)
 */
const Unir = (() => {
    const GRUPOS_TAMANHO = new Set(['folhosas', 'legumes', 'raizes', 'temperos', 'frutas', 'pescados']);
    const PRODUTOS_TAMANHO = new Set(['Ovos', 'Ovos de Codorna']);
    const DIAS_ATIVA = 30;      // série parada há mais tempo que isso não disputa a ordem de preço
    const IGUAL = 0.02;         // preços a até 2% um do outro: mesma classificação
    const RAZAO_ANTIGA = 1.67;  // série parada só completa o histórico de outra com preço parecido

    // palavras de tamanho/classificação/embalagem que não identificam a variedade
    const TAMANHO = new Set(('EXTRA EXT ESPECIAL ESP PRIMEIRA PRIM SEGUNDA SEG TERCEIRA GRANDE GRANDES GRAND GRD GRAUDA GRAUDO GRAUDAS GRAUDOS ' +
        'MEDIA MEDIO MEDIAS MEDIOS MED MIUDA MIUDO MIUDAS MIUDOS PEQUENA PEQUENO PEQUENAS PEQUENOS PEQ GIGANTE ' +
        'BOCA BOCAS TIPO TIPOS T CAT CATEGORIA CALIBRE CLASSE N NR NO FRUTO FRUTOS FRUTA FRUTAS CABECA CABECAS ' +
        'KG KGS QUILO GR DZ DUZIA DUZIAS UN UND UNID UNIDADE UNIDADES CX CXS CAIXA SC SCO SACO ENG PCT POTE POTES MACO MACOS ' +
        'A AA AAA B C E G GG M P PP X ATE ACIMA ENTRE MAIOR MENOR COMUM').split(' '));
    const ehTamanho = (w) => TAMANHO.has(w) || /^EXTRA+$/.test(w) || /^\d+([AO]|G|GR|GRS)?$/.test(w) || /^[A-Z]\d+$/.test(w);
    const ehBandeja = (w) => /^(BJS?|BDJS?|BANDEJAS?)$/.test(w);
    const bandejaJunta = (p, g) => g === 'frutas' || p === 'Tomate';
    // origem: 'Nacional' e 'Sp' = produto comum; o país só sai do nome quando ele já diz que é importado
    const ORIGEM = new Set(['NACIONAL', 'NACIONAIS', 'NAC', 'SP']);
    const PAISES = new Set(('ARGENTINA CHILE URUGUAI PARAGUAI PERU BOLIVIA EQUADOR COLOMBIA MEXICO EUA USA EGITO ESPANHA PORTUGAL ' +
        'ITALIA FRANCA GRECIA TURQUIA ISRAEL MARROCOS CHINA INDIA AFRICA HOLANDA').split(' '));
    const LIGACAO = new Set(['DE', 'DA', 'DO', 'DAS', 'DOS', 'COM', 'SEM']);

    // grafias da mesma palavra -> [forma única, como aparece na tela]
    const GRAFIAS = [
        [/^PO[NM]?(C|K|QU)(A|AN|AM)$/, 'PONKAN', 'Ponkan'],
        [/^M[UO]R[CKG]OTT?[EI]?$/, 'MURCOTT', 'Murcott'],
        [/^DE[CK]OPO[NM]$/, 'DEKOPON', 'Dekopon'],
        [/^MEX[EI]RICAS?$/, 'MEXERICA', 'Mexerica'],
        [/^F[UO]RTUNA$/, 'FORTUNA', 'Fortuna'],
        [/^FU[GJ]I$/, 'FUJI', 'Fuji'],
        [/^THOMPSO[MN]$/, 'THOMPSON', 'Thompson'],
        [/^TOMM?[YI]$/, 'TOMMY', 'Tommy'],
        [/^(IMP|IMPORT|IMPORTAD[OA]S?)$/, 'IMPORTADO', null],
        [/^(NAC|NACIONAL|NACIONAIS)$/, 'NACIONAL', 'Nacional'],
        [/^PAP(ELAO)?$/, 'PAPELAO', 'Caixa Papelão'],
        [/^(BJS?|BDJS?|BANDEJAS?)$/, 'BANDEJA', 'Bandeja']
    ];
    // produto que chegou com outro nome -> produto padrão (true: o nome antigo continua valendo como variedade)
    const PRODUTOS = [
        [/^(MEX[EI]RICA|BERGAMOTA)$/, 'Tangerina', 'frutas', false],
        [/^(PO[NM]?(C|K|QU)(A|AN|AM)|M[UO]R[CKG]OTT?[EI]?|DE[CK]OPO[NM])$/, 'Tangerina', 'frutas', true],
        [/^BERINGELA$/, 'Berinjela', 'legumes', false]
    ];

    const limpa = (t) => String(t || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toUpperCase();
    // 'Cx.pap.10kg' -> CX, PAP, 10, KG (w), guardando a forma original de cada pedaço (o) para mostrar na tela
    function pedacos(t) {
        const s = String(t || '').normalize('NFC').replace(/\bLV\b|\blongavida\b/gi, 'Longa Vida')
            .replace(/[^\p{L}\p{N}'’]+/gu, ' ').replace(/(\d)(?=\p{L}{2})/gu, '$1 ').replace(/(\p{L}{2})(?=\d)/gu, '$1 ').trim();
        return s ? s.split(' ').map(o => ({ o, w: limpa(o) })) : [];
    }
    function radical(w) {
        for (const [re, unica] of GRAFIAS) if (re.test(w)) return unica;
        return w.length >= 4 ? w.replace(/[OA]S?$/, '') : w;     // Branca/Branco, Japonesa/Japones
    }
    const RAD_PAISES = new Set([...PAISES].map(radical));
    const tituloGrafia = new Map(GRAFIAS.filter(g => g[2]).map(g => [g[1], g[2]]));

    function produtoPadrao(it) {
        const ws = pedacos(it.p);
        const r = ws.length && PRODUTOS.find(([re]) => re.test(ws[0].w));
        if (!r) return { p: it.p, g: it.g, d: it.d };
        return { p: r[1], g: r[2], d: [...ws.slice(r[3] ? 0 : 1).map(x => x.o), it.d].filter(Boolean).join(' ') };
    }

    // detalhe -> palavras que identificam a variedade
    function variedade(p, g, d) {
        let ws = pedacos(d);
        const porTamanho = GRUPOS_TAMANHO.has(g) || PRODUTOS_TAMANHO.has(p);
        if (porTamanho) {
            const importado = ws.some(x => radical(x.w) === 'IMPORTADO');
            ws = ws.filter(x => !ehTamanho(x.w) && !(ehBandeja(x.w) && bandejaJunta(p, g)) && !ORIGEM.has(x.w) && !(importado && PAISES.has(x.w)));
        }
        if (p === 'Tangerina') ws = ws.filter(x => radical(x.w) !== 'MEXERICA');
        while (ws.length && LIGACAO.has(ws[ws.length - 1].w)) ws.pop();
        while (ws.length && /^D[EAO]S?$/.test(ws[0].w)) ws.shift();
        return { ws: ws.map(x => ({ o: x.o, r: radical(x.w) })), porTamanho };
    }

    // vendido por unidade, mas com o peso no nome ('Cereja Bandeja 180g'): peso em kg, para virar R$/kg
    function pesoDaUnidade(it, v) {
        if (it.u !== 'un' || !v.porTamanho || it.e === 'molho') return null;
        const g = /(\d+(?:[.,]\d+)?)\s*(?:g|gr|grs)\b/i.exec(it.d);
        if (g) return parseFloat(g[1].replace(',', '.')) / 1000 || null;
        const e = /≈ ([\d.,]+) kg/.exec(it.e);
        return e && pedacos(it.d).some(x => ehBandeja(x.w) || x.w === 'POTE') ? parseFloat(e[1].replace(',', '.')) || null : null;
    }
    function porKg(reg, peso) {
        const f = (x) => (x == null ? x : Math.round(x / peso * 100) / 100);
        return { ...reg, min: f(reg.min), com: f(reg.com), max: f(reg.max), h: reg.h.map(f) };
    }

    // grafias com 1 letra de diferença no mesmo produto (Benitaka/Benitaca): fica a mais usada
    function aproximar(lista) {
        const usos = new Map();
        lista.forEach(v => v.ws.forEach(x => usos.set(x.r, (usos.get(x.r) || 0) + 1)));
        const ordem = [...usos.keys()].filter(r => r.length >= 6).sort((a, b) => usos.get(b) - usos.get(a) || (a < b ? -1 : 1));
        const vira = new Map();
        ordem.forEach((r, i) => {
            const alvo = ordem.slice(0, i).find(a => !vira.has(a) && a[0] === r[0] && Math.abs(a.length - r.length) < 2 && distancia(a, r) === 1);
            if (alvo) vira.set(r, alvo);
        });
        lista.forEach(v => v.ws.forEach(x => { x.r = vira.get(x.r) || x.r; }));
    }

    const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
    const ultimo = (h) => { let i = h.length - 1; while (i >= 0 && h[i] == null) i--; return i; };
    const dias = (a, b) => Math.abs(Date.parse(a) - Date.parse(b)) / 864e5;
    function valorPerto(h, i) {       // preço da série na data mais próxima
        for (let k = 0; k < h.length; k++) {
            if (h[i - k] != null) return h[i - k];
            if (h[i + k] != null) return h[i + k];
        }
        return null;
    }
    const razao = (a, b) => (a > 0 && b > 0 ? Math.max(a / b, b / a) : Infinity);

    // séries de uma praça -> classificações, da mais cara para a mais barata
    function classificar(series, m) {
        const fim = Math.max(...series.map(s => s.i));
        const porPreco = (a, b) => b.preco - a.preco || b.i - a.i || cmp(a.it.k, b.it.k);
        const ativas = series.filter(s => dias(m.datas[fim], m.datas[s.i]) <= DIAS_ATIVA).sort(porPreco);
        const paradas = series.filter(s => !ativas.includes(s)).sort((a, b) => b.i - a.i || porPreco(a, b));
        const classes = [];
        for (const s of ativas) {
            const c = classes[classes.length - 1];
            if (c && razao(c[0].preco, s.preco) <= 1 + IGUAL) c.push(s); else classes.push([s]);
        }
        const n = classes.length, soltas = [];
        for (const s of paradas) {
            let melhor = null, dist = Infinity;
            for (let k = 0; k < n; k++) {
                const r = razao(valorPerto(classes[k][0].reg.h, s.i), s.preco);
                if (r < dist) { dist = r; melhor = classes[k]; }
            }
            if (dist <= RAZAO_ANTIGA) melhor.push(s); else soltas.push(s);
        }
        return classes.concat(soltas.sort(porPreco).map(s => [s]));
    }

    // a 1ª série da classe manda; as outras só preenchem os dias em que ela não teve cotação
    function juntarSeries(classe, m) {
        const h = classe[0].reg.h.slice(), de = h.map(v => (v == null ? null : classe[0]));
        for (const s of classe.slice(1)) s.reg.h.forEach((v, i) => { if (h[i] == null && v != null) { h[i] = v; de[i] = s; } });
        const i = ultimo(h), dona = de[i];     // quem deu a última cotação
        const reg = { ...dona.reg, h, o: dona.it.d, orig: classe.map(s => s.it.k) };
        if (m.datas[i] === m.data) delete reg.dt; else reg.dt = m.datas[i];
        return reg;
    }

    function aplicar(dados) {
        const porProduto = new Map();
        for (const it of dados.itens) {
            const { p, g, d } = produtoPadrao(it), v = { it, p, g, ...variedade(p, g, d) };
            v.peso = pesoDaUnidade(it, v);
            v.u = v.peso ? 'kg' : it.u;
            v.e = v.peso ? 'kg' : it.e;
            if (!porProduto.has(p)) porProduto.set(p, []);
            porProduto.get(p).push(v);
        }
        const itens = [], votos = new Map();
        let posicao = 0;
        for (const [p, lista] of porProduto) {
            aproximar(lista);
            const pos = posicao++;
            // como cada palavra aparece na tela: a grafia mais usada no produto
            const formas = new Map();
            lista.forEach(v => v.ws.forEach(x => {
                if (x.r === 'IMPORTADO' && x.o.length < 9) return;    // 'Imp' não vira nome de tela
                if (!formas.has(x.r)) formas.set(x.r, new Map());
                const f = formas.get(x.r);
                f.set(x.o, (f.get(x.o) || 0) + 1);
            }));
            const tela = (r) => tituloGrafia.get(r)
                || (formas.has(r) ? [...formas.get(r)].sort((a, b) => b[1] - a[1] || cmp(a[0], b[0]))[0][0] : 'Importado');

            const grupos = new Map();
            for (const v of lista) {
                const un = v.u !== 'un' ? v.u : !v.porTamanho ? 'un ' + v.e : v.e === 'molho' ? 'molho' : 'un';
                const chave = `${p}|${[...new Set(v.ws.map(x => x.r))].sort().join(' ')}|${un}`;
                if (!grupos.has(chave)) grupos.set(chave, []);
                grupos.get(chave).push(v);
            }
            for (const [chave, vs] of grupos) {
                const nome = [...new Set(vs[0].ws.map(x => x.r))].map(tela).join(' ');
                const classes = [];      // classes[n] = { praça: cotação }
                for (const m of dados.mercados) {
                    const series = vs.filter(v => v.it.m[m.id]).map(v => {
                        const reg = v.peso ? porKg(v.it.m[m.id], v.peso) : v.it.m[m.id];
                        return { it: v.it, reg, i: ultimo(reg.h), preco: reg.com };
                    }).filter(s => s.i >= 0);
                    if (!series.length) continue;
                    classificar(series, m).forEach((classe, n) => {
                        (classes[n] = classes[n] || {})[m.id] = juntarSeries(classe, m);
                        for (const s of classe) {
                            if (!votos.has(s.it.k)) votos.set(s.it.k, new Map());
                            const vt = votos.get(s.it.k), nova = `${chave}|${n + 1}`;
                            vt.set(nova, (vt.get(nova) || 0) + 1);
                        }
                    });
                }
                const es = new Set(vs.map(v => v.e)), u = vs[0].u;
                const e = es.size === 1 ? vs[0].e : { kg: 'kg', dz: 'dúzia', un: 'unidade' }[u];
                classes.forEach((m, n) => itens.push({
                    ordem: [pos, nome, u, e, n],
                    it: { k: `${chave}|${n + 1}`, p, d: [nome, classes.length > 1 ? `${n + 1}ª` : ''].filter(Boolean).join(' '), g: vs[0].g, u, e, m }
                }));
            }
        }
        itens.sort((a, b) => { for (let j = 0; j < 5; j++) { const c = cmp(a.ordem[j], b.ordem[j]); if (c) return c; } return 0; });
        const troca = {};     // a mesma chave antiga pode cair em classes diferentes por praça: vale a mais comum
        for (const [k, vt] of votos) troca[k] = [...vt].sort((a, b) => b[1] - a[1] || cmp(a[0], b[0]))[0][0];
        return { ...dados, itens: itens.map(x => x.it), troca };
    }

    // chave guardada (original, ou de uma classificação que deixou de existir) -> chave atual, ou null
    function chaveAtual(dados, k, existe) {
        if (existe(k)) return k;
        const t = dados.troca && dados.troca[k];
        if (t && existe(t)) return t;
        const m = /^(.*)\|(.*)\|(.*)\|(\d+)$/.exec(k);
        if (!m) return null;
        // favorito salvo quando origem, peso ou bandeja ainda separavam os produtos ('Ameixa|NACIONAL|kg|1')
        const rs = m[2].replace('LONGAVID', 'LONG VID').split(' ').map(r => (ehBandeja(r) ? 'BANDEJA' : r)), importado = rs.includes('IMPORTADO');
        const semOrigem = [...new Set(rs)].filter(r => !ORIGEM.has(r) && !ehTamanho(limpa(r)) && !(importado && RAD_PAISES.has(r))
            && !(r === 'BANDEJA' && (m[1] === 'Tomate' || !existe(`${m[1]}|${rs.join(' ')}|${m[3]}|1`)))).sort().join(' ');
        for (const r of new Set([m[2], semOrigem]))
            for (let n = +m[4]; n > 0; n--) if (existe(`${m[1]}|${r}|${m[3]}|${n}`)) return `${m[1]}|${r}|${m[3]}|${n}`;
        return null;
    }

    // grafias originais do item, para a busca achar também "poncã", "murcote", "boca 08"...
    const textoOriginal = (it) => [...new Set(Object.values(it.m).flatMap(r => r.orig || []))]
        .map(k => k.split('|').slice(0, 2).join(' ')).join(' ');

    return { aplicar, chaveAtual, textoOriginal };
})();
if (typeof module !== 'undefined') module.exports = Unir;
