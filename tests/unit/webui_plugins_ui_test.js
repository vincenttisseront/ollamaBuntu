// Console web, écran Open WebUI : carte « Plugins » (liste, prévisualisation, installation, activation, réglages, suppression), français puis anglais.
// Prérequis : jsdom (NODE_PATH).   Usage : node tests/unit/webui_plugins_ui_test.js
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
const FR_WORDS = /\b(le|la|les|des|une|du|pour|avec|sans|est|sont|aux|et|ou|pas|sur|dans|chaque|jamais|depuis|aucun|aucune|après|requête|requêtes|modèle|modèles|mémoire|moteur|carte)\b|[éèêëàâùûîïôç]/i;
function leftovers(w, sel) {
  const rest = [];
  for (const nd of w.document.querySelectorAll(sel + ' *')) {
    if (nd.closest('pre, code, script, style')) continue;
    for (const c of nd.childNodes) if (c.nodeType === 3) { const s = c.data.replace(/\s+/g, ' ').trim(); if (s && FR_WORDS.test(s) && !/^(dense30|gemma4|qwen3|AMD|radeon_icd|SHA-256|\/var)/.test(s) && !/boom/.test(s)) rest.push(s); }
    for (const a of ['placeholder', 'title', 'aria-label']) { const v = nd.getAttribute(a); if (v && FR_WORDS.test(v)) rest.push(a + ': ' + v); }
  }
  return rest;
}

