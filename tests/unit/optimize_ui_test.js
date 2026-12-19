// Optimisation selon le matériel : Performance > Optimisation (score, matériel, actions classées, moteur par modèle), en-tête et vue d'ensemble
// des écrans Ollama, llama.cpp et Strata, tuiles du tableau de bord, compte sans droits d'administration. jsdom, FR et EN.
// Usage : NODE_PATH=... node tests/unit/optimize_ui_test.js
const { JSDOM } = require('jsdom');
const fs = require('fs'), path = require('path');
const WEB = path.join(__dirname, '..', '..', 'src', 'rootfs', 'usr', 'local', 'lib', 'ollamabuntu', 'admin', 'web');
const html = fs.readFileSync(path.join(WEB, 'index.html'), 'utf8'), js = fs.readFileSync(path.join(WEB, 'app.js'), 'utf8');
let n = 0;
process.on('unhandledRejection', (e) => { if (process.env.DBG) console.log('REJ', e && e.stack); });
const ok = (c, m) => { n++; console.log((c ? `[${String(n).padStart(2, '0')}] OK   - ` : `[${String(n).padStart(2, '0')}] ÉCHEC - `) + m); if (!c) process.exit(1); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(fn, ms = 4000) { const t = Date.now(); while (Date.now() - t < ms) { try { if (fn()) return true; } catch (e) { /* attente */ } await sleep(40); } return false; }
const GIB = 1073741824, now = Math.floor(Date.now() / 1000);
const calls = [];
const json = (o, status = 200) => ({ ok: status < 400, status, json: async () => o, blob: async () => ({}) });
const st = { role: 'admin', fixed: false, fail: false };
const A = (id, engine, impact, state, title, text, go, gain, fix) => ({ id, engine, impact, state, title, text, go, gain: gain || null, fix: fix || '' });
const hours = (base) => Array.from({ length: 24 }, (_, i) => ({ t: now - 86400 + i * 3600, n: i % 3 ? 4 : 0, tps: i % 3 ? base + i / 10 : null }));
function doc() {
  const acts = [
    A('llama:create:qwen3:30b-a3b', 'llamacpp', 'fort', 'todo', 'Créer un moteur pour qwen3:30b-a3b', 'qwen3:30b-a3b dépasse la mémoire vidéo. Avec les experts de 11 couche(s) en mémoire système et le reste sur la carte, il garde un bon débit.', '#llamacpp/engine', { from: 9, to: 21.4, pct: 138 }),
    A('llama:install', 'llamacpp', 'fort', 'todo', 'Installer le moteur llama.cpp', '1 modèle(s) à experts dépassent la mémoire vidéo. Ollama les fait déborder par couches entières ; le moteur llama.cpp ne sort que les experts, ce qui garde un bon débit.', '#llamacpp/program'),
    A('check:swappiness', 'machine', 'moyen', st.fixed ? 'done' : 'todo', 'Recours au swap', st.fixed ? 'vm.swappiness = 10.' : 'vm.swappiness vaut 60 : le système pousse des pages vers le disque trop tôt, ce qui ralentit Ollama. 10 est recommandé.', '#perf/tune', null, st.fixed ? '' : 'swappiness'),
    A('ollama:flash', 'ollama', 'moyen', 'todo', 'Activer la flash attention', 'Elle accélère le calcul de l\'attention, réduit la mémoire vidéo utilisée et permet le cache de contexte quantifié. Tous les profils de performance l\'activent.', '#ollama/profiles'),
    A('ollama:warm', 'ollama', 'moyen', 'todo', 'Précharger le modèle principal', 'Sans préchauffage, la première demande après un démarrage ou une pause attend le chargement du modèle (plusieurs secondes, davantage pour un gros modèle).', '#ollama/warmup'),
    A('ollama:parallel', 'ollama', 'moyen', 'todo', 'Parallélisme : passer à 2 requête(s)', '', '#ollama/parallel'),
    A('ollama:ctx:gemma4:27b', 'ollama', 'fort', 'todo', 'Faire tenir gemma4:27b sur la carte', 'Avec les réglages actuels, gemma4:27b déborde sur le processeur. Avec un contexte de 4096 jetons et le cache en q8_0, il tient en mémoire vidéo.', '#optimize/fit', { from: 4, to: 26, pct: 550 }),
    A('strata:viable', 'strata', 'fort', 'blocked', 'Strata n\'est pas viable sur cette machine', 'Aucune carte graphique de calcul n\'est détectée sur ce serveur.', '#strata/overview'),
    A('strata:alt', 'strata', 'moyen', 'option', 'Servir le même modèle avec le moteur llama.cpp', 'Le moteur llama.cpp ne garde en mémoire système que les experts qui ne tiennent pas sur la carte, sans copie complète : il fonctionne avec la mémoire de ce serveur.', '#llamacpp/engine'),
    A('ollama:profile', 'ollama', 'faible', 'option', 'Choisir un profil de performance', 'Les réglages d\'Ollama ne correspondent à aucun profil : « Latence minimale » pour un ou deux utilisateurs, « Équilibré » au-delà.', '#ollama/profiles'),
    A('ollama:kv', 'ollama', 'moyen', 'done', 'Cache de contexte quantifié (q8_0)', 'Le cache de contexte prend environ deux fois moins de mémoire vidéo qu\'en pleine précision.', '#ollama/kv'),
    A('calib:gpu', 'machine', 'faible', 'done', 'Vitesse de la carte calibrée', 'Les estimations de débit reposent sur une mesure faite sur cette carte.', '#optimize/calib'),
  ];
  const of = (k) => acts.filter((a) => a.engine === k), todo = (k) => of(k).filter((a) => a.state === 'todo').length;
  const count = (s) => acts.filter((a) => a.state === s).length;
  return { t: now, hardware: { class: 'gpu-m', label: 'Carte graphique de 10 à 20 Go', gpus: ['AMD Radeon RX 7800 XT'], vram: 16 * GIB, ram_total: 15.5 * GIB, ram_avail: 9 * GIB, cores: 12, cpu: 'AMD Ryzen 5 7600', gpu_room: 13.3 * GIB, ram_room: 7.6 * GIB,
    gpu_gbps: 405.6, gpu_theory: 624, calibrated: false, ram_gbps: 18, ram_measured: false,
    strategy: 'Les modèles jusqu\'à environ 13,3 Go tiennent entièrement sur la carte : c\'est là qu\'ils sont les plus rapides. Au-delà, seuls les modèles à experts gardent un bon débit, avec leurs experts en mémoire système (moteur llama.cpp) ; la mémoire système en accepte environ 7,6 Go. La mémoire système est du même ordre que la mémoire vidéo : c\'est elle qui limite les gros modèles à experts, et un moteur qui garde une copie complète des experts (Strata) peut ne pas y tenir : son plan mémoire le dit.' },
    engines: [
      { id: 'ollama', label: 'Ollama', state: 'En service', kind: 'ok', version: '0.40.15', role: 'Moteur principal : sert tout modèle qui tient sur la carte, et fait déborder les autres par couches.', go: '#ollama/overview',
        loaded: [{ name: 'qwen3:14b', vram: 9.6 * GIB, size: 10 * GIB }], todo: todo('ollama'), actions: of('ollama'),
        stats: { requests: 96, errors: 3, out_tok: 41000, tps: 30.4, ttft_ms: 468, samples: 93, models: [{ name: 'qwen3:14b', count: 70, tps: 30.8 }, { name: 'gemma4:12b', count: 26, tps: 48.3 }], hours: hours(30) } },
      { id: 'llamacpp', label: 'llama.cpp', state: 'Non installé', kind: '', version: '', role: 'Modèles à experts plus gros que la carte : les experts vont en mémoire système, le reste sur la carte.', go: '#llamacpp/overview',
        loaded: [], todo: todo('llamacpp'), actions: of('llamacpp'), stats: { requests: 0, errors: 0, out_tok: 0, tps: null, ttft_ms: null, samples: 0, models: [], hours: [] } },
      { id: 'strata', label: 'Strata', state: 'Non viable sur cette machine', kind: 'warn', version: '', role: 'Cache d\'experts : les experts les plus utilisés restent sur la carte, une copie de tous les experts en mémoire système.', go: '#strata/overview',
        loaded: [], todo: 0, actions: of('strata'), stats: { requests: 0, errors: 0, out_tok: 0, tps: null, ttft_ms: null, samples: 0, models: [], hours: [] } }],
    routes: [
      { name: 'gemma4:12b', weights: 8.1 * GIB, moe: false, tps: 39.3, measured: 48.3, gap_pct: 23, engine: 'ollama', state: 'ok', where: 'Entièrement sur la carte', go: '#optimize/fit' },
      { name: 'gemma4:27b', weights: 15.6 * GIB, moe: false, tps: 26, measured: null, gap_pct: null, engine: 'ollama', state: 'todo', where: 'Sur la carte avec un contexte de 4096 jetons et le cache en q8_0', go: '#optimize/fit' },
      { name: 'qwen3:30b-a3b', weights: 17.3 * GIB, moe: true, tps: 21.4, measured: 6, gap_pct: -72, engine: 'llamacpp', state: 'todo', where: 'Experts de 11 couche(s) en mémoire système, le reste sur la carte', go: '#llamacpp/engine' },
      { name: 'geant:70b', weights: 40 * GIB, moe: false, tps: null, measured: null, gap_pct: null, engine: null, state: 'limit', where: 'Ne tient pas dans la mémoire de ce serveur', go: '#optimize/fit' }],
    actions: acts, score: { score: st.fixed ? 22 : 13, todo: count('todo'), done: count('done'), option: count('option'), blocked: count('blocked'), na: 0 },
    headline: { model: 'qwen3:14b', engine: 'ollama', requests: 70, measured: 30.8, estimated: 38.1, pct: 81, best_engine: 'ollama' },
    live: { gpus: [{ name: 'AMD Radeon RX 7800 XT', util: 41, mem_used: 9.6 * GIB, mem_total: 16 * GIB, temp: 58, power: 146 }], ram_total: 15.5 * GIB, ram_avail: 9 * GIB } };
}
async function fakeFetch(p, o = {}) {
  const body = o.body ? JSON.parse(o.body) : undefined, m = o.method || 'GET';
  calls.push([m, p, body]);
  if (p === '/api/ping') return json({ ok: true, version: 'v', lang: 'fr', boot: 'x' });
  if (p === '/api/session') return json({ user: st.role === 'admin' ? 'adm' : 'jean', role: st.role, version: 'v' });
  if (p.startsWith('/api/optimize')) return st.fail ? json({ error: 'calcul impossible' }, 500) : st.role === 'admin' ? json(doc()) : json({ error: 'interdit' }, 403);
  if (p === '/api/perf/fix') { st.fixed = true; return json({ ok: true }); }
  if (p === '/api/perf') return json({ env: {}, current: '', profiles: [], guard: { mode: 'suggest', drop_pct: 50 }, events: [], alert: null, warmup: { boot: [], times: [], log: [] }, bench: { running: false, model: '', step: 0, runs: 2, error: '', history: [] }, checks: [] });
  if (p === '/api/status') return json({ version: 'v', hostname: 'srv', os: 'Ubuntu', kernel: 'k', uptime: 10, boot_time: 1, ips: [], cpu: { model: 'x', cores: 1, load: [0, 0, 0], usage: 0 },
    memory: { total: 1, available: 1 }, disk: { total: 1, used: 0, free: 1, models: 0 }, gpu: { devices: [], compute: [], reboot_required: false }, gpu_live: [],
    ollama: { version: '0.1', service: 'active', exposed: false, running: [], publication: {} }, reboot_required: false, update_available: null, offload: [], alerts: [] });
  return json({});
}
const EN = JSON.parse(fs.readFileSync(path.join(WEB, 'i18n', 'en.json'), 'utf8'));
function make(lang) {
  const dom = new JSDOM(html, { url: 'https://srv/', runScripts: 'outside-only', pretendToBeVisual: true });
  const w = dom.window;
  if (lang) w.localStorage.setItem('ob-lang', lang);
  w.fetch = async (p, o) => (p === '/i18n/en.json' ? json(EN) : fakeFetch(p, o));
  w.TextDecoder = TextDecoder; w.Element.prototype.scrollIntoView = () => {};
  w.eval(js);
  return w;
}
const FR_WORDS = /\b(le|la|les|des|une|du|pour|avec|sans|est|sont|aux|et|ou|pas|sur|dans|chaque|jamais|depuis|aucun|aucune|après|requête|requêtes|modèle|modèles|mémoire|moteur|carte)\b|[éèêëàâùûîïôç]/i;
function leftovers(w, sel) {
  const rest = [];
  for (const root of w.document.querySelectorAll(sel)) {
    const walk = (nd) => {
      if (nd.nodeType === 3) { const t = nd.data.replace(/\s+/g, ' ').trim(); if (t && FR_WORDS.test(t)) rest.push(t); return; }
      if (nd.nodeType !== 1 || nd.closest('pre, code, textarea, .no-i18n')) return;
      for (const a of ['placeholder', 'title', 'aria-label']) { const v = nd.getAttribute(a); if (v && FR_WORDS.test(v)) rest.push(a + ': ' + v); }
      nd.childNodes.forEach(walk);
    };
    walk(root);
  }
  return [...new Set(rest)];
}
(async () => {
  for (const lang of ['fr', 'en']) {
    Object.assign(st, { role: 'admin', fixed: false, fail: false }); calls.length = 0;
    const w = make(lang === 'en' ? 'en' : null), $ = (s) => w.document.querySelector(s), $$ = (s) => [...w.document.querySelectorAll(s)], L = (fr, en) => (lang === 'en' ? en : fr), T = (s) => $(s).textContent;
    const go = async (h, cond) => { w.location.hash = h; await sleep(40); return until(cond); };
    const opts = () => calls.filter((c) => c[1].startsWith('/api/optimize'));
    ok(await until(() => !$('#app').classList.contains('hidden')), L('console affichée', 'EN: shown'));
    // --- tableau de bord : trois tuiles
    ok(await until(() => $$('#dash-opt .dash-tile').length === 3) && T('#dash-opt .score-n strong') === '13' && $('#dash-opt a.dash-tile').getAttribute('href') === '#optimize/plan', L('tableau de bord : score d\'optimisation, lien vers le plan', 'EN: dashboard score tile'));
    ok(T('#dash-opt').includes('qwen3:14b') && T('#dash-opt').includes(L('30,8', '30.8')) && T('#dash-opt').includes(L('81 % du débit estimé pour cette machine (38,1 jetons/s)', '81% of the throughput estimated for this machine (38.1 tokens/s)')),
      L('tableau de bord : modèle le plus demandé, débit mesuré face à l\'estimation', 'EN: dashboard headline'));
    ok($$('#dash-opt .eng-rows li').length === 3 && $$('#dash-opt .eng-rows a').map((a) => a.getAttribute('href')).join() === '#ollama/overview,#llamacpp/overview,#strata/overview' && T('#dash-opt .eng-rows').includes(L('Non viable sur cette machine', 'Not viable on this machine')),
      L('tableau de bord : état des trois moteurs', 'EN: dashboard engines'));
    // --- Optimisation > Plan
    ok(await go('#optimize', () => $$('#opt-actions .act').length === 7), L('Optimisation : 7 actions à faire affichées d\'abord', 'EN: plan shows 7 actions to do'));
    ok(T('#opt-summary .score-n strong') === '13' && T('#opt-summary').includes(L('7 action(s) à faire, 2 en place', '7 action(s) to do, 2 in place')) && T('#opt-summary').includes(L('1 limite(s) du matériel, hors du score', '1 hardware limit(s), outside the score')),
      L('score : 13 sur 100, décompte, limites du matériel hors score', 'EN: score block'));
    ok(T('#opt-summary .opt-hw h2') === 'AMD Radeon RX 7800 XT' && $$('#opt-summary .meter').length === 2 && $('#opt-summary .meter .bar').getAttribute('aria-label') === L('Mémoire vidéo : 60 %', 'Video memory: 60%')
      && T('#opt-summary').includes(L('406 Go/s (théorique)', '406 GB/s (theoretical)')) && T('#opt-summary').includes(L('18 Go/s (valeur par défaut)', '18 GB/s (default value)')),
      L('matériel : carte, deux jauges lisibles par un lecteur d\'écran, débits théoriques signalés comme tels', 'EN: hardware block'));
    ok(T('#opt-summary .strategy').includes(L('environ 13,3 Go tiennent entièrement sur la carte', 'about 13,3 GB fit entirely on the card')), L('stratégie de la machine en clair', 'EN: strategy sentence'));
    const first = $$('#opt-actions .act')[0];
    ok(first.querySelector('strong').textContent === L('Créer un moteur pour qwen3:30b-a3b', 'Create an engine for qwen3:30b-a3b') && first.querySelector('.gain').textContent === L('de 9,0 à 21,4 jetons/s (estimation)', 'from 9.0 to 21.4 tokens/s (estimate)')
      && first.querySelector('a.btn').getAttribute('href') === '#llamacpp/engine' && first.querySelector('.chip').textContent === 'llama.cpp' && first.textContent.includes(L('Effet fort', 'Strong effect')),
      L('première action : la plus forte, gain estimé chiffré, moteur, lien vers l\'écran qui l\'applique', 'EN: first action'));
    const counts = () => $$('#opt-filter button').map((b) => b.querySelector('.count').textContent).join();
    ok(counts() === '7,2,2,1,12' && $('#opt-filter button.on').dataset.state === 'todo' && $('#opt-filter button.on').getAttribute('aria-pressed') === 'true', L('filtre par état : décomptes, « À faire » choisi', 'EN: state filter counts'));
    $('#opt-filter button[data-state=blocked]').click();
    ok(await until(() => $$('#opt-actions .act').length === 1 && T('#opt-actions').includes(L('Limite du matériel', 'Hardware limit')) && $('#opt-actions .act a.btn').textContent === L('Voir le détail', 'View the details') && !$('#opt-actions .act button')),
      L('limites du matériel : dites comme telles, sans bouton d\'action', 'EN: hardware limits'));
    $('#opt-engines button[data-engine=machine]').click();
    ok(await until(() => counts() === '1,1,0,0,2' && T('#opt-actions').includes(L('Aucune limite du matériel pour les modèles installés.', 'No hardware limit for the installed models.'))), L('filtre par moteur : Machine, décomptes mis à jour', 'EN: engine filter'));
    $('#opt-filter button[data-state=todo]').click();
    await until(() => [...$('#opt-actions').querySelectorAll('button')].some((b) => b.textContent === L('Corriger', 'Fix')));
    const fix = [...$('#opt-actions').querySelectorAll('button')].find((b) => b.textContent === L('Corriger', 'Fix'));
    ok($$('#opt-actions .act').length === 1 && !!fix, L('action corrigeable en un clic : bouton « Corriger »', 'EN: fix button'));
    const before = opts().length;
    fix.click();
    ok(await until(() => !$('#modal').classList.contains('hidden')) && T('#modal').includes('vm.swappiness'), L('corriger : confirmation d\'abord', 'EN: fix asks first'));
    $('#modal-ok').click();
    ok(await until(() => calls.some((c) => c[1] === '/api/perf/fix' && c[2].id === 'swappiness')) && await until(() => opts().length > before && opts().slice(-1)[0][1] === '/api/optimize?refresh=1'), L('correction envoyée, puis document recalculé', 'EN: fix sent, document refreshed'));
    ok(await until(() => T('#opt-summary .score-n strong') === '22') && T('#opt-actions').includes(L('Rien à faire : ce qui compte pour le débit est en place.', 'Nothing to do: what matters for throughput is in place.')), L('score et liste à jour après correction', 'EN: score updated'));
    $('#opt-engines button[data-engine=""]').click(); $('#opt-filter button[data-state=""]').click();
    ok(await until(() => $$('#opt-actions .act').length === 12 && $$('#opt-actions .act.done').length === 3), L('« Tout » : les 12 actions, dont 3 en place', 'EN: all actions'));
    // --- onglets au clavier : flèches, Début, Fin (les onglets experts masqués sont sautés)
    const keyOn = (k) => { $('#view-optimize > .subtabs').dispatchEvent(new w.KeyboardEvent('keydown', { key: k, bubbles: true, cancelable: true })); };
    $('#tab-optimize-plan').focus(); keyOn('End');
    ok(await until(() => w.location.hash === '#optimize/calib' && w.document.activeElement === $('#tab-optimize-calib') && $('#tab-optimize-calib').getAttribute('aria-selected') === 'true' && $('#tab-optimize-plan').tabIndex === -1),
      L('clavier : Fin ouvre le dernier onglet, le focus le suit', 'EN: End key opens the last tab'));
    keyOn('Home');
    ok(await until(() => w.location.hash === '#optimize/plan' && w.document.activeElement === $('#tab-optimize-plan')), L('clavier : Début revient au premier onglet', 'EN: Home key'));
    keyOn('ArrowRight');
    ok(await until(() => w.location.hash === '#optimize/routes'), L('clavier : flèche droite passe à l\'onglet suivant', 'EN: right arrow'));
    // --- moteur par modèle
    ok(await go('#optimize/routes', () => $$('#opt-routes tbody tr').length === 4), L('onglet « Moteur par modèle » : 4 modèles', 'EN: routes tab'));
    const rows = $$('#opt-routes tbody tr').map((r) => [...r.children].map((c) => c.textContent));
    ok(rows[0][2] === 'Ollama' && rows[0][6] === L('Au mieux', 'At its best') && rows[0][5].includes('(+23 %)') && rows[2][2] === 'llama.cpp' && rows[2][6] === L('À régler', 'To tune') && rows[2][5].includes('(-72 %)'),
      L('moteur le plus rapide, écart mesuré / estimé, état', 'EN: routes rows'));
    ok(rows[3][2] === L('Aucun', 'None') && rows[3][6] === L('Limité par le matériel', 'Limited by the hardware') && $('#opt-routes tbody tr:nth-child(3) td:nth-child(3) a').getAttribute('href') === '#llamacpp', L('modèle trop gros : aucun moteur, limite dite ; lien vers l\'écran du moteur', 'EN: too big model'));
    // --- écran d'un moteur : même logique partout
    ok(await go('#ollama', () => $$('#eh-ollama .tile').length === 4), L('Ollama : en-tête à quatre tuiles', 'EN: Ollama header'));
    const tiles = $$('#eh-ollama .tile').map((x) => x.textContent);
    ok(T('#eh-ollama .pill') === L('En service', 'In service') && T('#eh-ollama').includes('0.40.15') && tiles[0].includes(L('30,4', '30.4')) && tiles[0].includes(L('sur 93 réponse(s) en 24 h', 'over 93 answer(s) in 24 h')) && tiles[1].includes('468 ms')
      && tiles[2].includes('96') && tiles[2].includes(L('3 en erreur', '3 in error')) && tiles[3].includes('qwen3:14b'), L('état, version, débit médian, premier jeton, requêtes, modèle en mémoire', 'EN: Ollama tiles'));
    ok($$('#ea-ollama > .acts > .act').length === 3 && $$('#ea-ollama details').length === 2 && T('#ea-ollama details summary').includes(L('Autres actions (2)', 'Other actions (2)')) && $$('#ea-ollama details')[1].querySelector('summary').textContent === L('En place ou sans objet (1)', 'In place or not applicable (1)')
      && !$('#ea-ollama .chip'), L('ce qui reste à gagner : trois actions en tête, le reste replié', 'EN: engine actions'));
    ok($$('#es-ollama .hourbars rect').length === 16 && $$('#es-ollama tbody tr').length === 2 && $('#es-ollama .hourbars').getAttribute('aria-label').includes(L('maximum 32,3 t/s', 'maximum 32.3 t/s')), L('débit sur 24 heures : une barre par heure servie, modèles les plus demandés', 'EN: engine stats'));
    ok(await go('#llamacpp', () => $$('#eh-llamacpp .tile').length === 4) && T('#eh-llamacpp .pill') === L('Non installé', 'Not installed') && $$('#ea-llamacpp .act').length === 2
      && T('#es-llamacpp').includes(L('Aucune requête servie par ce moteur sur les dernières 24 heures.', 'No request served by this engine in the last 24 hours.')), L('llama.cpp : même en-tête, ses deux actions, aucune mesure', 'EN: llama.cpp screen'));
    ok(await go('#strata', () => $$('#eh-strata .tile').length === 4) && $('#eh-strata .pill').classList.contains('warn') && T('#ea-strata').includes(L('Strata n\'est pas viable sur cette machine', 'Strata is not viable on this machine'))
      && T('#ea-strata').includes(L('Servir le même modèle avec le moteur llama.cpp', 'Serve the same model with the llama.cpp engine')), L('Strata : non viable dit en tête, avec l\'alternative', 'EN: Strata screen'));
    const b4 = opts().length;
    $('#view-strata .engine-refresh').click();
    ok(await until(() => opts().length > b4 && opts().slice(-1)[0][1] === '/api/optimize?refresh=1'), L('« Actualiser » d\'un écran de moteur : document recalculé', 'EN: engine refresh'));
    if (lang === 'en') {
      await sleep(200);
      const rest = leftovers(w, '#view-optimize [data-panel=plan], #view-optimize [data-panel=routes], #view-optimize .section-title, #dash-opt, #eh-ollama, #ea-ollama, #es-ollama, #eh-llamacpp, #ea-llamacpp, #es-llamacpp, #eh-strata, #ea-strata, #es-strata, #side');
      ok(rest.length === 0, 'EN: no French left in the optimisation screens, the engine headers and the sidebar' + (rest.length ? ' → ' + JSON.stringify(rest.slice(0, 6)) : ''));
    }
    // --- erreur du serveur : dite, sans effacer ce qui est affiché
    st.fail = true; $('#opt-refresh').click();
    await sleep(200);
    ok($$('#eh-ollama .tile').length === 4, L('échec d\'un recalcul : les écrans gardent le dernier document', 'EN: failure keeps the last document'));
    w.close();
  }
  // --- compte sans droits d'administration : pas de menu Performance, aucun appel
  Object.assign(st, { role: 'utilisateur', fixed: false, fail: false }); calls.length = 0;
  const w = make(null), $ = (s) => w.document.querySelector(s), $$ = (s) => [...w.document.querySelectorAll(s)];
  ok(await until(() => !$('#app').classList.contains('hidden')), 'utilisateur simple : console affichée');
  w.location.hash = '#optimize'; await sleep(200);
  ok($('#nav .nav-group[data-menu=performance]').classList.contains('hidden') && $('#nav .nav-group[data-menu=pilotage]').classList.contains('hidden') && !$('#nav .nav-group[data-menu=modeles]').classList.contains('hidden')
    && $('#view-optimize').classList.contains('hidden') && !$('#view-chat').classList.contains('hidden'), 'utilisateur simple : menus Pilotage et Performance absents, Optimisation renvoie au chat');
  ok(!calls.some((c) => c[1].startsWith('/api/optimize')) && $('#expert-toggle').closest('[data-admin]').classList.contains('hidden') && $('#lang-switch').closest('#side') !== null, 'utilisateur simple : aucun appel d\'optimisation, pas de mode expert, langue toujours accessible');
  w.close();
  console.log('\n' + n + ' vérifications réussies');
  process.exit(0);
})().catch((e) => { console.error(e); process.exit(1); });
