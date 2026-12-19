// Assistant de bascule (Performance > Assistant de bascule) : besoin, comparaison des moteurs, bascule, vérification ; entrée depuis
// Optimisation ; carte « Tâches de fond » d'Open WebUI ; compte sans droits d'administration. jsdom, FR et EN.
// Les comparaisons affichées sont celles que switch.py produit réellement (switch_cases.json, écrit par switch_cases.py et contrôlé par
// switch_test.py) : tout texte du serveur doit être traduit.
// Usage : NODE_PATH=... node tests/unit/switch_ui_test.js
const { JSDOM } = require('jsdom');
const fs = require('fs'), path = require('path');
const WEB = path.join(__dirname, '..', '..', 'src', 'rootfs', 'usr', 'local', 'lib', 'ollamabuntu', 'admin', 'web');
const html = fs.readFileSync(path.join(WEB, 'index.html'), 'utf8'), js = fs.readFileSync(path.join(WEB, 'app.js'), 'utf8');
const FIX = JSON.parse(fs.readFileSync(path.join(__dirname, 'switch_cases.json'), 'utf8'));
let n = 0;
process.on('unhandledRejection', (e) => { if (process.env.DBG) console.log('REJ', e && e.stack); });
const ok = (c, m) => { n++; console.log((c ? `[${String(n).padStart(2, '0')}] OK   - ` : `[${String(n).padStart(2, '0')}] ÉCHEC - `) + m); if (!c) process.exit(1); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(fn, ms = 4000) { const t = Date.now(); while (Date.now() - t < ms) { try { if (fn()) return true; } catch (e) { /* attente */ } await sleep(40); } return false; }
const GIB = 1073741824;
const calls = [];
const json = (o, status = 200) => ({ ok: status < 400, status, json: async () => o, blob: async () => ({}) });
const st = { role: 'admin', kase: 'moe_agent_ready', applyFail: false, models: true, task: '', deployed: true };
const MODELS = [{ name: 'qwen3:30b-a3b', weights: 17.3 * GIB, moe: true, label: 'experts en mémoire système', verdict: 'moe', engine: false, requests: 12 },
  { name: 'qwen3:14b', weights: 9.3 * GIB, moe: false, label: 'tient en mémoire vidéo', verdict: 'gpu', engine: false, requests: 6 }];
async function fakeFetch(p, o = {}) {
  const body = o.body ? JSON.parse(o.body) : undefined, m = o.method || 'GET';
  calls.push([m, p, body]);
  if (p === '/api/ping') return json({ ok: true, version: 'v', lang: 'fr', boot: 'x' });
  if (p === '/api/session') return json({ user: st.role === 'admin' ? 'adm' : 'jean', role: st.role, version: 'v' });
  if (p === '/api/switch') return st.role === 'admin' ? json({ usages: FIX.usages, ctx_choices: FIX.ctx_choices, max_parallel: FIX.max_parallel, models: st.models ? MODELS : [], default: st.models ? 'qwen3:30b-a3b' : '' }) : json({ error: 'interdit' }, 403);
  if (p.startsWith('/api/switch?')) return json(FIX.cases[st.kase]);
  if (p === '/api/switch/apply') return st.applyFail ? json({ error: 'le moteur llama.cpp n\'est pas installé' }, 400) : json({ ok: true, tech: body.tech, model: body.model, bench: body.model, done: ['Créer un moteur llama.cpp pour qwen3:30b-a3b : contexte 32768, cache q8_0, 1 requête(s) simultanée(s), experts de 14 couche(s) en mémoire système.'], go: '#llamacpp/engine' });
  if (p === '/api/bench/run') return json({ ok: true });
  if (p === '/api/librechat') return json({ configured: false });
  if (p === '/api/webui' && !st.deployed) return json({ docker: true, configured: false, container: null, running: false, tls_port: 8443, public_url: '', searxng: null, backends: 'ollama', engines: 0, task_model: '', task_candidates: [] });
  if (p === '/api/webui') return json({ docker: true, configured: true, container: 'running', running: true, healthy: true, version: '0.10.0', latest: '0.10.0', tls_port: 8443, admin_email: 'a@x.fr', public_url: '', started: '2026-12-19 08:00:00', searxng: null,
    backends: 'ollama', engines: 1, task_model: st.task, task_candidates: [{ name: 'llama3.2:3b', size: 2 * GIB }, { name: 'qwen3:4b', size: 2.6 * GIB }] });
  if (p === '/api/webui/tasks') { st.task = body.model; return json({ ok: true, model: body.model, job: null }); }
  if (p.startsWith('/api/optimize')) return json({ t: 1, hardware: { class: 'gpu-m', label: 'x', gpus: ['AMD Radeon RX 7800 XT'], vram: 16 * GIB, ram_total: 15.5 * GIB, ram_avail: 9 * GIB, cores: 12, cpu: 'c', gpu_room: 13 * GIB, ram_room: 7 * GIB, gpu_gbps: 405, gpu_theory: 624, calibrated: false, ram_gbps: 18, ram_measured: false, strategy: 'Stratégie.' },
    engines: [], actions: [], score: { score: 50, todo: 0, done: 0, option: 0, blocked: 0, na: 0 }, headline: null, live: {},
    routes: [{ name: 'qwen3:14b', weights: 9.3 * GIB, moe: false, tps: 38.1, measured: null, gap_pct: null, engine: 'ollama', state: 'ok', where: 'Entièrement sur la carte', go: '#optimize/fit' }] });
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
// Données affichées telles quelles (noms de plugins, de modèles) : retirées avant de chercher du français resté dans la page.
const DATA = ['Générer des présentations PowerPoint', 'Wikipédia', 'Réflexion activable (Qwen3)', 'geant:70b', 'petit:8k'];
const FR_WORDS = /\b(le|la|les|des|une|du|pour|avec|sans|est|sont|aux|et|ou|pas|sur|dans|chaque|jamais|depuis|aucun|aucune|après|requête|requêtes|modèle|modèles|mémoire|moteur|carte)\b|[éèêëàâùûîïôç]/i;
function leftovers(w, sel) {
  const rest = [], clean = (s) => DATA.reduce((a, d) => a.split(d).join(''), s);
  for (const root of w.document.querySelectorAll(sel)) {
    const walk = (nd) => {
      if (nd.nodeType === 3) { const t = clean(nd.data.replace(/\s+/g, ' ').trim()); if (t && FR_WORDS.test(t)) rest.push(t); return; }
      if (nd.nodeType !== 1 || nd.closest('pre, code, textarea, .no-i18n')) return;
      for (const a of ['placeholder', 'title', 'aria-label']) { const v = nd.getAttribute(a); if (v && FR_WORDS.test(clean(v))) rest.push(a + ': ' + v); }
      nd.childNodes.forEach(walk);
    };
    walk(root);
  }
  return [...new Set(rest)];
}
(async () => {
  // ------------------------------------------------------------ français : le parcours complet
  let w = make('fr'), d = w.document, $ = (s) => d.querySelector(s), $$ = (s) => [...d.querySelectorAll(s)];
  const go = async (h) => { w.location.hash = h; w.dispatchEvent(new w.HashChangeEvent('hashchange')); await sleep(60); };
  const click = (e) => e.dispatchEvent(new w.MouseEvent('click', { bubbles: true }));
  const text = (s) => ($(s) ? $(s).textContent.replace(/\s+/g, ' ').trim() : '');
  await until(() => !$('#app').classList.contains('hidden'));
  await go('#assistant');
  ok(await until(() => $('#wz-model')) && !$('#view-assistant').classList.contains('hidden') && $('#nav a[href="#assistant"]').getAttribute('aria-current') === 'page' && text('#crumb').includes('Assistant de bascule'),
    'écran « Assistant de bascule » dans le menu Performance');
  ok($$('#wz-steps li').length === 4 && $('#wz-steps li.on').textContent.includes('Besoin') && $('#wz-steps li.on').getAttribute('aria-current') === 'step', 'quatre étapes, « Besoin » en cours');
  ok($$('input[name=wz-usage]').length === 4 && $('input[name=wz-usage]:checked').value === 'chat' && $('#wz-ctx').value === '8192' && $('#wz-par').value === '1' && $$('#wz-model option').length === 2 && $('#wz-model').value === 'qwen3:30b-a3b',
    'étape 1 : quatre usages, le modèle le plus demandé choisi, contexte et parallélisme de la conversation');
  ok($$('.wz-form label[for]').every((l) => d.getElementById(l.getAttribute('for'))) && $$('.wz-needs input[type=checkbox]').length === 3 && $('.wz-form fieldset legend'), 'champs étiquetés, besoins à cocher regroupés sous une légende');
  const agent = $('input[name=wz-usage][value=agent]'); agent.checked = true; agent.dispatchEvent(new w.Event('change', { bubbles: true })); await sleep(30);
  ok($('#wz-ctx').value === '32768' && $$('.wz-needs input')[0].checked && $('.wz-choice.on input').value === 'agent', 'usage « Développement et agents » : contexte de 32768 jetons, outils cochés');
  $('#wz-par').value = '99'; $('#wz-par').dispatchEvent(new w.Event('change', { bubbles: true }));
  ok($('#wz-par').value === '8', 'requêtes simultanées bornées au maximum');
  $('#wz-par').value = '1'; $('#wz-par').dispatchEvent(new w.Event('change', { bubbles: true }));
  calls.length = 0;
  $('.wz-form').dispatchEvent(new w.Event('submit', { bubbles: true, cancelable: true }));
  ok(await until(() => $('#wz-table')), 'étape 2 affichée après « Comparer les moteurs »');
  const q = new URLSearchParams(calls.find((c) => c[1].startsWith('/api/switch?'))[1].split('?')[1]);
  ok(q.get('model') === 'qwen3:30b-a3b' && q.get('usage') === 'agent' && q.get('ctx') === '32768' && q.get('parallel') === '1' && q.get('tools') === '1' && q.get('images') === '0', 'la comparaison est demandée pour le besoin saisi');
  const row = (t) => $('#wz-table tr[data-tech=' + t + ']'), pick = async (t) => { click(row(t).querySelector('.wz-pick')); await until(() => $('#wz-fiche').dataset.tech === t); };
  ok($$('#wz-table tbody tr').map((r) => r.dataset.tech).join() === 'ollama,llamacpp,strata,vllm' && $$('#wz-body > .card').length === 2 && $('#wz-table caption'), 'un tableau court, une ligne par moteur, et une seule fiche : deux cartes sur l\'écran');
  ok(row('llamacpp').textContent.includes('Conseillé') && row('ollama').textContent.includes('En place') && row('strata').textContent.includes('Impossible ici') && row('vllm').textContent.includes('Non intégré') && $('#wz-steps li.on').textContent.includes('Comparaison'),
    'llama.cpp conseillé, Ollama en place, Strata impossible ici, vLLM non intégré');
  ok(/^\d+,\d$/.test(row('llamacpp').querySelector('td.num strong').textContent) && row('ollama').textContent.includes('mesuré : 6,2') && row('strata').querySelector('td.over') && row('llamacpp').querySelectorAll('td.wz-wide').length === 3,
    'par ligne : débit estimé, mesure du moteur en place, mémoire (dépassée en rouge) ; colonnes de mémoire masquables sur petit écran');
  ok($('#wz-fiche').dataset.tech === 'llamacpp' && row('llamacpp').classList.contains('on') && row('llamacpp').querySelector('.wz-pick').getAttribute('aria-pressed') === 'true' && row('ollama').querySelector('.wz-pick').getAttribute('aria-pressed') === 'false',
    'la fiche du moteur conseillé est ouverte d\'emblée');
  ok($('#wz-fiche').querySelectorAll('.meter').length === 2 && $('#wz-fiche').textContent.includes('À savoir') && $('#wz-fiche details.fold') && $('#wz-choose').textContent === 'Choisir llama.cpp' && $('#wz-choose').classList.contains('primary'),
    'fiche : mémoire vidéo et système, limites visibles, notes repliées, bouton « Choisir » en tête');
  await pick('strata');
  ok(row('strata').classList.contains('on') && !$('#wz-choose') && $('#wz-fiche').textContent.includes('Bloquant') && [...$('#wz-fiche').querySelectorAll('.wz-cols > div > div')].every((c) => !c.textContent.includes('À vérifier')) && d.activeElement === row('strata').querySelector('.wz-pick'),
    'choisir une ligne ouvre sa fiche (le focus reste sur la ligne) ; fiche écartée : seul ce qui bloque est déplié, pas de bouton');
  await pick('vllm');
  ok(!$('#wz-choose') && $('#wz-fiche').textContent.includes('Évaluation seule') && $('#wz-fiche').textContent.includes('sans débordement'), 'vLLM : évaluation seule, la raison en clair');
  await pick('ollama');
  ok($('#wz-fiche').textContent.includes('Mesuré sur 7 jours') && $('#wz-choose').textContent === 'Choisir Ollama' && !$('#wz-choose').classList.contains('primary'), 'Ollama : mesure sur sept jours, choix possible sans être mis en avant');
  ok(text('.wz-sum h2').includes('% de débit en plus que Ollama') && $('.wz-sum .wz-pills').textContent.includes('32768 jetons') && $$('.wz-notes li').length >= 1 && !$('.wz-notes-d').open, 'résumé en une phrase, rappel du besoin, notes repliées');
  await pick('llamacpp'); click($('#wz-choose'));
  ok(await until(() => $('#wz-apply')) && text('#wz-body h2') === 'Basculer vers llama.cpp' && $$('.wz-ol li').length === 2 && $('.wz-ol li').textContent.includes('Créer un moteur llama.cpp'), 'étape 3 : ce qui sera fait');
  ok($('#wz-body').textContent.includes('Réglages retenus pour ce serveur (') && $('#wz-body').textContent.includes('Après la bascule vers llama.cpp') && $('#wz-body').textContent.includes('Ce que vous acceptez') && !$('#wz-apply').disabled && d.activeElement === $('#wz-body h2')
    && $$('#wz-body > .card').length === 1, 'une seule carte : étapes, débit attendu, limites acceptées, réglages repliés ; le titre de l\'étape reçoit le focus');
  st.applyFail = true; calls.length = 0; click($('#wz-apply'));
  ok(await until(() => $('#wz-body [role=alert]')) && $('#wz-body [role=alert]').textContent.includes('n\'est pas installé') && $('#wz-apply') && !$('#wz-apply').disabled, 'bascule refusée par le serveur : message dans la page, on peut réessayer');
  st.applyFail = false; calls.length = 0; click($('#wz-apply'));
  ok(await until(() => text('#wz-body h2') === 'Bascule faite vers llama.cpp'), 'étape 4 : bascule faite');
  const ap = calls.find((c) => c[1] === '/api/switch/apply');
  ok(ap[0] === 'POST' && ap[2].model === 'qwen3:30b-a3b' && ap[2].tech === 'llamacpp' && ap[2].need.usage === 'agent' && ap[2].need.ctx === 32768 && !('settings' in ap[2]), 'la bascule envoie le modèle, le moteur et le besoin, jamais des réglages');
  ok($$('.wz-ol li').length === 1 && $('#wz-steps li.on').textContent.includes('Vérification') && $('#wz-body a.btn').getAttribute('href') === '#llamacpp/engine', 'étapes faites, lien vers l\'écran du moteur');
  calls.length = 0; click($$('#wz-body .row button')[0]);
  ok(await until(() => calls.some((c) => c[1] === '/api/bench/run')) && calls.find((c) => c[1] === '/api/bench/run')[2].model === 'qwen3:30b-a3b' && await until(() => w.location.hash === '#perf/bench'), '« Mesurer le débit réel » lance la mesure et ouvre l\'écran des mesures');
  // --- préalable manquant : on voit le plan, on ne peut pas appliquer
  const restart = async () => { await go('#optimize/routes'); await until(() => $('#opt-routes button')); click($('#opt-routes button')); await until(() => w.location.hash === '#assistant' && $('.wz-form')); };
  st.kase = 'moe_chat'; await restart();
  $('.wz-form').dispatchEvent(new w.Event('submit', { bubbles: true, cancelable: true })); await until(() => $('#wz-table'));
  await pick('llamacpp'); click($('#wz-choose')); await until(() => $('#wz-apply'));
  ok($('#wz-apply').disabled && $('#wz-body').textContent.includes('À faire avant') && $('.wz-block a[href="#llamacpp/program"]'), 'programme llama.cpp absent : « À faire avant » avec le lien, bouton de bascule désactivé');
  click($$('#wz-body .row button')[1]);
  ok(await until(() => $('#wz-table')) && $('#wz-steps li.on').textContent.includes('Comparaison'), '« Revenir à la comparaison »');
  click($('#wz-edit'));
  ok(await until(() => $('.wz-form')) && $('input[name=wz-usage]:checked').value === 'agent', '« Modifier le besoin » : retour à l\'étape 1, besoin conservé');
  // --- même moteur qu'aujourd'hui : une seule ligne de débit
  st.kase = 'moe_engine'; $('.wz-form').dispatchEvent(new w.Event('submit', { bubbles: true, cancelable: true })); await until(() => $('#wz-table'));
  await pick('llamacpp'); click($('#wz-choose')); await until(() => $('#wz-apply'));
  ok($('#wz-body').textContent.includes('Débit estimé avec ces réglages') && !$('#wz-body').textContent.includes('Aujourd\'hui avec') && $('.wz-ol li').textContent.includes('Modifier le moteur « qwen30 »'), 'moteur déjà en place : modification, une seule ligne de débit');
  // --- entrée depuis Optimisation
  st.kase = 'dense_chat'; await go('#optimize/routes');
  ok(await until(() => $('#opt-routes button')) && $('#opt-routes button').getAttribute('aria-label') === 'Comparer les moteurs pour qwen3:14b', 'Optimisation > Moteur par modèle : bouton « Comparer » par modèle');
  click($('#opt-routes button'));
  ok(await until(() => w.location.hash === '#assistant' && $('#wz-model') && $('#wz-model').value === 'qwen3:14b') && $('#wz-steps li.on').textContent.includes('Besoin'), 'il ouvre l\'assistant sur ce modèle, à la première étape');
  // --- Open WebUI : tâches de fond
  await go('#webui/engines');
  ok(await until(() => !$('#webui-tasks').classList.contains('hidden') && $$('#webui-tasks-form select option').length === 3) && $('#webui-tasks-form select').value === '', 'Open WebUI : carte « Tâches de fond », le modèle de la conversation par défaut et deux petits modèles');
  ok($$('#view-webui > .subtabs a').map((a) => a.textContent).join() === 'Vue d\'ensemble,Plugins,Open Terminal,Moteurs et tâches,Accès' && $('#view-webui > .subtabs a.active').dataset.key === 'engines'
    && !$('#panel-webui-engines').classList.contains('hidden') && $('#panel-webui-overview').classList.contains('hidden') && $('#webui-backends').parentElement === $('#webui-tasks').parentElement,
    'Open WebUI en cinq onglets au lieu d\'une page empilée ; moteurs d\'inférence et tâches de fond dans le même onglet');
  $('#webui-tasks-form select').value = 'llama3.2:3b'; calls.length = 0;
  $('#webui-tasks-form').dispatchEvent(new w.Event('submit', { bubbles: true, cancelable: true }));
  ok(await until(() => calls.some((c) => c[1] === '/api/webui/tasks')) && calls.find((c) => c[1] === '/api/webui/tasks')[2].model === 'llama3.2:3b' && await until(() => text('#webui-tasks-msg') === 'Enregistré.'), 'modèle des tâches de fond enregistré');
  ok(await until(() => $('#webui-tasks-form select').value === 'llama3.2:3b'), 'le choix enregistré est affiché');
  st.deployed = false; click($('#webui-refresh'));
  ok(await until(() => $$('#view-webui > .subtabs a:not(.hidden)').map((a) => a.dataset.key).join() === 'overview') && $('#view-webui > .subtabs a.active').dataset.key === 'overview' && !$('#panel-webui-overview').classList.contains('hidden')
    && !$('#webui-deploy').classList.contains('hidden'), 'Open WebUI non déployé : seul l\'onglet « Vue d\'ensemble » reste, avec le formulaire de déploiement');
  st.deployed = true;
  // --- compte sans droits d'administration
  st.role = 'utilisateur'; w.close(); w = make('fr'); d = w.document; $ = (s) => d.querySelector(s);
  await until(() => !$('#app').classList.contains('hidden'));
  w.location.hash = '#assistant'; w.dispatchEvent(new w.HashChangeEvent('hashchange')); await sleep(80);
  ok($('#view-assistant').classList.contains('hidden') && $('#nav a[href="#assistant"]').classList.contains('hidden'), 'utilisateur simple : pas d\'assistant, ni dans le menu ni par l\'adresse');
  w.close(); st.role = 'admin';
  // --- aucun modèle installé
  st.models = false; w = make('fr'); d = w.document; $ = (s) => d.querySelector(s);
  await until(() => !$('#app').classList.contains('hidden'));
  w.location.hash = '#assistant'; w.dispatchEvent(new w.HashChangeEvent('hashchange'));
  ok(await until(() => $('#wz-body h2') && $('#wz-body h2').textContent === 'Aucun modèle à comparer') && $('#wz-body a[href="#models/add"]'), 'aucun modèle installé : message et lien pour en ajouter un');
  w.close(); st.models = true;
  // ------------------------------------------------------------ anglais : tout ce que le serveur peut écrire est traduit
  w = make('en'); d = w.document; $ = (s) => d.querySelector(s); $$ = (s) => [...d.querySelectorAll(s)];
  await until(() => !$('#app').classList.contains('hidden'));
  w.location.hash = '#assistant'; w.dispatchEvent(new w.HashChangeEvent('hashchange'));
  ok(await until(() => $('#wz-model') && $('#wz-steps li.on').textContent.includes('Need')) && await until(() => leftovers(w, '#view-assistant').length === 0), 'anglais, étape 1 : aucun texte français (' + leftovers(w, '#view-assistant').slice(0, 3).join(' | ') + ')');
  for (const k of Object.keys(FIX.cases)) {
    st.kase = k;
    if (!$('.wz-form')) { $('#wz-edit').dispatchEvent(new w.MouseEvent('click', { bubbles: true })); await until(() => $('.wz-form')); }
    $('.wz-form').dispatchEvent(new w.Event('submit', { bubbles: true, cancelable: true })); await until(() => $('#wz-table'));
    const bad = [];
    for (const o of FIX.cases[k].options) {   // chaque fiche, notes dépliées, puis l'étape « Bascule » quand elle existe
      $('#wz-table tr[data-tech=' + o.tech + '] .wz-pick').dispatchEvent(new w.MouseEvent('click', { bubbles: true })); await until(() => $('#wz-fiche').dataset.tech === o.tech);
      for (const det of $$('#wz-body details')) det.open = true;
      if (!(await until(() => leftovers(w, '#view-assistant').length === 0, 2500))) bad.push(...leftovers(w, '#view-assistant').slice(0, 3));
      if (!$('#wz-choose')) continue;
      $('#wz-choose').dispatchEvent(new w.MouseEvent('click', { bubbles: true })); await until(() => $('#wz-apply'));
      for (const det of $$('#wz-body details')) det.open = true;
      if (!(await until(() => leftovers(w, '#view-assistant').length === 0, 2500))) bad.push(...leftovers(w, '#view-assistant').slice(0, 3));
      $$('#wz-body .row button')[1].dispatchEvent(new w.MouseEvent('click', { bubbles: true })); await until(() => $('#wz-table'));
    }
    ok(bad.length === 0, 'anglais, cas « ' + k + ' » : les quatre fiches et les bascules possibles sans texte français' + (bad.length ? ' (' + bad.slice(0, 4).join(' | ') + ')' : ''));
  }
  st.kase = 'moe_agent_ready'; $('#wz-edit').dispatchEvent(new w.MouseEvent('click', { bubbles: true })); await until(() => $('.wz-form'));
  $('.wz-form').dispatchEvent(new w.Event('submit', { bubbles: true, cancelable: true })); await until(() => $('#wz-table'));
  $('#wz-choose').dispatchEvent(new w.MouseEvent('click', { bubbles: true })); await until(() => $('#wz-apply'));
  $('#wz-apply').dispatchEvent(new w.MouseEvent('click', { bubbles: true }));
  ok(await until(() => /Switched to llama\.cpp/.test($('#wz-body h2').textContent)) && await until(() => leftovers(w, '#view-assistant').length === 0), 'anglais, étape 4 : aucun texte français (' + leftovers(w, '#view-assistant').slice(0, 3).join(' | ') + ')');
  w.location.hash = '#webui/engines'; w.dispatchEvent(new w.HashChangeEvent('hashchange'));
  ok(await until(() => !$('#webui-tasks').classList.contains('hidden')) && await until(() => leftovers(w, '#webui-tasks, #view-webui > .subtabs').length === 0), 'anglais, onglets d\'Open WebUI et carte « Tâches de fond » : aucun texte français (' + leftovers(w, '#webui-tasks, #view-webui > .subtabs').slice(0, 3).join(' | ') + ')');
  w.close();
  console.log('\n' + n + ' vérifications réussies');
  process.exit(0);
})().catch((e) => { console.error(e); process.exit(1); });
