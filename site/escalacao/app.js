/* Escalação do Eurão
   A página é um molde (<template id="tpl">) com buracos {{assim}}, <sc-for> e <sc-if>, desenhado
   pelo pequeno motor abaixo a cada mudança de estado. A lógica está na classe Escalacao. */
'use strict';

/* ------------------------------------------------------------------ motor do molde */
const Molde = (() => {
  const HOLE = /\{\{\s*([\w.$]+)\s*\}\}/g;
  let uid = 0;
  const partes = (s) => {
    const out = [];
    let last = 0, m;
    HOLE.lastIndex = 0;
    while ((m = HOLE.exec(s))) {
      if (m.index > last) out.push(s.slice(last, m.index));
      out.push({ p: m[1].split('.') });
      last = m.index + m[0].length;
    }
    if (last < s.length) out.push(s.slice(last));
    return out;
  };
  const compilar = (pai) => {
    const lista = [];
    pai.childNodes.forEach((n) => {
      if (n.nodeType === 3) {
        if (!n.data.trim()) return;
        lista.push({ t: 'txt', id: ++uid, partes: partes(n.data.replace(/\s+/g, ' ')) });
      } else if (n.nodeType === 1) {
        const tag = n.localName;
        if (tag === 'sc-for') lista.push({ t: 'for', id: ++uid, lista: partes(n.getAttribute('list'))[0].p, como: n.getAttribute('as'), filhos: compilar(n) });
        else if (tag === 'sc-if') lista.push({ t: 'if', id: ++uid, valor: partes(n.getAttribute('value'))[0].p, filhos: compilar(n) });
        else {
          const attrs = [], evs = [];
          for (const a of n.attributes) {
            if (a.name.startsWith('hint-')) continue;
            if (/^on[a-z]+$/i.test(a.name)) evs.push({ tipo: a.name.slice(2).toLowerCase(), p: partes(a.value)[0].p });
            else attrs.push({ nome: a.name, partes: partes(a.value) });
          }
          lista.push({ t: 'el', id: ++uid, tag, ns: n.namespaceURI, attrs, evs, filhos: compilar(n.content || n) });
        }
      }
    });
    return lista;
  };
  const pega = (esc, p) => { let v = esc; for (const k of p) { if (v == null) return undefined; v = v[k]; } return v; };
  const valor = (esc, ps) => {
    if (ps.length === 1 && typeof ps[0] !== 'string') return pega(esc, ps[0].p);
    let s = '';
    for (const x of ps) { if (typeof x === 'string') s += x; else { const v = pega(esc, x.p); if (v != null && v !== false) s += v; } }
    return s;
  };
  const gerar = (descs, esc, pre, out) => {
    for (const d of descs) {
      const k = pre + '/' + d.id;
      if (d.t === 'txt') {
        const v = valor(esc, d.partes);
        out.push({ k, txt: v == null ? '' : String(v) });
      } else if (d.t === 'if') {
        if (pega(esc, d.valor)) gerar(d.filhos, esc, k, out);
      } else if (d.t === 'for') {
        const itens = pega(esc, d.lista) || [];
        for (let i = 0; i < itens.length; i++) {
          const e2 = Object.create(esc);
          e2[d.como] = itens[i];
          gerar(d.filhos, e2, k + ':' + i, out);
        }
      } else {
        const attrs = {};
        for (const a of d.attrs) {
          const v = valor(esc, a.partes);
          if (v != null && v !== false) attrs[a.nome] = String(v);
        }
        const evs = {};
        for (const e of d.evs) {
          let tipo = e.tipo;
          if (tipo === 'change' && d.tag === 'input' && attrs.type !== 'file') tipo = 'input';
          const f = pega(esc, e.p);
          if (typeof f === 'function') evs[tipo] = f;
        }
        const filhos = [];
        gerar(d.filhos, esc, k, filhos);
        out.push({ k, tag: d.tag, ns: d.ns, attrs, evs, filhos });
      }
    }
    return out;
  };
  const criar = (v) => {
    if (v.txt != null) { const t = document.createTextNode(''); t.__k = v.k; return t; }
    const el = v.ns && v.ns !== 'http://www.w3.org/1999/xhtml' ? document.createElementNS(v.ns, v.tag) : document.createElement(v.tag);
    el.__k = v.k; el.__tag = v.tag; el.__a = {}; el.__h = {};
    return el;
  };
  const atualizar = (el, v) => {
    if (v.txt != null) { if (el.data !== v.txt) el.data = v.txt; return; }
    const velhos = el.__a;
    for (const n in v.attrs) {
      const val = v.attrs[n];
      if (n === 'value' && (v.tag === 'input' || v.tag === 'select' || v.tag === 'textarea')) {
        el.__v = val;
        if (v.attrs.type !== 'file' && el.value !== val) el.value = val;
        continue;
      }
      if (velhos[n] !== val) el.setAttribute(n, val);
    }
    for (const n in velhos) if (!(n in v.attrs)) el.removeAttribute(n);
    el.__a = v.attrs;
    for (const t in v.evs) {
      if (!el.__h[t]) el.addEventListener(t, (ev) => { const f = el.__h[t]; if (f) f(ev); });
      el.__h[t] = v.evs[t];
    }
    for (const t in el.__h) if (!(t in v.evs)) el.__h[t] = null;
    remendar(el, v.filhos);
  };
  const remendar = (pai, vs) => {
    const tem = new Map();
    for (let n = pai.firstChild; n; n = n.nextSibling) if (n.__k) tem.set(n.__k, n);
    let ref = pai.firstChild;
    while (ref && !ref.__k) ref = ref.nextSibling;
    for (const v of vs) {
      let n = tem.get(v.k);
      if (n && (v.txt != null ? n.nodeType !== 3 : n.__tag !== v.tag)) n = null;
      if (n) tem.delete(v.k); else n = criar(v);
      if (n === ref) { ref = ref.nextSibling; while (ref && !ref.__k) ref = ref.nextSibling; }
      else pai.insertBefore(n, ref);
      atualizar(n, v);
    }
    tem.forEach((n) => n.remove());
  };
  return { compilar, gerar, remendar };
})();

