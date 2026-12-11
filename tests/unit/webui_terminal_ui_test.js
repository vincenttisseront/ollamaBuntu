// Console web, écran Open WebUI : carte « Open Terminal » (déploiement, réglages, actions) et « Pack recommandé » de plugins, français puis anglais.
// Prérequis : jsdom (NODE_PATH).   Usage : node tests/unit/webui_terminal_ui_test.js
const { JSDOM } = require('jsdom');
const fs = require('fs'), path = require('path');
const WEB = path.join(__dirname, '..', '..', 'src', 'rootfs', 'usr', 'local', 'lib', 'ollamabuntu', 'admin', 'web');
const html = fs.readFileSync(path.join(WEB, 'index.html'), 'utf8'), js = fs.readFileSync(path.join(WEB, 'app.js'), 'utf8');
const EN = JSON.parse(fs.readFileSync(path.join(WEB, 'i18n', 'en.json'), 'utf8'));
let n = 0;
process.on('unhandledRejection', () => {});
const ok = (c, m) => { n++; console.log((c ? `[${String(n).padStart(2, '0')}] OK   - ` : `[${String(n).padStart(2, '0')}] ÉCHEC - `) + m); if (!c) process.exit(1); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(fn, ms = 4000) { const t = Date.now(); while (Date.now() - t < ms) { try { if (fn()) return true; } catch (e) { /* attente */ } await sleep(40); } return false; }
const json = (o, status = 200) => ({ ok: status < 400, status, json: async () => o, blob: async () => ({}) });
const FR_WORDS = /\b(le|la|les|des|une|du|pour|avec|sans|est|sont|aux|et|ou|pas|sur|dans|chaque|jamais|depuis|aucun|aucune|après|requête|requêtes|modèle|modèles|mémoire|moteur|carte|tout|tous|accès|déployer|installer|processeurs)\b|[éèêëàâùûîïôç]/i;
function leftovers(w, sel) {
  const rest = [];
  for (const nd of w.document.querySelectorAll(sel + ' *')) {
    if (nd.closest('pre, code, script, style')) continue;
    for (const c of nd.childNodes) if (c.nodeType === 3) { const s = c.data.replace(/\s+/g, ' ').trim(); if (s && FR_WORDS.test(s)) rest.push(s); }
    for (const a of ['placeholder', 'title', 'aria-label']) { const v = nd.getAttribute(a); if (v && FR_WORDS.test(v)) rest.push(a + ': ' + v); }
  }
  return rest;
}
const PIN = 'https://github.com/Haervwe/open-webui-tools/blob/' + 'c'.repeat(40) + '/';
const CATALOG = [
  { title: 'Wikipédia', source: PIN + 'tools/wiki_search_tool.py', file: 'tools/wiki_search_tool.py', kind: 'tool', sha256: '1'.repeat(64), description: 'Outil : cherche et lit des articles Wikipédia (résumé, sections, images, références). Licence MIT.' },
  { title: 'Recherche d\'images', source: PIN + 'tools/searxng_image_search_tool.py', file: 'tools/searxng_image_search_tool.py', kind: 'tool', sha256: '2'.repeat(64), description: 'Outil : trouve des images sur le Web avec le SearXNG de ce serveur. Licence MIT.' },
  { title: 'Réflexion activable (Qwen3)', source: PIN + 'filters/disable_thinking_ollama_toggle_filter.py', file: 'filters/disable_thinking_ollama_toggle_filter.py', kind: 'filter', sha256: '3'.repeat(64), description: 'Filtre : un bouton dans la conversation coupe la réflexion des modèles qui raisonnent (Qwen3...), pour des réponses plus rapides. Licence MIT.' },
];
const calls = []; let term, installErr = {};
const notDeployed = () => ({ deployed: false, available: true, reason: '', config: { network: 'packages', access: 'all', memory: '4g', cpus: 2, uploads: true }, status: { container: null, running: false, healthy: false }, port: 8003, memory_options: ['2g', '3g', '4g', '6g', '8g', '12g'] });
async function fakeFetch(p, o = {}) {
  const body = o.body ? JSON.parse(o.body) : undefined;
  calls.push([o.method || 'GET', p, body]);
  if (p === '/api/ping') return json({ ok: true, version: 'v', lang: 'fr', boot: 'x' });
  if (p === '/api/session') return json({ user: 'adm', role: 'admin', version: 'v' });
  if (p === '/api/webui') return json({ docker: true, configured: true, container: 'running', running: true, healthy: true, version: '0.14.0', latest: '0.14.0', tls_port: 8443, admin_email: 'a@x.fr', public_url: '', started: '2026-12-11 08:00:00', searxng: null });
  if (p === '/api/webui/sso') return json({ enabled: false, name: 'SSO', issuer: '', client_id: '', scopes: 'openid', redirect_base: '', signup: true, merge_by_email: true, login_form: true, allowed_domains: '' });
  if (p === '/api/webui/plugins') return json({ catalog: CATALOG, available: true, items: [], reason: '' });
  if (p === '/api/webui/terminal') {
    if ((o.method || 'GET') === 'POST') { term.config = Object.assign({}, term.config, body); return json({ ok: true, job: 'j2', terminal: term }); }
    return json(term);
  }
  if (p === '/api/webui/terminal/deploy') { term = Object.assign(notDeployed(), { deployed: true, config: Object.assign({}, body), status: { container: 'running', running: true, healthy: true, started: '2026-12-11 08:05:00' } }); return json({ ok: true, job: 'j1', terminal: term }); }
  if (p === '/api/webui/plugins/install') { const e = installErr[body.file]; return e ? json({ error: e }, 400) : json({ ok: true, result: 'installed', id: 'x', requirements: [], setup: [], warning: '' }); }
  if (p === '/api/action') return json({ ok: true });
  if (p === '/api/jobs') return json({ jobs: [] });
  if (p.startsWith('/api/jobs/')) return json({ id: 'j1', done: true, ok: true, log: '', title: 'Déploiement d\'Open Terminal' });
  return json({});
}
function make(lang) {
  const dom = new JSDOM(html, { url: 'https://srv/', runScripts: 'outside-only', pretendToBeVisual: true });
  const w = dom.window;
  if (lang) w.localStorage.setItem('ob-lang', lang);
  w.fetch = async (p, o) => (p === '/i18n/en.json' ? json(EN) : fakeFetch(p, o));
  w.TextDecoder = TextDecoder; w.Element.prototype.scrollIntoView = () => {};
  w.eval(js);
  return w;
}
async function run(l) {
  const lang = l || 'fr', L = (a, b) => (lang === 'en' ? b : a); calls.length = 0; term = notDeployed(); installErr = {};
  const w = make(l), $ = (s) => w.document.querySelector(s), $$ = (s) => [...w.document.querySelectorAll(s)];
  ok(await until(() => !$('#app').classList.contains('hidden')), lang + ' : console affichée');
  w.location.hash = '#webui';
  ok(await until(() => !$('#webui-terminal').classList.contains('hidden') && $('#terminal-state').textContent.includes(L('non déployé', 'not deployed'))), lang + ' : carte Open Terminal visible, non déployé');
  const f = $('#terminal-form');
  ok($$('#terminal-form select[name=memory] option').length === 6 && f.elements.memory.value === '4g' && f.elements.network.value === 'packages' && f.elements.access.value === 'all' && f.elements.uploads.checked, lang + ' : réglages par défaut affichés');
  ok($('#terminal-submit').textContent === L('Déployer', 'Deploy') && !$('#terminal-submit').disabled, lang + ' : bouton Déployer');
  if (lang === 'en') { const rest = leftovers(w, '#webui-terminal'); ok(rest.length === 0, 'EN : carte Open Terminal traduite' + (rest.length ? ' (reste : ' + rest.slice(0, 3).join(' | ') + ')' : '')); }
  // Internet complet : confirmation, annulée
  f.elements.network.value = 'internet'; f.elements.memory.value = '6g'; f.elements.cpus.value = '3'; f.elements.access.value = 'admins';
  calls.length = 0; f.dispatchEvent(new w.Event('submit', { cancelable: true }));
  ok(await until(() => !$('#modal').classList.contains('hidden') && $('#modal').textContent.includes(L('accès complet à Internet', 'full Internet access'))), lang + ' : Internet complet : confirmation demandée');
  $('#modal-cancel').click(); await sleep(150);
  ok(!calls.some((c) => c[1] === '/api/webui/terminal/deploy'), lang + ' : annulé : rien n\'est envoyé');
  f.elements.network.value = 'packages'; calls.length = 0; f.dispatchEvent(new w.Event('submit', { cancelable: true }));
  ok(await until(() => calls.some((c) => c[1] === '/api/webui/terminal/deploy' && c[2].network === 'packages' && c[2].memory === '6g' && c[2].cpus === 3 && c[2].access === 'admins' && c[2].uploads === true)), lang + ' : déploiement envoyé avec les réglages (types corrects)');
  ok(await until(() => $('#terminal-state').textContent.includes(L('en service', 'running')) && $('#terminal-submit').textContent === L('Enregistrer et appliquer', 'Save and apply')), lang + ' : après déploiement : en service, bouton Enregistrer');
  ok($('#terminal-state').textContent.includes('127.0.0.1:8003') && $$('#terminal-state button').length === 5, lang + ' : adresse interne et actions (mettre à jour, redémarrer, arrêter, supprimer, tout supprimer)');
  if (lang === 'en') { const rest = leftovers(w, '#webui-terminal'); ok(rest.length === 0, 'EN : carte déployée traduite' + (rest.length ? ' (reste : ' + rest.slice(0, 3).join(' | ') + ')' : '')); }
  calls.length = 0; f.elements.uploads.checked = false; f.dispatchEvent(new w.Event('submit', { cancelable: true }));
  ok(await until(() => calls.some((c) => c[0] === 'POST' && c[1] === '/api/webui/terminal' && c[2].uploads === false)), lang + ' : réglage enregistré (route de réglage, pas de redéploiement)');
  const purge = $$('#terminal-state button').find((b) => b.textContent === L('Tout supprimer', 'Remove everything'));
  calls.length = 0; purge.click();
  ok(await until(() => !$('#modal').classList.contains('hidden') && $('#modal').textContent.includes(L('espaces de travail', 'workspaces'))), lang + ' : tout supprimer : avertissement sur les espaces de travail');
  $('#modal-ok').click();
  ok(await until(() => calls.some((c) => c[1] === '/api/action' && c[2].action === 'terminal-purge')), lang + ' : action terminal-purge envoyée');
  // Pack recommandé
  ok(await until(() => $('#plugins-pack').textContent.includes('3') && !$('#plugins-pack').disabled), lang + ' : bouton du pack avec le nombre de plugins');
  if (lang === 'en') { const rest = leftovers(w, '#webui-plugins'); ok(rest.length === 0, 'EN : carte Plugins (pack compris) traduite' + (rest.length ? ' (reste : ' + rest.slice(0, 3).join(' | ') + ')' : '')); }
  installErr = { 'tools/searxng_image_search_tool.py': '« web_image_search_using_searxng » est déjà installé : cochez « Remplacer » pour le mettre à jour' };
  calls.length = 0; $('#plugins-pack').click();
  ok(await until(() => !$('#modal').classList.contains('hidden')) && !calls.some((c) => c[1] === '/api/webui/plugins/install'), lang + ' : pack : confirmation d\'abord');
  $('#modal-ok').click();
  ok(await until(() => calls.filter((c) => c[1] === '/api/webui/plugins/install').length === 3), lang + ' : pack : chaque plugin installé tour à tour');
  const inst = calls.filter((c) => c[1] === '/api/webui/plugins/install');
  ok(inst.every((c, i) => c[2].source === CATALOG[i].source && c[2].file === CATALOG[i].file && c[2].sha256 === CATALOG[i].sha256 && c[2].replace === false), lang + ' : pack : source, fichier et empreinte épinglés, sans remplacement');
  ok(await until(() => $('#plugins-pack-msg').textContent.includes(L('2 installé(s), 1 déjà présent(s).', '2 installed, 1 already present.'))), lang + ' : pack : bilan (déjà installé compté à part, pas en échec)');
  installErr = { 'tools/wiki_search_tool.py': 'Open WebUI : erreur 500' }; calls.length = 0; $('#plugins-pack').click();
  await until(() => !$('#modal').classList.contains('hidden')); $('#modal-ok').click();
  ok(await until(() => $('#plugins-pack-msg').classList.contains('error') && $('#plugins-pack-msg').textContent.includes(L('1 en échec', '1 failed'))), lang + ' : pack : échec signalé, les autres plugins installés quand même');
}
(async () => { await run(); await run('en'); console.log('\n' + n + ' vérifications réussies'); process.exit(0); })();