const calls = []; let items = [], available = true, previewErr = null, suggestOut = null, suggestErr = null, slidesOut = null;
const A = { file: 'generate_slides.py', kind: 'tool', family: 'tool', id: 'generate_slides', title: 'Generate Slides', description: 'Builds a pptx file', version: '0.3.1', author: 'x', license: 'MIT', requirements: ['python-pptx', 'pillow'], size: 52000, sha256: 'ab'.repeat(32), sensitive: ['accès réseau'] };
async function fakeFetch(p, o = {}) {
  const body = o.body ? JSON.parse(o.body) : undefined;
  calls.push([o.method || 'GET', p, body]);
  if (p === '/api/ping') return json({ ok: true, version: 'v', lang: 'fr', boot: 'x' });
  if (p === '/api/session') return json({ user: 'adm', role: 'admin', version: 'v' });
  if (p === '/api/webui') return json({ docker: true, configured: true, container: 'running', running: true, healthy: true, version: '0.6', latest: '0.6', tls_port: 8443, admin_email: 'a@x.fr', public_url: '', started: '2026-11-17 10:00:00', searxng: null });
  if (p === '/api/webui/sso') return json({ enabled: false, name: 'SSO', issuer: '', client_id: '', scopes: 'openid', redirect_base: '', signup: true, merge_by_email: true, login_form: true, allowed_domains: '' });
  if (p === '/api/webui/plugins') return json({ catalog: [{ title: 'Générer des présentations PowerPoint', source: 'https://github.com/ianustec/openwebui-generate-slides', kind: 'tool', description: 'Outil' }], available, items, chat_models: ['llama3.2:3b', 'qwen3:14b'], reason: available ? '' : 'Le conteneur Open WebUI est arrêté.' });
  if (p === '/api/webui/plugins/preview') return previewErr ? json({ error: previewErr }, 404) : json({ plugins: [A] });
  if (p === '/api/webui/plugins/suggest') return suggestErr ? json({ error: suggestErr }, 502) : json(suggestOut);
  if (p === '/api/webui/plugins/install') { items = [{ family: 'tool', id: 'generate_slides', name: 'Generate Slides', kind: 'tool', description: 'Builds a pptx file', version: '0.3.1', active: null, global: null }, { family: 'function', id: 'gen', name: 'Mon pipe', kind: 'pipe', description: '', version: '', active: false, global: false }]; return json({ ok: true, result: 'installed', id: 'generate_slides', requirements: A.requirements }); }
  if (p === '/api/webui/plugins/toggle') { const it = items.find((x) => x.id === body.id); it[body.field === 'active' ? 'active' : 'global'] = !it[body.field === 'active' ? 'active' : 'global']; return json({ ok: true }); }
  if (p === '/api/webui/plugins/slides-assistant') return slidesOut.error ? json(slidesOut, 400) : json(slidesOut);
  if (p === '/api/webui/plugins/delete') { items = items.filter((x) => x.id !== body.id); return json({ ok: true }); }
  if (p.startsWith('/api/webui/plugins/valves') && (o.method || 'GET') === 'GET') return json({ fields: [{ key: 'unsplash_access_key', label: 'Clé Unsplash', help: '', type: 'text', options: [], default: '', value: 'k1', secret: true, required: false }, { key: 'emit_status', label: 'Statut', help: '', type: 'bool', options: [], default: true, value: true, secret: false, required: false }] });
  if (p === '/api/webui/plugins/valves') return json({ ok: true });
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
  const lang = l || 'fr', L = (a, b) => (lang === 'en' ? b : a); calls.length = 0; items = []; available = true;
  const w = make(l), $ = (s) => w.document.querySelector(s), $$ = (s) => [...w.document.querySelectorAll(s)];
  ok(await until(() => !$('#app').classList.contains('hidden')), lang + ' : console affichée');
  w.location.hash = '#webui';
  ok(await until(() => !$('#webui-plugins').classList.contains('hidden') && $('#plugins-catalog button')), lang + ' : carte Plugins visible et catalogue proposé');
  ok($('#plugins-list').textContent.includes(L('Aucun plugin installé', 'No plugin installed')), lang + ' : liste vide expliquée');
  if (lang === 'en') { const rest = leftovers(w, '#webui-plugins'); ok(rest.length === 0, 'EN : carte entièrement traduite' + (rest.length ? ' (reste : ' + rest.slice(0, 3).join(' | ') + ')' : '')); }
  $('#plugins-catalog button').click();
  ok(await until(() => calls.some((c) => c[1] === '/api/webui/plugins/preview' && c[2].source === 'https://github.com/ianustec/openwebui-generate-slides')), lang + ' : le catalogue lance la prévisualisation de sa source');
  ok(await until(() => $('#plugins-preview').textContent.includes('Generate Slides') && $('#plugins-preview').textContent.includes('python-pptx')), lang + ' : prévisualisation : titre, dépendances');
  ok($('#plugins-preview').textContent.includes('accès réseau') || $('#plugins-preview').textContent.includes('network access'), lang + ' : appels à vérifier affichés');
  if (lang === 'en') { const rest = leftovers(w, '#plugins-preview'); ok(rest.length === 0, 'EN : prévisualisation traduite' + (rest.length ? ' (reste : ' + rest.slice(0, 3).join(' | ') + ')' : '')); }
  calls.length = 0; $('#plugins-preview .btn.primary').click();
  ok(await until(() => !$('#modal').classList.contains('hidden') && $('#modal').textContent.includes('github.com/ianustec')) && !calls.some((c) => c[1] === '/api/webui/plugins/install'), lang + ' : confirmation avec la source avant installation');
  $('#modal-ok').click();
  ok(await until(() => calls.some((c) => c[1] === '/api/webui/plugins/install' && c[2].file === 'generate_slides.py' && c[2].sha256 === A.sha256 && c[2].replace === false)), lang + ' : installation sur l\'empreinte prévisualisée');
  ok(await until(() => $$('#plugins-list .plugin-item').length === 2), lang + ' : liste rafraîchie (outil et pipe)');
  const tr = $$('#plugins-list .plugin-item'), boxes = tr[1].querySelectorAll('input[type=checkbox]');
  ok(tr[0].textContent.includes(L('par modèle', 'per model')) && boxes.length === 2, lang + ' : outil : pas d\'interrupteur ; pipe : actif et global');
  calls.length = 0; boxes[0].checked = true; boxes[0].dispatchEvent(new w.Event('change'));
  ok(await until(() => calls.some((c) => c[1] === '/api/webui/plugins/toggle' && c[2].id === 'gen' && c[2].field === 'active')), lang + ' : activation envoyée');
  calls.length = 0; tr[1].querySelector('button').click();
  ok(await until(() => !$('#modal').classList.contains('hidden') && $('#modal input[type=password]')), lang + ' : réglages : la clé est masquée');
  $('#modal input[type=password]').value = 'k2'; $('#modal input[type=password]').dispatchEvent(new w.Event('input'));
  $('#modal-ok').click();
  ok(await until(() => calls.some((c) => c[1] === '/api/webui/plugins/valves' && c[2].values.unsplash_access_key === 'k2' && c[2].values.emit_status === true)), lang + ' : réglages enregistrés avec leurs types');
  await sleep(100); if (!$('#modal').classList.contains('hidden')) $('#modal-ok').click();
  // assistant PowerPoint : visible quand l'outil de présentation est installé
  ok(!$('#plugins-slides').classList.contains('hidden') && $$('#plugins-slides-model option').map((o) => o.value).join() === 'llama3.2:3b,qwen3:14b' && $('#plugins-slides-model').value === 'qwen3:14b', lang + ' : assistant PowerPoint proposé, modèle Qwen3 présélectionné');
  if (lang === 'en') { const rest = leftovers(w, '#plugins-slides'); ok(rest.length === 0, 'EN : assistant PowerPoint traduit' + (rest.length ? ' (reste : ' + rest.slice(0, 3).join(' | ') + ')' : '')); }
  slidesOut = { ok: true, model: 'created', skill: 'created', base: 'qwen3:14b', warning: '' }; calls.length = 0; $('#plugins-slides-go').click();
  ok(await until(() => calls.some((c) => c[1] === '/api/webui/plugins/slides-assistant' && c[2].model === 'qwen3:14b')), lang + ' : assistant : modèle choisi envoyé');
  ok(await until(() => $('#plugins-slides-msg').textContent.includes(L('Assistant PowerPoint créé sur qwen3:14b', 'PowerPoint assistant created on qwen3:14b'))), lang + ' : assistant : résultat affiché');
  slidesOut = { ok: true, model: 'updated', skill: '', base: 'qwen3:14b', warning: "structure de l'outil non récupérée (x) : l'assistant est créé sans la compétence « slides-schema »" }; $('#plugins-slides-go').click();
  ok(await until(() => $('#plugins-slides-msg').textContent.includes(L('mis à jour', 'updated')) && $('#plugins-slides-msg').classList.contains('error') && $('#plugins-slides-msg').textContent.includes(L('sans la compétence', 'without the'))), lang + ' : assistant : avertissement affiché');
  slidesOut = { error: "installez d'abord l'outil « Générer des présentations PowerPoint »" }; $('#plugins-slides-go').click();
  ok(await until(() => $('#plugins-slides-msg').classList.contains('error') && $('#plugins-slides-msg').textContent.includes(L('installez d\'abord', 'install the'))), lang + ' : assistant : erreur du serveur expliquée');
  calls.length = 0; $$('#plugins-list .plugin-item')[0].querySelectorAll('button')[1].click();
  ok(await until(() => !$('#modal').classList.contains('hidden')) && !calls.some((c) => c[1] === '/api/webui/plugins/delete'), lang + ' : suppression : confirmation d\'abord');
  $('#modal-ok').click();
  ok(await until(() => calls.some((c) => c[1] === '/api/webui/plugins/delete' && c[2].id === 'generate_slides')), lang + ' : suppression envoyée');
  // recherche assistée par l'IA
  available = true; items = []; $('#webui-refresh').click(); await sleep(150);
  const SUG = { model: 'qwen3:14b', queries: ['web summary'], searched: 2, analyzed: 1, ranked: true, results: [{ source: 'https://github.com/a/web-summary', repo: 'a/web-summary', stars: 40, repo_description: 'd', score: 8, why: 'Summarizes web pages.', plugin: Object.assign({}, A, { title: 'Web Summary', file: 'ws.py', id: 'web_summary', description: 'Summarizes a web page' }) }] };
  suggestOut = SUG; calls.length = 0;
  $('#plugins-need').value = L('résumer des pages web', 'summarize web pages'); $('#plugins-ask-form').requestSubmit();
  ok(await until(() => calls.some((c) => c[1] === '/api/webui/plugins/suggest' && c[2].need === $('#plugins-need').value)), lang + ' : le besoin est envoyé tel quel');
  ok(await until(() => $('#plugins-ask-out .plugin-item')), lang + ' : propositions affichées');
  const sug = $('#plugins-ask-out').textContent;
  ok(sug.includes('Web Summary') && sug.includes('Summarizes web pages.') && sug.includes('a/web-summary') && sug.includes('qwen3:14b') && sug.includes(L('Pertinence 8/10', 'Relevance 8/10')), lang + ' : titre, explication, dépôt, modèle et pertinence');
  if (lang === 'en') { const rest = leftovers(w, '#plugins-ask-out'); ok(rest.length === 0, 'EN : propositions traduites' + (rest.length ? ' (reste : ' + rest.slice(0, 3).join(' | ') + ')' : '')); }
  calls.length = 0; $('#plugins-ask-out .btn.primary').click();
  ok(await until(() => !$('#modal').classList.contains('hidden') && $('#modal').textContent.includes('github.com/a/web-summary')) && !calls.some((c) => c[1] === '/api/webui/plugins/install'), lang + ' : installation proposée : confirmation avec la source d\'abord');
  $('#modal-ok').click();
  ok(await until(() => calls.some((c) => c[1] === '/api/webui/plugins/install' && c[2].source === 'https://github.com/a/web-summary' && c[2].file === 'ws.py' && c[2].sha256 === A.sha256 && c[2].replace === false)), lang + ' : installation sur l\'empreinte analysée');
  suggestOut = { model: 'm', queries: [], searched: 1, analyzed: 1, ranked: true, results: [] }; $('#plugins-ask-form').requestSubmit();
  ok(await until(() => $('#plugins-ask-out').textContent.includes(L('Aucun plugin pertinent', 'No relevant plugin'))), lang + ' : aucune proposition : message clair');
  suggestErr = 'GitHub limite les requêtes de ce serveur : réessayez dans quelques minutes'; $('#plugins-ask-form').requestSubmit();
  ok(await until(() => $('#plugins-ask-out .error') && $('#plugins-ask-out').textContent.includes(L('GitHub limite', 'GitHub is limiting'))), lang + ' : erreur du serveur expliquée'); suggestErr = null;
  previewErr = 'aucun plugin Open WebUI trouvé à cette adresse (un fichier Python avec une classe Tools, Pipe, Filter ou Action est attendu)';
  $('#plugins-source').value = 'https://github.com/o/r'; $('#plugins-form').dispatchEvent(new w.Event('submit', { cancelable: true }));
  ok(await until(() => $('#plugins-preview .error') && $('#plugins-preview').textContent.includes(L('aucun plugin Open WebUI trouvé', 'no Open WebUI plugin found'))), lang + ' : source sans plugin : erreur claire'); previewErr = null;
  available = false; $('#webui-refresh').click();
  ok(await until(() => $('#plugins-list').textContent.includes(L('Le conteneur Open WebUI est arrêté', 'The Open WebUI container is stopped'))), lang + ' : conteneur arrêté : raison affichée');
}
(async () => { await run(); await run('en'); console.log('\n' + n + ' vérifications réussies'); process.exit(0); })();