/* ------------------------------------------------------------------ dados fixos */
const DEFAULTS = { tzolakis: 'Q67228775', valverde: 'Q19509544', vuskovic: 'Q115162374', bednarek: 'Q16212492', grimaldo: 'Q921324', bellingham: 'Q66241169', rice: 'Q30007142', guler: 'Q108159340', yamal: 'Q113704154', mbappe: 'Q21621995', raphinha: 'Q28861547' };
const NOMES_INICIAIS = { tzolakis: 'Tzolakis', valverde: 'Valverde', vuskovic: 'Vušković', bednarek: 'Bednarek', grimaldo: 'Grimaldo', bellingham: 'Bellingham', rice: 'Rice', guler: 'Güler', yamal: 'Yamal', mbappe: 'Mbappé', raphinha: 'Raphinha' };
const FORM = {
  '442': { mbappe: [0.3, 0.08], raphinha: [0.7, 0.11], guler: [0.12, 0.4], yamal: [0.88, 0.4], bellingham: [0.36, 0.48], rice: [0.64, 0.55], grimaldo: [0.04, 0.74], bednarek: [0.35, 0.8], vuskovic: [0.65, 0.8], valverde: [0.96, 0.74], tzolakis: [0.5, 0.97] },
  '433': { guler: [0.12, 0.17], mbappe: [0.5, 0.08], yamal: [0.88, 0.17], bellingham: [0.2, 0.48], raphinha: [0.5, 0.4], rice: [0.8, 0.48], grimaldo: [0.04, 0.74], bednarek: [0.35, 0.8], vuskovic: [0.65, 0.8], valverde: [0.96, 0.74], tzolakis: [0.5, 0.97] },
  '4231': { mbappe: [0.5, 0.07], guler: [0.13, 0.29], raphinha: [0.5, 0.3], yamal: [0.87, 0.29], bellingham: [0.33, 0.55], rice: [0.67, 0.55], grimaldo: [0.04, 0.75], bednarek: [0.35, 0.8], vuskovic: [0.65, 0.8], valverde: [0.96, 0.75], tzolakis: [0.5, 0.97] },
  '352': { mbappe: [0.3, 0.08], raphinha: [0.7, 0.08], guler: [0.5, 0.32], grimaldo: [0.04, 0.5], yamal: [0.96, 0.5], bellingham: [0.28, 0.56], rice: [0.72, 0.56], bednarek: [0.18, 0.8], vuskovic: [0.5, 0.82], valverde: [0.82, 0.8], tzolakis: [0.5, 0.97] }
};
const FORMACOES = [['442', '4-4-2'], ['433', '4-3-3'], ['4231', '4-2-3-1'], ['352', '3-5-2']];
const PRESETS = [
  { id: 'eurao', name: 'Eurão', fundo: '#3b44e0', destaque: '#ff0058', texto: '#ffffff', titulo: '#ffffff' },
  { id: 'barcelona', name: 'Barcelona', fundo: '#0b3a82', destaque: '#a50044', texto: '#ffffff', titulo: '#edbb00' },
  { id: 'madrid', name: 'Madrid', fundo: '#f1efe9', destaque: '#d4a62a', texto: '#14224f', titulo: '#14224f' },
  { id: 'rio', name: 'Rio', fundo: '#141414', destaque: '#c8102e', texto: '#ffffff', titulo: '#ffffff' },
  { id: 'paris', name: 'Paris', fundo: '#0a2a5c', destaque: '#da291c', texto: '#ffffff', titulo: '#ffffff' }
];
const FONTS = {
  montserrat: { label: 'Montserrat', fam: "'Montserrat', sans-serif", css: 'Montserrat' },
  archivo: { label: 'Archivo', fam: "'Archivo', sans-serif", css: 'Archivo' },
  barlow: { label: 'Barlow Condensed', fam: "'Barlow Condensed', sans-serif", css: 'Barlow Condensed' },
  saira: { label: 'Saira Semi Condensed', fam: "'Saira Semi Condensed', sans-serif", css: 'Saira Semi Condensed' },
  outfit: { label: 'Outfit', fam: "'Outfit', sans-serif", css: 'Outfit' }
};
const SIZES = { ig: [540, 675, 'Instagram 4:5'], story: [540, 960, 'Story 9:16'], yt: [960, 540, 'YouTube 16:9'], sq: [540, 540, 'Quadrado 1:1'] };
const FATOR = 2;   // a imagem exportada tem o dobro do tamanho do editor: 1080 de largura (1920 no YouTube)
const EURAO_LOGO = '/img/eurao-logo.png';
const TABS = [['jogadores', 'Jogadores'], ['efeitos', 'Efeitos'], ['visual', 'Visual'], ['marca', 'Marca'], ['exportar', 'Exportar']];
const BANDEIRAS_ESPECIAIS = { 'gb-eng': 'Inglaterra', 'gb-sct': 'Escócia', 'gb-wls': 'País de Gales', 'gb-nir': 'Irlanda do Norte' };
const CODIGOS_PAISES = 'ad ae af ag ai al am ao ar as at au aw az ba bb bd be bf bg bh bi bj bm bn bo br bs bt bw by bz ca cd cf cg ch ci ck cl cm cn co cr cu cv cw cy cz de dj dk dm do dz ec ee eg er es et fi fj fk fm fo fr ga gb gd ge gf gh gi gl gm gn gp gq gr gt gu gw gy hk hn hr ht hu id ie il im in iq ir is it je jm jo jp ke kg kh ki km kn kp kr kw ky kz la lb lc li lk lr ls lt lu lv ly ma mc md me mg mk ml mm mn mo mq mr ms mt mu mv mw mx my mz na nc ne ng ni nl no np nz om pa pe pf pg ph pk pl pr ps pt pw py qa re ro rs ru rw sa sb sc sd se sg si sk sl sm sn so sr ss st sv sx sy sz tc td tg th tj tl tm tn to tr tt tv tw tz ua ug us uy uz va vc ve vg vi vn vu ws xk ye za zm zw'.split(' ');
const GUARDAR = ['preset', 'colors', 'customColors', 'customPitch', 'logoData', 'logoPal', 'logoXY', 'redes', 'logoTam', 'capitao', 'sel', 'fx', 'formation', 'pos', 'arrows', 'heats', 'order', 'swap', 'edits', 'font', 'pitch', 'size', 'show', 'logoPos', 'title', 'sub', 'yt', 'ig', 'tt'];
const NO_LINK = ['logoData', 'logoPal', 'sel'];
const CHAVE_SALVA = 'eurao-escalacao-v1';

const tira = (x) => (x || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const hex = (h) => { const n = parseInt(h.slice(1), 16); return [n >> 16, (n >> 8) & 255, n & 255]; };
const lum = (h) => { const c = hex(h).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; };
const mixBlack = (h, k) => '#' + hex(h).map((v) => Math.round(v * (1 - k)).toString(16).padStart(2, '0')).join('');
const limpo = (t) => (t && !/[|=\[\]{}<>]|https?:/.test(t) && t.length <= 40) ? t : '';
// nome comprido com espaço vai para duas linhas, quebrando só entre palavras
const duasLinhas = (s) => {
  s = (s || '').trim().replace(/\s+/g, ' ');
  if (s.length <= 11 || !s.includes(' ')) return s;
  const w = s.split(' ');
  let melhor = null;
  for (let i = 1; i < w.length; i++) {
    const a = w.slice(0, i).join(' '), b = w.slice(i).join(' ');
    const m = Math.max(a.length, b.length);
    if (!melhor || m < melhor[0]) melhor = [m, a + '\n' + b];
  }
  return melhor[1];
};
const TOP_PAISES = ['fr', 'es', 'gb-eng', 'pt', 'de', 'it', 'nl', 'br', 'ar'];
const iniciais = (n) => (n || '').replace(/\./g, '').split(' ').filter(Boolean).map((w) => w[0]).slice(0, 2).join('').toUpperCase();
const sigla = (n) => tira(n).replace(/[^a-z ]/g, '').split(' ').filter((w) => w.length > 2 && !['club', 'clube', 'futebol', 'football', 'esporte', 'sport', 'sociedade', 'associacao'].includes(w)).map((w) => w[0]).join('').slice(0, 3).toUpperCase() || tira(n).replace(/[^a-z]/g, '').slice(0, 3).toUpperCase();
const lerArquivo = (f) => new Promise((ok, erro) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = erro; r.readAsDataURL(f); });
const carregarImg = (src) => new Promise((ok, erro) => { const i = new Image(); i.onload = () => ok(i); i.onerror = erro; i.src = src; });
const ehToque = () => window.matchMedia && window.matchMedia('(pointer: coarse)').matches;

/* ------------------------------------------------------------------ a página */
class Escalacao {
  constructor() {
    this.inicial = {
      preset: 'eurao', colors: { fundo: '#3b44e0', destaque: '#ff0058', texto: '#ffffff', titulo: '#ffffff' },
      customColors: { fundo: '#3b44e0', destaque: '#ff0058', texto: '#ffffff', titulo: '#ffffff' },
      customPitch: { campo: '#2f6b4f', linhas: '#ffffff', padrao: 'listras' },
      logoData: null, logoPal: null, logoXY: { x: 0.8, y: 0.88 }, redes: 'simples', logoTam: 20, capitao: null,
      sel: 'raphinha', fx: { raphinha: 'crown', mbappe: 'fire', yamal: 'star', vuskovic: 'ice' },
      formation: '442', pos: {}, arrows: [], heats: [], order: [], swap: {}, edits: {},
      font: 'montserrat', pitch: 'gramado', size: 'ig', show: { foto: true, nome: true, escudo: true, bandeira: true },
      logoPos: 'campo', title: 'Time da temporada 2026/27 até aqui', sub: 'De acordo com o Eurão',
      yt: '@EuraoOficial', ig: '@EuraoOficial', tt: '@EuraoOficial'
    };
    this.state = Object.assign(JSON.parse(JSON.stringify(this.inicial)), {
      tab: 'jogadores', tool: 'move', drag: null, draft: null, query: '', db: null, dbErro: false, creditos: null,
      exportando: false, pronta: null, msg: '', clubeAberto: false, clubeBusca: '', linkCopiado: false, resetArmado: false, logoNovo: false,
      vw: window.innerWidth, vh: window.innerHeight
    });
    try { const salvo = JSON.parse(localStorage.getItem(CHAVE_SALVA) || 'null'); if (salvo) this.aplicar(salvo); } catch (e) { /* sem armazenamento */ }
  }
  aplicar(obj) {
    const ok = {};
    GUARDAR.forEach((k) => { if (obj[k] !== undefined) ok[k] = obj[k]; });
    if (!obj.v && ok.pitch === 'asfalto') ok.pitch = 'gramado';   // versão 1 tinha o asfalto como padrão
    if (ok.formation && !FORM[ok.formation]) delete ok.formation;
    if (ok.size && !SIZES[ok.size]) delete ok.size;
    if (ok.font && !FONTS[ok.font]) delete ok.font;
    Object.assign(this.state, ok);
  }
  setState(o) {
    Object.assign(this.state, o);
    this.agendar();
    if (GUARDAR.some((k) => k in o)) this.agendarSalvar();
  }
  agendar() {
    if (this._raf) return;
    this._raf = requestAnimationFrame(() => { this._raf = 0; this.desenhar(); });
  }
  agendarSalvar() {
    clearTimeout(this._salvar);
    this._salvar = setTimeout(() => this.salvar(), 500);
  }
  salvar() {
    const S = this.state, o = {};
    GUARDAR.forEach((k) => { o[k] = S[k]; });
    o.v = 2;
    try { localStorage.setItem(CHAVE_SALVA, JSON.stringify(o)); }
    catch (e) {
      // sem espaço: guarda sem as imagens enviadas
      o.logoData = null;
      o.edits = Object.fromEntries(Object.entries(o.edits || {}).map(([k, v]) => [k, Object.assign({}, v, { foto: undefined })]));
      try { localStorage.setItem(CHAVE_SALVA, JSON.stringify(o)); } catch (e2) { /* sem armazenamento */ }
    }
  }
  aviso(msg, ms) {
    clearTimeout(this._aviso);
    this.setState({ msg });
    this._aviso = setTimeout(() => this.setState({ msg: '' }), ms || 3200);
  }

