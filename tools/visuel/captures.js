// Captures de la console devant le banc visuel (tools/visuel/banc.py) : chaque changement visuel se vérifie à 1440 px et à 390 px, en sombre et en clair.
// Usage : NODE_PATH=<dossier de playwright> node tools/visuel/captures.js <port> <dossier> [préfixe] [liste,d'écrans]
//   OB_CHROME=/chemin/vers/chrome   navigateur à utiliser (sinon celui de Playwright) ; FULL=1 ajoute la page entière.
// Les erreurs de page (JavaScript, ressources) sont listées à la fin : une capture ne vaut que si la liste est vide.
const { chromium } = require('playwright');
if (!process.env.OB_BANC_PASSWORD) { console.error('définir OB_BANC_PASSWORD (le même que pour banc.py)'); process.exit(2); }
const port = process.argv[2] || '8765', out = process.argv[3] || '.', prefix = process.argv[4] || '', only = (process.argv[5] || '').split(',').filter(Boolean);
const SHOTS = [
  ['dashboard', '#dashboard/overview', 1440, 'dark'], ['optimize-plan', '#optimize/plan', 1440, 'dark'], ['optimize-routes', '#optimize/routes', 1440, 'dark'],
  ['ollama', '#ollama/overview', 1440, 'dark'], ['llamacpp', '#llamacpp/overview', 1440, 'dark'], ['strata', '#strata/overview', 1440, 'dark'], ['strata-profile', '#strata/profile', 1440, 'dark'],
  ['ollama-kv', '#ollama/kv', 1440, 'dark'], ['perf-bench', '#perf/bench', 1440, 'dark'], ['perf-tune', '#perf/tune', 1440, 'dark'], ['models', '#models/installed', 1440, 'dark'], ['fit', '#optimize/fit', 1440, 'dark'],
  ['dashboard-charts', '#dashboard/charts', 1440, 'dark'], ['logs-stats', '#logs/stats', 1440, 'dark'], ['gpu', '#gpu/cards', 1440, 'dark'], ['system', '#system/overview', 1440, 'dark'],
  ['dashboard-light', '#dashboard/overview', 1440, 'light'], ['optimize-light', '#optimize/plan', 1440, 'light'],
  ['assistant', '#assistant', 1440, 'dark'], ['assistant-compare', '#assistant', 1440, 'dark', 'compare'], ['assistant-switch', '#assistant', 1440, 'dark', 'switch'], ['webui', '#webui/engines', 1440, 'dark'], ['m-assistant-switch', '#assistant', 390, 'dark', 'switch'],
  ['m-assistant-compare', '#assistant', 390, 'dark', 'compare'], ['assistant-compare-light', '#assistant', 1440, 'light', 'compare'],
  ['m-dashboard', '#dashboard/overview', 390, 'dark'], ['m-optimize', '#optimize/plan', 390, 'dark'], ['m-ollama', '#ollama/overview', 390, 'dark'], ['m-menu', '#optimize/plan', 390, 'dark', 'menu'],
];
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.OB_CHROME || undefined, args: ['--no-sandbox', '--disable-gpu'] });
  const errors = [];
  for (const [name, hash, width, theme, extra] of SHOTS) {
    if (only.length && !only.includes(name)) continue;
    const ctx = await browser.newContext({ viewport: { width, height: width < 500 ? 844 : 900 }, deviceScaleFactor: width < 500 ? 2 : 1, hasTouch: width < 500 });
    const page = await ctx.newPage();
    page.on('pageerror', (e) => errors.push(name + ' : ' + e.message));
    page.on('console', (m) => { if (m.type() === 'error' && !/favicon|401/.test(m.text())) errors.push(name + ' (console) : ' + m.text().slice(0, 200)); });
    await page.goto('http://127.0.0.1:' + port + '/');
    await page.evaluate(async ([th, pw]) => {
      localStorage.setItem('ob-theme', th);
      await fetch('/api/login', { method: 'POST', credentials: 'same-origin', headers: { 'X-OB': '1', 'Content-Type': 'application/json' }, body: JSON.stringify({ user: 'admin', password: pw }) });
    }, [theme, process.env.OB_BANC_PASSWORD]);
    await page.goto('http://127.0.0.1:' + port + '/' + hash);
    await page.reload();
    await page.waitForSelector('#app:not(.hidden)', { timeout: 15000 });
    await page.waitForTimeout(2600);
    if (extra === 'menu') { await page.click('#side-btn'); await page.waitForTimeout(400); }
    if (extra === 'compare' || extra === 'switch') {   // assistant de bascule : usage « Développement et agents », modèle à experts, puis la comparaison (et le choix conseillé)
      await page.check('input[name=wz-usage][value=agent]'); await page.selectOption('#wz-model', 'qwen3:30b-a3b');
      await page.click('.wz-form button[type=submit]'); await page.waitForSelector('#wz-table'); await page.waitForTimeout(500);
      if (extra === 'switch') { await page.click('#wz-choose'); await page.waitForSelector('#wz-apply'); await page.waitForTimeout(300); }
    }
    await page.screenshot({ path: out + '/' + prefix + name + '.png' });
    if (process.env.FULL) await page.screenshot({ path: out + '/' + prefix + name + '-full.png', fullPage: true });
    await ctx.close();
  }
  await browser.close();
  console.log(errors.length ? 'ERREURS\n' + errors.join('\n') : 'aucune erreur de page');
  process.exit(errors.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