  /* ---------- início */
  async iniciar() {
    this.raiz = document.getElementById('app');
    this.molde = Molde.compilar(document.getElementById('tpl').content);
    this.raiz.textContent = '';
    window.addEventListener('resize', () => {
      const w = window.innerWidth, h = window.innerHeight;
      // no celular, o teclado aberto encolhe a janela: a imagem não encolhe junto
      if (w < 960 && w === this.state.vw && h < this.state.vh) return;
      this.setState({ vw: w, vh: h });
    });
    document.addEventListener('pointerdown', (ev) => {
      if (this.state.clubeAberto && !(ev.target.closest && ev.target.closest('.combo'))) this.setState({ clubeAberto: false });
    });
    if (location.hash.startsWith('#e=')) {
      try {
        const obj = await this.decodificar(location.hash.slice(3));
        this.aplicar(obj);
        this.state.sel = this.state.sel || 'raphinha';
        this.salvar();
        this.aviso('Escalação aberta pelo link. As mudanças ficam só com você.');
      } catch (e) { this.aviso('Não foi possível abrir este link de escalação.'); }
      history.replaceState(null, '', location.pathname + location.search);
    }
    this.desenhar();
    const pega = (u) => fetch(u).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
    Promise.all([pega('dados/jogadores.json'), pega('dados/clubes.json')]).then(([jog, clubes]) => {
      const porId = {};
      jog.forEach((j) => { j._b = (' ' + tira(j.n + ' ' + (j.s || ''))).replace(/[^a-z0-9]+/g, ' '); porId[j.id] = j; });
      // popularidade de cada clube: soma da fama (páginas na Wikipédia) dos seus jogadores
      const pop = {};
      jog.forEach((j) => { if (j.c) pop[j.c] = (pop[j.c] || 0) + (j.f || 0); });
      const porNome = {};
      const listaClubes = [];
      Object.entries(clubes).sort((a, b) => (pop[b[0]] || 0) - (pop[a[0]] || 0)).forEach(([k, c]) => {
        if (!limpo(c.n)) return;
        // times de base e reservas não entram na lista
        if (/\b(u-?\d{2}|sub-?\d{2}|ii|b|reserves?|juniors?|youth)$/i.test(tira(c.nome || c.n)) || /\bu-?\d{2}\b/i.test(c.n)) return;
        // o mesmo clube vindo de duas fontes ("Man City" e "Manchester City"): fica o mais popular
        const base = (x) => tira(x).replace(/[^a-z0-9 ]+/g, ' ').split(' ').filter((w) => w && !['fc', 'cf', 'afc', 'sc', 'ac', 'ec', 'cr', 'se', 'fk', 'sk', 'club', 'clube', 'de', 'futebol', 'football', 'calcio', 'ssc'].includes(w)).join(' ');
        const bases = [base(c.n), base(c.nome || '')].filter(Boolean);
        if (bases.some((x) => porNome['~' + x])) return;
        bases.forEach((x) => { porNome['~' + x] = k; });
        const chave = tira(c.n);
        if (porNome[chave]) return;
        porNome[chave] = k;
        if (c.nome && !porNome[tira(c.nome)]) porNome[tira(c.nome)] = k;
        const nomes = [tira(c.n), tira(c.nome || '')].filter(Boolean);
        const palavras = (nomes.join(' ').replace(/[^a-z0-9]+/g, ' ')).split(' ').filter(Boolean);
        listaClubes.push({ k, n: c.n, e: c.e, nomes, palavras });
      });
      this.setState({ db: { jog, porId, clubes, porNome, listaClubes } });
    }).catch(() => this.setState({ dbErro: true }));
  }
  carregarCreditos() {
    if (this.state.creditos || this._pedindoCreditos) return;
    this._pedindoCreditos = true;
    fetch('dados/creditos.json').then((r) => r.json()).then((c) => this.setState({ creditos: c })).catch(() => { this._pedindoCreditos = false; });
  }
  desenhar() {
    const vals = this.renderVals();
    Molde.remendar(this.raiz, Molde.gerar(this.molde, vals, '', []));
    // listas fixas (países) entram uma vez, fora do molde
    this.raiz.querySelectorAll('select[data-fill="paises"]').forEach((sel) => {
      if (!sel.__cheio) {
        sel.__cheio = true;
        const dn = (() => { try { return new Intl.DisplayNames(['pt-BR'], { type: 'region' }); } catch (e) { return null; } })();
        const nomes = CODIGOS_PAISES.map((c) => [c, dn ? dn.of(c.toUpperCase()) : c.toUpperCase()]).concat(Object.entries(BANDEIRAS_ESPECIAIS));
        nomes.forEach((x) => { if (x[0] === 'nl') x[1] = 'Holanda'; });
        nomes.sort((a, b) => a[1].localeCompare(b[1], 'pt-BR'));
        const vazio = document.createElement('option'); vazio.value = ''; vazio.textContent = 'Sem bandeira'; sel.appendChild(vazio);
        const grupo = (rotulo, lista) => {
          const g = document.createElement('optgroup'); g.label = rotulo;
          lista.forEach(([c, n]) => { const o = document.createElement('option'); o.value = c; o.textContent = n; g.appendChild(o); });
          sel.appendChild(g);
        };
        grupo('Mais comuns', nomes.filter((x) => TOP_PAISES.includes(x[0])));
        grupo('Todos os outros', nomes.filter((x) => !TOP_PAISES.includes(x[0])));
      }
      if (sel.__v != null && sel.value !== sel.__v) sel.value = sel.__v;
    });
  }

  /* ---------- logo do canal: paleta de cores */
  paleta(img) {
    const N = 48;
    const cv = document.createElement('canvas');
    cv.width = N; cv.height = N;
    const g = cv.getContext('2d');
    const k = Math.min(N / img.width, N / img.height) || 1;
    const w = Math.max(1, Math.round(img.width * k)), h = Math.max(1, Math.round(img.height * k));
    g.drawImage(img, 0, 0, w, h);
    let d;
    try { d = g.getImageData(0, 0, w, h).data; } catch (e) { return null; }
    const cont = {};
    let tot = 0;
    for (let i = 0; i < d.length; i += 4) {
      if (d[i + 3] < 200) continue;
      tot++;
      const key = (d[i] >> 4) + ',' + (d[i + 1] >> 4) + ',' + (d[i + 2] >> 4);
      cont[key] = (cont[key] || 0) + 1;
    }
    const cores = Object.entries(cont).filter((e) => e[1] >= tot * 0.01).sort((a, b) => b[1] - a[1]).map((e) => e[0].split(',').map((x) => Number(x) * 16 + 8));
    const hx = (c) => '#' + c.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('');
    const sat = (c) => { const mx = Math.max(c[0], c[1], c[2]), mn = Math.min(c[0], c[1], c[2]); return mx ? (mx - mn) / mx : 0; };
    const lu = (c) => (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255;
    const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
    const vivas = cores.filter((c) => sat(c) > 0.28 && lu(c) > 0.06 && lu(c) < 0.92);
    const fundo = vivas[0] || (cores.length && lu(cores[0]) > 0.5 ? [18, 20, 28] : [242, 240, 235]);
    let dest = vivas.find((c) => dist(c, fundo) > 110);
    if (!dest) dest = vivas.length ? (lu(fundo) < 0.35 ? fundo.map((v) => v + (255 - v) * 0.45) : fundo.map((v) => v * 0.55)) : (lu(fundo) < 0.5 ? [255, 255, 255] : [20, 20, 20]);
    return { fundo: hx(fundo), destaque: hx(dest), texto: lu(dest) > 0.55 ? '#111111' : '#ffffff', titulo: lu(fundo) > 0.55 ? '#111111' : '#ffffff' };
  }
  async lerLogo(f) {
    if (!f || !/^image\//.test(f.type || '')) return;
    try {
      let src = await lerArquivo(f);
      const img = await carregarImg(src);
      // logo muito grande vira um PNG de até 600 px, para caber no armazenamento do navegador
      if (!/svg/.test(f.type) && Math.max(img.width, img.height) > 600) {
        const k = 600 / Math.max(img.width, img.height);
        const cv = document.createElement('canvas');
        cv.width = Math.round(img.width * k); cv.height = Math.round(img.height * k);
        cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height);
        src = cv.toDataURL('image/png');
      }
      this.setState({ logoData: src, logoPal: this.paleta(img) || null, logoNovo: true });
      clearTimeout(this._novo);
      this._novo = setTimeout(() => this.setState({ logoNovo: false }), 5200);
    } catch (e) { this.aviso('Não foi possível ler esse arquivo de logo.'); }
  }
  /* foto enviada pelo usuário: quadrado de 256 px, puxado para o alto (onde costuma estar o rosto) */
  async lerFoto(f, slot) {
    if (!f || !/^image\//.test(f.type || '')) return;
    try {
      const img = await carregarImg(await lerArquivo(f));
      const lado = Math.min(img.width, img.height);
      const x0 = (img.width - lado) / 2;
      const y0 = img.height > img.width ? Math.min(img.height - lado, img.height * 0.06) : 0;
      const cv = document.createElement('canvas');
      cv.width = cv.height = 256;
      cv.getContext('2d').drawImage(img, x0, y0, lado, lado, 0, 0, 256, 256);
      const ed = Object.assign({}, this.state.edits[slot], { foto: cv.toDataURL('image/jpeg', 0.86) });
      this.setState({ edits: Object.assign({}, this.state.edits, { [slot]: ed }) });
    } catch (e) { this.aviso('Não foi possível ler essa foto.'); }
  }

  /* ---------- link para compartilhar */
  async codificar() {
    const S = this.state, o = {};
    GUARDAR.filter((k) => !NO_LINK.includes(k)).forEach((k) => { o[k] = S[k]; });
    o.edits = Object.fromEntries(Object.entries(S.edits || {}).map(([k, v]) => [k, Object.fromEntries(Object.entries(v).filter(([kk]) => kk !== 'foto'))]));
    if (S.preset === 'logo') { o.preset = 'custom'; o.customColors = Object.assign({}, S.colors); }
    if (S.pitch === 'logo') o.pitch = 'gramado';
    o.v = 2;
    const bytes = new TextEncoder().encode(JSON.stringify(o));
    const b64 = (u8) => { let s = ''; for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000)); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); };
    if (window.CompressionStream) {
      try {
        const cs = new Blob([bytes]).stream().pipeThrough(new CompressionStream('deflate-raw'));
        return 'z' + b64(new Uint8Array(await new Response(cs).arrayBuffer()));
      } catch (e) { /* segue sem compressão */ }
    }
    return 'j' + b64(bytes);
  }
  async decodificar(code) {
    const bin = atob(code.slice(1).replace(/-/g, '+').replace(/_/g, '/'));
    let bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
    if (code[0] === 'z') {
      const ds = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw'));
      bytes = new Uint8Array(await new Response(ds).arrayBuffer());
    }
    return JSON.parse(new TextDecoder().decode(bytes));
  }
  async copiarLink() {
    const url = location.origin + location.pathname + '#e=' + await this.codificar();
    try {
      if (ehToque() && navigator.share) { await navigator.share({ title: 'Minha escalação', url }); return; }
      await navigator.clipboard.writeText(url);
      this.setState({ linkCopiado: true });
      setTimeout(() => this.setState({ linkCopiado: false }), 2500);
    } catch (e) {
      if (e && e.name === 'AbortError') return;
      window.prompt('Copie o link:', url);
    }
  }

  /* ---------- exportar a imagem */
  async paraDataURL(url) {
    if (!url || url.startsWith('data:')) return url;
    this._cacheImg = this._cacheImg || new Map();
    if (!this._cacheImg.has(url)) {
      this._cacheImg.set(url, fetch(url).then((r) => { if (!r.ok) throw new Error(r.status); return r.blob(); }).then((b) => lerArquivo(b)));
    }
    return this._cacheImg.get(url);
  }
  async fontesEmbutidas(familias) {
    if (!this._manifesto) this._manifesto = fetch('fontes/fontes.json').then((r) => r.json());
    const lista = (await this._manifesto).filter((f) => familias.includes(f.familia));
    const regras = await Promise.all(lista.map(async (f) => {
      const d = await this.paraDataURL('fontes/' + f.arquivo);
      return "@font-face{font-family:'" + f.familia + "';font-style:" + f.estilo + ';font-weight:' + f.peso + ';' + (f.largura ? 'font-stretch:' + f.largura + ';' : '') + "src:url(" + d + ") format('woff2');unicode-range:" + f.faixa + '}';
    }));
    return regras.join('\n');
  }
  async gerarImagem() {
    const S = this.state;
    const [W, H] = SIZES[S.size];
    if (document.fonts && document.fonts.ready) await document.fonts.ready;
    const palco = document.getElementById('palco');
    const copia = palco.cloneNode(true);
    copia.removeAttribute('id');
    copia.style.transform = 'none';
    copia.style.boxShadow = 'none';
    copia.style.cursor = 'default';
    copia.querySelectorAll('[data-ring]').forEach((el) => { el.style.outline = 'none'; });
    await Promise.all([...copia.querySelectorAll('img')].map(async (img) => {
      try { img.setAttribute('src', await this.paraDataURL(img.getAttribute('src'))); }
      catch (e) { img.remove(); }
    }));
    const fontes = await this.fontesEmbutidas(['Archivo', FONTS[S.font].css]);
    // animações paradas: cada brasa, floco e bolha fica no ponto em que o atraso dela a deixa
    const css = document.getElementById('css-palco').textContent + '\n*{animation-play-state:paused!important}\n' + fontes;
    const caixa = document.createElementNS('http://www.w3.org/1999/xhtml', 'div');
    caixa.setAttribute('style', 'width:' + W + 'px;height:' + H + 'px;transform:scale(' + FATOR + ');transform-origin:0 0;');
    const estilo = document.createElementNS('http://www.w3.org/1999/xhtml', 'style');
    estilo.textContent = css;
    caixa.appendChild(estilo);
    caixa.appendChild(copia);
    const xhtml = new XMLSerializer().serializeToString(caixa);
    const WW = W * FATOR, HH = H * FATOR;
    const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="' + WW + '" height="' + HH + '"><foreignObject x="0" y="0" width="' + WW + '" height="' + HH + '">' + xhtml + '</foreignObject></svg>';
    const img = await carregarImg('data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg));
    const cv = document.createElement('canvas');
    cv.width = WW; cv.height = HH;
    const g = cv.getContext('2d');
    // o Safari às vezes ainda não pintou as imagens internas na primeira vez: desenha de novo
    g.drawImage(img, 0, 0, WW, HH);
    await new Promise((r) => setTimeout(r, 120));
    g.clearRect(0, 0, WW, HH);
    g.drawImage(img, 0, 0, WW, HH);
    return new Promise((ok, erro) => cv.toBlob((b) => (b ? ok(b) : erro(new Error('sem imagem'))), 'image/png'));
  }
  async exportar() {
    if (this.state.exportando) return;
    this.setState({ exportando: true, sel: this.state.sel });
    try {
      const blob = await this.gerarImagem();
      const nome = 'escalacao-' + (tira(this.state.title).replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 40) || 'eurao') + '.png';
      const arq = new File([blob], nome, { type: 'image/png' });
      if (ehToque()) {
        // no celular a imagem abre numa janela: dá para segurar e salvar, compartilhar ou baixar
        if (this.state.pronta) URL.revokeObjectURL(this.state.pronta.url);
        this.setState({ pronta: { url: URL.createObjectURL(blob), nome, arq, share: !!(navigator.canShare && navigator.canShare({ files: [arq] })) } });
      } else {
        this.baixar(blob, nome);
        this.aviso('Imagem baixada: ' + nome);
      }
    } catch (e) {
      console.error(e);
      this.aviso('Não foi possível gerar a imagem. Tente de novo ou use outro navegador.', 5000);
    }
    this.setState({ exportando: false });
  }
  baixar(blob, nome) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = nome;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  }

  /* ao trocar de aba com a página rolada, volta ao começo da aba (logo abaixo da imagem fixa) */
  irParaAbas() {
    requestAnimationFrame(() => {
      const abas = this.raiz.querySelector('.abas'), painel = this.raiz.querySelector('.painel');
      if (!abas || !painel) return;
      const alvo = painel.getBoundingClientRect().top + window.scrollY - parseFloat(abas.style.top || '0');
      if (window.scrollY > alvo) window.scrollTo(0, alvo);
    });
  }

  /* ---------- o que o molde mostra */
  renderVals() {
    const S = this.state;
    const set = (o) => this.setState(o);
    const C = S.colors;
    const light = lum(C.fundo) > 0.45;
    const grid = light ? 'rgba(0,0,0,0.07)' : 'rgba(255,255,255,0.08)';
    const bgImage = 'linear-gradient(' + grid + ' 1px, transparent 1px), linear-gradient(90deg, ' + grid + ' 1px, transparent 1px), radial-gradient(ellipse 80% 55% at 50% 28%, rgba(255,255,255,' + (light ? '0.5' : '0.2') + '), transparent 70%)';
    const F = FONTS[S.font] || FONTS.montserrat;

    // Tamanho da imagem e disposição
    const [W, H] = SIZES[S.size];
    const wide = W > H;
    const celular = S.vw < 960;
    const availW = celular ? S.vw - 16 : S.vw - 400 - 48;
    const availH = celular ? Math.round(S.vh * 0.5) - 16 : S.vh - 61 - 48;
    const scale = Math.max(0.2, Math.min(availW / W, availH / H, 1.4));
    const boxW = Math.round(W * scale), boxH = Math.round(H * scale);
    const title = (S.title || '').trim(), sub = (S.sub || '').trim();
    const story = S.size === 'story';
    // Story: o topo e o rodapé ficam livres, porque o Instagram cobre essas faixas com nome, barra e resposta
    const SAFE_T = story ? 104 : 20, SAFE_B = story ? 132 : 0;
    const handles = [['yt', S.yt], ['ig', S.ig], ['tt', S.tt]].filter((h) => (h[1] || '').trim()).map((h) => ({ yt: h[0] === 'yt', ig: h[0] === 'ig', tt: h[0] === 'tt', text: h[1] }));
    const faixa = S.redes === 'faixa';
    const bandH = faixa ? 38 : 24, bandBottom = story ? SAFE_B : (faixa ? 0 : 10);
    const titlePx = wide ? 44 : story ? 42 : 36, titleMax = wide ? 360 : 500, subPx = story ? 15 : 13;
    let lines = 0;
    if (title) {
      lines = 1;
      try {
        if (!this._ctx) this._ctx = document.createElement('canvas').getContext('2d');
        this._ctx.font = '900 ' + titlePx + 'px "' + F.css + '", sans-serif';
        const larg = this._ctx.measureText(title.toUpperCase()).width;
        lines = Math.min(wide ? 4 : 2, Math.max(1, Math.ceil(larg / titleMax)));
      } catch (e) { lines = Math.min(wide ? 4 : 2, Math.ceil(title.length / 14)); }
    }
    const hdrH = lines * titlePx * 0.98 + (sub ? (title ? 12 : 0) + subPx + 9 : 0);
    let pt, pb, cx, tw, bw, hdrTop, hdrLeft, hdrWidth;
    if (wide) {
      hdrLeft = 48; hdrWidth = 360; hdrTop = Math.max(24, (H - hdrH - (handles.length ? 30 + handles.length * 34 + (faixa ? 24 : 0) : 0)) / 2);
      pt = 84; pb = H - 30; bw = Math.min(270, (pb - pt) / 1.72); tw = bw * 0.6; cx = W - 36 - bw;
    } else {
      // O campo mantém a proporção; sobra de espaço vai para cima e para baixo
      hdrLeft = 20; hdrWidth = W - 40; hdrTop = SAFE_T;
      const hdrBottom = (title || sub) ? hdrTop + hdrH : SAFE_T - 20;
      const top = hdrBottom + 52, bottom = handles.length ? H - bandBottom - bandH - 22 : H - SAFE_B - 34, avail = bottom - top;
      bw = Math.min(W / 2 - 22, avail / 2.15); tw = bw * 0.6;
      const usePh = Math.min(avail, bw * 2.15 * 1.08);
      const extra = (avail - usePh) / 2;
      hdrTop += extra; pt = top + extra; pb = pt + usePh; cx = W / 2;
    }
    const ph = pb - pt;
    // tamanho dos jogadores: acompanha a largura do campo, mas também a altura (no YouTube o campo é baixo)
    const ps = Math.max(0.72, Math.min(1.25, Math.min(bw, ph / 2.3) / 200));
    const P = (u, v) => [Math.round((cx + (u - 0.5) * 2 * (tw + (bw - tw) * v)) * 10) / 10, Math.round((pt + v * ph) * 10) / 10];
    const line = (pts) => pts.map((p, i) => (i ? 'L' : 'M') + P(p[0], p[1]).join(' ')).join(' ');
    const ellipse = (cu, cv, ru, rv, keep) => { const pts = []; for (let i = 0; i <= 48; i++) { const a = (i / 48) * Math.PI * 2; const p = [cu + ru * Math.cos(a), cv + rv * Math.sin(a)]; if (!keep || keep(p)) pts.push(p); } return pts.length > 1 ? line(pts) : ''; };
    const pitchPath = line([[0, 0], [1, 0], [1, 1], [0, 1]]) + ' Z';
    const slabPath = 'M' + (cx - bw) + ' ' + pb + ' L' + (cx + bw) + ' ' + pb + ' L' + (cx + bw) + ' ' + (pb + 10) + ' L' + (cx - bw) + ' ' + (pb + 10) + ' Z';
    const pitchLines = [
      line([[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]), line([[0, 0.5], [1, 0.5]]), ellipse(0.5, 0.5, 0.135, 0.087),
      line([[0.2, 0], [0.2, 0.157], [0.8, 0.157], [0.8, 0]]), line([[0.365, 0], [0.365, 0.052], [0.635, 0.052], [0.635, 0]]),
      line([[0.2, 1], [0.2, 0.843], [0.8, 0.843], [0.8, 1]]), line([[0.365, 1], [0.365, 0.948], [0.635, 0.948], [0.635, 1]]),
      ellipse(0.5, 0.105, 0.135, 0.087, (p) => p[1] > 0.157), ellipse(0.5, 0.895, 0.135, 0.087, (p) => p[1] < 0.843)
    ].join(' ');
    const PITCH = {
      asfalto: { label: 'Asfalto', fill: '#3e3f44', slab: '#1c1c1f', line: 'rgba(255,255,255,0.85)', tex: 0.16 },
      gramado: { label: 'Gramado', fill: '#2f7d3b', slab: '#1b4a23', line: 'rgba(255,255,255,0.85)', tex: 0.05, padrao: 'listras', alt: '#2a7035' },
      esquema: { label: 'Cor do esquema', fill: mixBlack(C.fundo, 0.45), slab: mixBlack(C.fundo, 0.7), line: 'rgba(255,255,255,0.8)', tex: 0.1 },
      noite: { label: 'Noite', fill: '#0e1628', slab: '#070b15', line: 'rgba(150,195,255,0.7)', tex: 0.1 },
      custom: { label: 'Personalizar', fill: S.customPitch.campo, slab: mixBlack(S.customPitch.campo, 0.55), line: S.customPitch.linhas, tex: 0, padrao: S.customPitch.padrao, alt: mixBlack(S.customPitch.campo, 0.12) }
    };
    if (S.logoPal) PITCH.logo = { label: 'Do logo', fill: mixBlack(S.logoPal.fundo, 0.35), slab: mixBlack(S.logoPal.fundo, 0.7), line: 'rgba(255,255,255,0.85)', tex: 0, padrao: 'listras', alt: mixBlack(S.logoPal.fundo, 0.45) };
    const ORDEM_CAMPOS = ['asfalto', 'gramado', 'esquema', 'noite'].concat(S.logoPal ? ['logo'] : [], ['custom']);
    const pst = PITCH[S.pitch] || PITCH.gramado;
    const quad = (u0, v0, u1, v1) => line([[u0, v0], [u1, v0], [u1, v1], [u0, v1]]) + ' Z';
    const stripes = [];
    if (pst.padrao === 'listras') for (let i = 1; i < 12; i += 2) stripes.push({ d: quad(0, i / 12, 1, (i + 1) / 12), fill: pst.alt });
    if (pst.padrao === 'colunas') for (let j = 1; j < 10; j += 2) stripes.push({ d: quad(j / 10, 0, (j + 1) / 10, 1), fill: pst.alt });
    if (pst.padrao === 'xadrez') for (let i = 0; i < 12; i++) for (let j = 0; j < 8; j++) if ((i + j) % 2) stripes.push({ d: quad(j / 8, i / 12, (j + 1) / 8, (i + 1) / 12), fill: pst.alt });
    const spot = P(0.5, 0.5);

    // Posições arrastadas ficam em frações do campo, para sobreviver às trocas de tamanho e título
    const toImg = (ev) => { const b = document.getElementById('palco').getBoundingClientRect(); return [(ev.clientX - b.left) * W / b.width, (ev.clientY - b.top) * H / b.height]; };
    const toUV = (x, y) => { const v = Math.max(0, Math.min(1, (y - pt) / ph)); const half = tw + (bw - tw) * v; return [Math.max(-0.05, Math.min(1.05, (x - cx) / (2 * half) + 0.5)), v]; };
    const halfAt = (v) => tw + (bw - tw) * v;
    const toUVlivre = (x, y) => { const v = (y - pt) / ph; return [(x - cx) / (2 * halfAt(v)) + 0.5, v]; };
    const doCampo = (uv) => { const p = P(uv[0], uv[1]); return { x: p[0], y: p[1] }; };
    const curve = (a) => { const mx = (a.x1 + a.x2) / 2, my = (a.y1 + a.y2) / 2, dx = a.x2 - a.x1, dy = a.y2 - a.y1; return 'M' + a.x1 + ' ' + a.y1 + ' Q' + (mx - dy * 0.2) + ' ' + (my + dx * 0.2) + ' ' + a.x2 + ' ' + a.y2; };
    const drawing = ['run', 'pass', 'heat'].includes(S.tool);
    const show = S.show;
    const DB = S.db;
    const rotulo = (j) => {
      if (j.b === 'br' || j.b === 'pt' || !/\s/.test(j.n)) return j.n;
      const w = j.n.split(/\s+/);
      const ult = w[w.length - 1].toLowerCase();
      return (['junior', 'júnior', 'jr', 'jr.', 'filho', 'neto'].includes(ult) && w.length > 1) ? w.slice(-2).join(' ') : w[w.length - 1];
    };
    // Quem está em cada posição: jogador do banco (trocado ou padrão) + edições do usuário
    const ficha = (slot) => {
      const sw = S.swap[slot];
      const custom = sw === 'custom' || sw === 'vazio';
      const real = !custom && DB ? DB.porId[sw || DEFAULTS[slot]] || null : null;
      const ed = S.edits[slot] || {};
      const nomeAuto = sw === 'vazio' ? '' : custom ? 'Jogador' : real && limpo(real.n) ? rotulo(real) : (!sw ? NOMES_INICIAIS[slot] : '');
      const nome = ed.n != null ? ed.n : nomeAuto;
      let clube = null;
      if (ed.clube) {
        if (ed.clube.k && DB && DB.clubes[ed.clube.k]) clube = Object.assign({ k: ed.clube.k }, DB.clubes[ed.clube.k]);
        else if (ed.clube.n) clube = { n: ed.clube.n, tla: sigla(ed.clube.n), cores: [C.destaque, C.texto] };
      } else if (real && real.c && DB.clubes[real.c] && limpo(DB.clubes[real.c].n)) clube = Object.assign({ k: real.c }, DB.clubes[real.c]);
      const aposentado = !ed.clube && !!(real && real.ap && !clube);
      const bandeira = ed.b !== undefined ? ed.b : real ? real.b : null;
      const foto = ed.foto || (real && real.r ? 'rostos/' + real.r + '.webp' : null);
      const vazio = sw === 'vazio' && !Object.keys(ed).length;
      return { vazio, real, custom, ed, nome, nomeAuto, clube, aposentado, bandeira, foto, fotoCommons: !ed.foto && real && real.r ? real : null };
    };
    const slots = Object.keys(FORM[S.formation]);
    const fichas = {};
    slots.forEach((s) => { fichas[s] = ficha(s); });
    const players = slots.map((id) => {
      const uv = S.pos[id] || FORM[S.formation][id];
      const [x, y] = P(uv[0], uv[1]);
      const f = fichas[id];
      const e = S.fx[id] || 'none';
      const cl = f.clube ? [f.clube.cores[0], '#ffffff', f.clube.cores[1] || '#ffffff'] : [C.destaque, C.texto, '#ffffff'];
      const nomeVis = (f.nome || '').trim();
      return {
        showFace: show.foto && !!f.foto, face: f.foto || '',
        showRetired: show.escudo && f.aposentado,
        showCrest: show.escudo && !!(f.clube && f.clube.e), crest: f.clube && f.clube.e ? 'escudos/' + f.clube.e + '.webp' : '',
        showBadge: show.escudo && !!f.clube && !f.clube.e && !f.aposentado,
        flag: f.bandeira ? 'bandeiras/' + f.bandeira + '.webp' : '', showFlag: show.bandeira && !!f.bandeira,
        name: duasLinhas(nomeVis), nameAria: nomeVis || 'jogador', club: f.clube ? f.clube.tla : '', initials: iniciais(nomeVis || f.nomeAuto) || '?',
        wrapMin: show.nome && nomeVis ? '56px' : '10px', left: (x - 52) + 'px', top: (y - 71) + 'px', scale: ps,
        shirt: cl[0] === '#ffffff' ? '#eceff4' : cl[0], badgeBg: cl[0], badgeInk: cl[1], badgeRing: cl[2],
        showInitials: !f.vazio && !(show.foto && f.foto), showEmpty: f.vazio, showName: show.nome && !!nomeVis,
        initialsBg: C.destaque, initialsInk: C.texto, labelBg: C.destaque, labelInk: C.texto, font: F.fam,
        bandColor: C.destaque, bandDark: mixBlack(C.destaque, 0.35), bandInk: C.texto,
        fire: e === 'fire', ice: e === 'ice', frontIce: e === 'ice', fish: e === 'fish', wall: e === 'wall', goat: e === 'goat', wand: e === 'wand', hat: e === 'hat', crown: e === 'crown', star: e === 'star', captain: S.capitao === id,
        ring: S.sel === id && !S.exportando ? '2px dashed ' + (light ? '#14224f' : '#ffffff') : '0 solid transparent',
        cursor: drawing ? 'crosshair' : 'grab', pe: drawing ? 'none' : 'auto',
        down: (ev) => { ev.stopPropagation(); if (this.state.tool !== 'move') return; const [px, py] = toImg(ev); set({ sel: id, drag: id, dragOff: [px - x, py - y] }); },
        pick: () => set({ sel: id, clubeAberto: false, tab: ['jogadores', 'efeitos'].includes(this.state.tab) ? this.state.tab : 'jogadores' })
      };
    });

    // Busca
    const q = tira(S.query || '').replace(/[^a-z0-9 ]+/g, ' ').trim();
    const partes = q ? q.split(/\s+/) : [];
    const hits = DB && partes.length ? DB.jog.filter((j) => partes.every((w) => j._b.includes(' ' + w))).slice(0, 8) : [];
    const results = hits.map((j) => {
      const c = j.c && DB.clubes[j.c];
      return { name: j.n, pos: j.p || '', initials: iniciais(j.n), club: (c && limpo(c.n)) || (j.ap ? 'Aposentado' : ''),
        hasFace: !!j.r, face: j.r ? 'rostos/' + j.r + '.webp' : '',
        pick: () => {
          const edits = Object.assign({}, this.state.edits); delete edits[this.state.sel];
          set({ swap: Object.assign({}, this.state.swap, { [this.state.sel]: j.id }), edits, query: '' });
        } };
    });

    // Jogador selecionado e edição
    const selF = fichas[S.sel] || fichas[slots[0]];
    const editarClube = (c) => {
      const slot = this.state.sel;
      const ed = Object.assign({}, this.state.edits[slot], { clube: c ? { k: c.k } : { n: '' } });
      this.setState({ edits: Object.assign({}, this.state.edits, { [slot]: ed }), clubeAberto: false });
    };
    const editar = (mud) => {
      const slot = this.state.sel;
      const ed = Object.assign({}, this.state.edits[slot], mud);
      Object.keys(ed).forEach((k) => { if (ed[k] === undefined) delete ed[k]; });
      const edits = Object.assign({}, this.state.edits, { [slot]: ed });
      if (!Object.keys(ed).length) delete edits[slot];
      set({ edits });
    };
    // Lista de clubes: os mais populares primeiro; só os que começam com o que foi digitado
    let clubeOpcoes = [];
    if (S.clubeAberto && DB) {
      const b = tira(S.clubeBusca || '').trim();
      const escolher = (c) => () => { editarClube(c); };
      let achados;
      if (!b) achados = DB.listaClubes.slice(0, 80);
      else {
        achados = DB.listaClubes.filter((c) => c.nomes.some((n) => n.startsWith(b)));
        if (b.length >= 3) achados = achados.concat(DB.listaClubes.filter((c) => !achados.includes(c) && c.palavras.some((w) => w.startsWith(b))));
        achados = achados.slice(0, 80);
      }
      clubeOpcoes = achados.map((c) => ({ n: c.n, temEscudo: !!c.e, escudo: c.e ? 'escudos/' + c.e + '.webp' : '', pick: escolher(c) }));
      if (!b) clubeOpcoes.unshift({ n: 'Sem clube', temEscudo: false, escudo: '', pick: escolher(null) });
    }
    const credits = S.creditos ? slots.map((s) => {
      const j = fichas[s].fotoCommons;
      const c = j && S.creditos[j.id];
      return c ? { name: j.n, author: c[1] || 'autor não informado', license: c[2] || 'licença no Commons', url: c[3] } : null;
    }).filter(Boolean) : [];
    if (S.tab === 'exportar' && !S.creditos) setTimeout(() => this.carregarCreditos(), 0);
    const temCommons = show.foto && slots.some((s) => fichas[s].fotoCommons);

    const opt = (list, cur, key) => list.map(([id, label]) => ({ label, on: cur === id ? 'on' : '', pick: () => set({ [key]: id }) }));
    const TOGGLES = [['foto', 'Foto'], ['nome', 'Nome'], ['escudo', 'Escudo do clube'], ['bandeira', 'Bandeira do país']];
    const setColor = (k) => (ev) => { const cc = Object.assign({}, this.state.customColors, { [k]: ev.target.value }); set({ preset: 'custom', customColors: cc, colors: cc }); };
    const presetRow = (p, active) => ({ name: p.name, sw1: p.fundo, sw2: p.destaque, sw3: p.titulo, bg: active ? 'rgba(255,255,255,0.08)' : 'transparent', border: active ? 'rgba(255,255,255,0.6)' : 'rgba(255,255,255,0.12)', cls: '' });
    const presets = PRESETS.map((p) => Object.assign(presetRow(p, p.id === S.preset), { pick: () => set({ preset: p.id, colors: { fundo: p.fundo, destaque: p.destaque, texto: p.texto, titulo: p.titulo } }) }));
    if (S.logoPal) presets.push(Object.assign(presetRow(Object.assign({ name: 'Do logo' }, S.logoPal), S.preset === 'logo'), { cls: S.logoNovo ? 'novo' : '', pick: () => set({ preset: 'logo', colors: Object.assign({}, this.state.logoPal) }) }));
    const CC = S.customColors;
    presets.push(Object.assign(presetRow({ name: 'Personalizar', fundo: CC.fundo, destaque: CC.destaque, titulo: CC.titulo }, S.preset === 'custom'), { sw1: 'conic-gradient(#ff0058, #ffd23f, #00ff99, #00c7fe, #0d3dff, #ff0058)', pick: () => set({ preset: 'custom', colors: Object.assign({}, this.state.customColors) }) }));
    const setPitch = (k) => (ev) => set({ pitch: 'custom', customPitch: Object.assign({}, this.state.customPitch, { [k]: ev.target.value }) });
    const setPadrao = (k) => () => set({ pitch: 'custom', customPitch: Object.assign({}, this.state.customPitch, { padrao: k }) });
    const clampUV = (uv) => [Math.max(0.02, Math.min(0.98, uv[0])), Math.max(0.04, Math.min(0.99, uv[1]))];
    const [WX, HX] = [W * FATOR, H * FATOR];

    return {
      fundo: C.fundo, destaque: C.destaque, texto: C.texto, titulo: C.titulo, bgImage,
      gW: W + 'px', gH: H + 'px', gWn: W, gHn: H, viewBox: '0 0 ' + W + ' ' + H, scale, boxW: boxW + 'px', boxH: boxH + 'px',
      abasTop: celular ? (boxH + 17) + 'px' : '0px',
      pitchPath, slabPath, pitchLines, pitchFill: pst.fill, slabFill: pst.slab, lineColor: pst.line, texture: pst.tex, stripes,
      spotX: spot[0], spotY: spot[1], spotLeft: spot[0] + 'px', spotTop: spot[1] + 'px',
      subSize: subPx + 'px', bandBottom: bandBottom + 'px', bandH: bandH + 'px', bandBg: faixa ? C.destaque : 'transparent', bandInk: faixa ? C.texto : C.titulo, hdrBandPad: faixa ? '7px 12px' : '0px',
      hasCredito: temCommons,
      credLeft: wide ? hdrLeft + 'px' : '0px', credRight: wide ? 'auto' : '0px', credAlign: wide ? 'left' : 'center',
      credTop: (wide ? H - 22 : Math.min(pb + 15, H - SAFE_B - 14 - (handles.length ? bandH + (story ? 0 : bandBottom) : 0))) + 'px',
      redesStyles: opt([['simples', 'Simples'], ['faixa', 'Faixa colorida']], S.redes, 'redes'),
      logoSrc: S.logoData || EURAO_LOGO, hasLogo: !!S.logoData, noLogo: !S.logoData,
      onLogoFile: (ev) => this.lerLogo(ev.target.files && ev.target.files[0]),
      onLogoOver: (ev) => ev.preventDefault(),
      onLogoDrop: (ev) => { ev.preventDefault(); this.lerLogo(ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files[0]); },
      removeLogo: () => set(Object.assign({ logoData: null, logoPal: null }, S.preset === 'logo' ? { preset: 'eurao', colors: { fundo: PRESETS[0].fundo, destaque: PRESETS[0].destaque, texto: PRESETS[0].texto, titulo: PRESETS[0].titulo } } : {}, S.pitch === 'logo' ? { pitch: 'gramado' } : {})),
      logoLivre: S.logoPos === 'livre', logoX: (S.logoXY.x * W) + 'px', logoY: (S.logoXY.y * H) + 'px', logoLivreH: S.logoTam + 'px',
      logoTam: String(S.logoTam), logoTamTxt: S.logoTam + ' px', onLogoTam: (ev) => set({ logoTam: Number(ev.target.value) || 20 }),
      titleClamp: wide ? 4 : 2, titleLinhas: wide ? 4 : 2,
      capOn: S.capitao && S.capitao === S.sel ? 'on' : '', toggleCap: () => set({ capitao: this.state.capitao === this.state.sel ? null : this.state.sel }),
      logoCursor: drawing ? 'crosshair' : 'move', logoPe: drawing ? 'none' : 'auto',
      onLogoDown: (ev) => { ev.stopPropagation(); ev.preventDefault(); if (this.state.tool !== 'move') return; const [px, py] = toImg(ev); set({ drag: 'logo', dragOff: [px - this.state.logoXY.x * W, py - this.state.logoXY.y * H] }); },
      isPitchCustom: S.pitch === 'custom',
      pitchInputs: [['campo', 'Campo'], ['linhas', 'Linhas']].map(([k, label]) => ({ label, value: S.customPitch[k], set: setPitch(k) })),
      pitchToggles: [['liso', 'Liso'], ['listras', 'Listras'], ['colunas', 'Colunas'], ['xadrez', 'Xadrez']].map(([k, label]) => ({ label, on: S.customPitch.padrao === k ? 'on' : '', pick: setPadrao(k) })),
      fontFam: F.fam, titleText: S.title, sub: S.sub, hasTitle: !!title, hasSub: !!sub, subGap: title ? '12px' : '0px',
      titleSize: titlePx + 'px', hdrLeft: hdrLeft + 'px', hdrTop: hdrTop + 'px', hdrWidth: hdrWidth + 'px', hdrAlign: wide ? 'left' : 'center',
      onTitle: (ev) => set({ title: ev.target.value }), onSub: (ev) => set({ sub: ev.target.value }),
      handles, handlesInHeader: wide && handles.length > 0, handlesAtBottom: !wide && handles.length > 0,
      players, cursor: drawing ? 'crosshair' : 'default',
      logoCampo: S.logoPos === 'campo', logoMarca: S.logoPos === 'marca',
      logoH: S.logoTam + 'px', marcaW: (S.logoTam * 13) + 'px', logoFilter: 'none',
      logoRight: (W - (cx + bw) + 16) + 'px', logoBottom: (H - pb + 10) + 'px',
      logoPlaces: opt([['campo', 'No campo'], ['livre', 'Arrastar'], ['marca', "Marca d'água"], ['nenhum', 'Sem logo']], S.logoPos, 'logoPos'),
      presets, isCustom: S.preset === 'custom',
      colorInputs: [['fundo', 'Fundo'], ['destaque', 'Destaque'], ['texto', 'Texto da faixa'], ['titulo', 'Título']].map(([k, label]) => ({ label, value: C[k], set: setColor(k) })),
      pitches: ORDEM_CAMPOS.map((k) => ({ label: PITCH[k].label, on: S.pitch === k ? 'on' : '', novo: k === 'logo' && S.logoNovo ? 'novo' : '', pick: () => set({ pitch: k }) })),
      sizes: Object.keys(SIZES).map((k) => ({ label: SIZES[k][2], on: S.size === k ? 'on' : '', pick: () => set({ size: k }) })),
      formatoNota: 'A imagem sai com ' + WX + ' × ' + HX + ' pixels, em PNG.',
      fonts: Object.keys(FONTS).map((k) => ({ label: FONTS[k].label, fam: FONTS[k].fam, on: S.font === k ? 'on' : '', pick: () => set({ font: k }) })),
      toggles: TOGGLES.map(([k, label]) => ({ label, pressed: show[k] ? 'true' : 'false', track: show[k] ? '#00c76a' : 'rgba(255,255,255,0.2)', knob: show[k] ? '21px' : '3px', flip: () => set({ show: Object.assign({}, this.state.show, { [k]: !this.state.show[k] }) }) })),
      formations: FORMACOES.map(([id, label]) => ({ label, on: S.formation === id ? 'on' : '', pick: () => set({ formation: id, pos: {} }) })),
      tools: opt([['move', 'Mover'], ['run', 'Seta de corrida'], ['pass', 'Seta de passe'], ['heat', 'Zona de calor']], S.tool, 'tool'),
      hint: S.tool === 'move' ? (S.logoPos === 'livre' ? 'Arraste os jogadores e o logo pela imagem.' : 'Arraste os jogadores pelo campo.') : S.tool === 'heat' ? 'Toque no campo e arraste: o toque é o centro da zona, e quanto mais arrastar, maior ela fica.' : 'Toque no ponto de partida e arraste até o destino. Corrida é linha cheia, passe é tracejado.',
      heats: S.heats.map((h) => { const c = doCampo(h.c); return { x: c.x, y: c.y, rx: Math.max(8, h.ru * 2 * halfAt(h.c[1])), ry: Math.max(6, h.rv * ph) }; })
        .concat(S.draft && S.tool === 'heat' ? [{ x: S.draft.x1, y: S.draft.y1, rx: Math.max(36, Math.abs(S.draft.x2 - S.draft.x1)), ry: Math.max(26, Math.abs(S.draft.y2 - S.draft.y1)) }] : [])
        .map((h) => ({ x: h.x, y: h.y, rx: h.rx, ry: h.ry, rx2: Math.round(h.rx * 0.42), ry2: Math.round(h.ry * 0.42) })),
      arrowList: S.arrows.map((a) => { const p1 = doCampo(a.a), p2 = doCampo(a.b); return { kind: a.kind, x1: p1.x, y1: p1.y, x2: p2.x, y2: p2.y }; })
        .concat(S.draft && (S.tool === 'run' || S.tool === 'pass') ? [Object.assign({ kind: S.tool }, S.draft)] : [])
        .map((a) => ({ d: curve(a), dash: a.kind === 'pass' ? '8 8' : 'none', color: C.destaque })),
      onDown: (ev) => { if (!['run', 'pass', 'heat'].includes(this.state.tool)) return; const [x, y] = toImg(ev).map(Math.round); set({ draft: { x1: x, y1: y, x2: x, y2: y } }); },
      onMove: (ev) => { const st = this.state; if (!st.drag && !st.draft) return; let [x, y] = toImg(ev).map(Math.round); if (st.drag && st.dragOff) { x -= st.dragOff[0]; y -= st.dragOff[1]; } if (st.drag === 'logo') set({ logoXY: { x: Math.max(0.03, Math.min(0.97, x / W)), y: Math.max(0.03, Math.min(0.97, y / H)) } }); else if (st.drag) set({ pos: Object.assign({}, st.pos, { [st.drag]: clampUV(toUV(x, y)) }) }); else set({ draft: Object.assign({}, st.draft, { x2: x, y2: y }) }); },
      onUp: () => { const st = this.state; if (st.drag) { set({ drag: null }); return; } if (!st.draft) return; const d = st.draft; if (st.tool === 'heat') { const c = toUVlivre(d.x1, d.y1); const rx = Math.max(36, Math.abs(d.x2 - d.x1)), ry = Math.max(26, Math.abs(d.y2 - d.y1)); set({ draft: null, heats: st.heats.concat([{ c, ru: rx / (2 * halfAt(c[1])), rv: ry / ph }]), order: st.order.concat(['h']) }); } else if (Math.hypot(d.x2 - d.x1, d.y2 - d.y1) > 18) { set({ draft: null, arrows: st.arrows.concat([{ kind: st.tool, a: toUVlivre(d.x1, d.y1), b: toUVlivre(d.x2, d.y2) }]), order: st.order.concat(['a']) }); } else { set({ draft: null }); } },
      undo: () => { const st = this.state; const last = st.order[st.order.length - 1]; if (!last) return; set({ order: st.order.slice(0, -1), arrows: last === 'a' ? st.arrows.slice(0, -1) : st.arrows, heats: last === 'h' ? st.heats.slice(0, -1) : st.heats }); },
      clear: () => set({ arrows: [], heats: [], order: [] }),
      fx: [['none', 'Nenhum'], ['fire', 'Chamas'], ['ice', 'Gelado'], ['wall', 'Paredão'], ['crown', 'Coroa'], ['hat', 'Cartola'], ['star', 'Estrela'], ['wand', 'Varinha'], ['goat', 'GOAT'], ['fish', 'Peixe']].map(([id, label]) => ({ label, on: (S.fx[S.sel] || 'none') === id ? 'on' : '', pick: () => set({ fx: Object.assign({}, this.state.fx, { [this.state.sel]: id }) }) })),

      // abas
      tabs: TABS.map(([id, label]) => ({ label, on: S.tab === id ? 'on' : '', sel: S.tab === id ? 'true' : 'false', pick: () => { set({ tab: id, tool: 'move', draft: null, drag: null, clubeAberto: false }); this.irParaAbas(); } })),
      tabJog: S.tab === 'jogadores', tabFx: S.tab === 'efeitos', tabVis: S.tab === 'visual', tabMarca: S.tab === 'marca', tabExp: S.tab === 'exportar',

      // jogador selecionado
      selName: selF.vazio ? 'Posição vazia' : (selF.nome || '').trim() || 'Sem nome', selClub: selF.vazio ? 'Busque um jogador abaixo' : selF.clube ? selF.clube.n : selF.aposentado ? 'Aposentado' : 'Sem clube',
      selIniciais: iniciais(selF.nome || selF.nomeAuto) || '?', selTemFoto: !!selF.foto, selFoto: selF.foto || '', selBg: C.destaque, selInk: C.texto,
      query: S.query, onQuery: (ev) => set({ query: ev.target.value }), results, noResults: !!DB && q !== '' && results.length === 0,
      dbStatus: S.dbErro ? 'Não foi possível carregar o banco de jogadores. Recarregue a página.' : DB ? DB.jog.length.toLocaleString('pt-BR') + ' jogadores no banco, dos mais famosos aos menos.' : 'Carregando jogadores...',
      edNome: selF.nome || '',
      onEdNome: (ev) => {
        const v = ev.target.value;
        if (v.length > 24 || v.split(/\s+/).some((w) => w.length > 13)) { this.aviso('Até 24 letras, e até 13 numa palavra só.'); this.agendar(); return; }
        editar({ n: v });
      },
      edClube: selF.clube ? selF.clube.n : '',
      onEdClube: (ev) => {
        const v = ev.target.value;
        const k = this.state.db && this.state.db.porNome[tira(v.trim())];
        editar({ clube: k ? { k } : { n: v } });
        set({ clubeAberto: true, clubeBusca: v });
      },
      onClubeTecla: (ev) => {
        if (ev.key === 'Escape') set({ clubeAberto: false });
        if (ev.key === 'Enter' && this.state.clubeAberto && clubeOpcoes.length) { ev.preventDefault(); clubeOpcoes[0].pick(); }
        if (ev.key === 'ArrowDown') { ev.preventDefault(); if (!this.state.clubeAberto) set({ clubeAberto: true, clubeBusca: '' }); setTimeout(() => { const b = this.raiz.querySelector('.combo-item'); if (b) b.focus(); }, 30); }
      },
      toggleClubes: () => set({ clubeAberto: !this.state.clubeAberto, clubeBusca: '' }),
      clubeAberto: S.clubeAberto, clubeAbertoTxt: S.clubeAberto ? 'true' : 'false', clubeOpcoes, clubeVazio: S.clubeAberto && clubeOpcoes.length === 0,
      edPais: selF.bandeira || '', onEdPais: (ev) => editar({ b: ev.target.value || null }),
      fotoLabel: selF.ed.foto ? 'Trocar a foto enviada' : 'Enviar foto própria',
      onEdFoto: (ev) => { const f = ev.target.files && ev.target.files[0]; ev.target.value = ''; this.lerFoto(f, this.state.sel); },
      temFotoPropria: !!selF.ed.foto, tirarFoto: () => editar({ foto: undefined }),
      temEdicao: Object.keys(selF.ed).length > 0 && !selF.custom,
      restaurar: () => { const edits = Object.assign({}, this.state.edits); delete edits[this.state.sel]; set({ edits }); },
      criarJogador: () => {
        const slot = this.state.sel;
        set({ swap: Object.assign({}, this.state.swap, { [slot]: 'custom' }), edits: Object.assign({}, this.state.edits, { [slot]: { n: 'Jogador', clube: { n: '' }, b: null } }) });
        setTimeout(() => { const el = this.raiz.querySelector('input[placeholder="Sem nome"]'); if (el) { el.focus(); el.select(); } }, 60);
      },

      // limpar o time (com desfazer por alguns segundos)
      limparLabel: S.limpou ? 'Desfazer a limpeza' : 'Limpar time',
      // primeira visita: o time ainda é o de exemplo, então o convite para limpar fica no alto
      mostrarConvite: S.limpou || (!Object.keys(S.swap).length && !Object.keys(S.edits).length),
      limparTime: () => {
        if (this.state.limpou && this._antesDeLimpar) {
          clearTimeout(this._limpou);
          set(Object.assign({}, this._antesDeLimpar, { limpou: false }));
          return;
        }
        const st = this.state;
        this._antesDeLimpar = { swap: st.swap, edits: st.edits, fx: st.fx, capitao: st.capitao };
        const swap = {};
        Object.keys(DEFAULTS).forEach((k) => { swap[k] = 'vazio'; });
        set({ swap, edits: {}, fx: {}, capitao: null, limpou: true, query: '' });
        clearTimeout(this._limpou);
        this._limpou = setTimeout(() => this.setState({ limpou: false }), 10000);
      },
      // exportar
      exportar: () => this.exportar(), expCls: S.exportando ? 'ocupado' : '',
      exportLabel: S.exportando ? 'Gerando imagem...' : ehToque() ? 'Criar imagem' : 'Baixar imagem',
      copiarLink: () => this.copiarLink(), linkLabel: S.linkCopiado ? 'Link copiado' : ehToque() && navigator.share ? 'Compartilhar link' : 'Copiar link',
      credits, resetCls: S.resetArmado ? 'alerta' : '',
      resetLabel: S.resetArmado ? 'Toque de novo para apagar tudo' : 'Começar de novo',
      resetar: () => {
        if (!this.state.resetArmado) { set({ resetArmado: true }); setTimeout(() => this.setState({ resetArmado: false }), 4000); return; }
        try { localStorage.removeItem(CHAVE_SALVA); } catch (e) { /* nada */ }
        set(Object.assign(JSON.parse(JSON.stringify(this.inicial)), { resetArmado: false, tab: 'jogadores', tool: 'move' }));
      },
      hasMsg: !!S.msg, msg: S.msg,
      temPronta: !!S.pronta, prontaUrl: S.pronta ? S.pronta.url : '', prontaNome: S.pronta ? S.pronta.nome : '', prontaShare: !!(S.pronta && S.pronta.share),
      fecharPronta: () => set({ pronta: null }), pararClique: (ev) => ev.stopPropagation(),
      compartilharPronta: async () => {
        try { await navigator.share({ files: [this.state.pronta.arq], title: 'Minha escalação' }); }
        catch (e) { if (!e || e.name !== 'AbortError') this.aviso('Não deu para compartilhar daqui. Segure a imagem para salvar ou toque em Baixar.', 5000); }
      },

      flagSheet: '', yt: S.yt, ig: S.ig, tt: S.tt,
      onYt: (ev) => set({ yt: ev.target.value }), onIg: (ev) => set({ ig: ev.target.value }), onTt: (ev) => set({ tt: ev.target.value })
    };
  }
}

window.escalacao = new Escalacao();
window.escalacao.iniciar();
