// Run: node qa/ui-check.js web <screenshot-folder>   (Playwright with Chromium)
// UI QA of the Yazd Paydar dashboard: every view at three widths and both themes (overflow, clipped text, errors),
// then the interactions (filters, search, drawer, sort, theme, map, risk themes, narrow menu).
const http = require('http'), fs = require('fs'), path = require('path');
const { chromium } = require('playwright');
const ROOT = process.argv[2], OUT = process.argv[3];
const TYPES = { '.json': 'application/json', '.html': 'text/html; charset=utf-8', '.svg': 'image/svg+xml', '.woff2': 'font/woff2' };
const srv = http.createServer((req, res) => {
  const f = path.join(ROOT, decodeURIComponent(req.url.split('?')[0]).replace(/^\/+/, '') || 'index.html');
  fs.readFile(f, (e, b) => { if (e) { res.writeHead(404); res.end(); return; } res.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' }); res.end(b); });
});
const VIEWS = ['overview', 'targets', 'gap', 'explorer', 'agencies', 'ag-0', 'counties', 'risks', 'analysis', 'guide', 'assess', 'scenario', 'review'];
const issues = [];
const note = (m) => { issues.push(m); };

async function audit(page, label) {
  return page.evaluate((label) => {
    const out = [];
    const de = document.documentElement;
    for (const th of document.querySelectorAll('#view thead th, #drawer:not([hidden]) thead th')) {
      if (!th.querySelector('button[data-sort]') || !th.querySelector('button.column-filter[aria-label]')) {
        out.push(`${label}: missing column controls for ${th.textContent}`);
      }
    }
    if (de.scrollWidth > de.clientWidth + 1) out.push(`${label}: page scrolls sideways (${de.scrollWidth} > ${de.clientWidth})`);
    for (const el of document.querySelectorAll('#view *, .filters *, .nav *, .drawer:not([hidden]) *')) {
      const cs = getComputedStyle(el);
      if (!el.childNodes.length || ![...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
      if (el.closest('.tbl-wrap, svg, .heat, [hidden]')) continue;
      if (el.offsetParent === null && cs.position !== 'fixed') continue;
      const clipped = (cs.textOverflow === 'ellipsis' || cs.overflow === 'hidden' || cs.overflowX === 'hidden') && el.scrollWidth > el.clientWidth + 1;
      if (clipped) out.push(`${label}: clipped text «${el.textContent.trim().slice(0, 40)}»`);
      const r = el.getBoundingClientRect();
      if (r.width && (r.right > de.clientWidth + 1 || r.left < -1) && !el.closest('.drawer')) out.push(`${label}: outside the screen «${el.textContent.trim().slice(0, 30)}»`);
    }
    return [...new Set(out)].slice(0, 12);
  }, label);
}

srv.listen(0, async () => {
  const url = `http://127.0.0.1:${srv.address().port}/index.html`;
  const b = await chromium.launch();
  for (const [w, h] of [[1400, 1000], [900, 1000], [390, 860]]) {
    for (const scheme of ['light', 'dark']) {
      const p = await b.newPage({ viewport: { width: w, height: h }, colorScheme: scheme });
      p.on('pageerror', (e) => note(`${w}/${scheme}: JS error ${e.message}`));
      p.on('console', (m) => { if (m.type() === 'error') note(`${w}/${scheme}: console ${m.text()}`); });
      for (const v of VIEWS) {
        await p.goto(url + '#' + v); await p.waitForSelector('#view .page-head', { timeout: 8000 }).catch(() => note(`${w}/${scheme}/${v}: view did not render`));
        await p.waitForTimeout(250);
        for (const m of await audit(p, `${w}/${scheme}/${v}`)) note(m);
        if (scheme === 'light' && w !== 1400) await p.screenshot({ path: `${OUT}/qa-${w}-${v}.png`, fullPage: false });
      }
      await p.goto(url + '#ws-193'); await p.waitForTimeout(400);
      for (const m of await audit(p, `${w}/${scheme}/drawer`)) note(m);
      if (scheme === 'light') await p.screenshot({ path: `${OUT}/qa-${w}-drawer.png` });
      await p.close();
    }
  }
  // interactions
  const p = await b.newPage({ viewport: { width: 1400, height: 1000 } });
  p.on('pageerror', (e) => note(`interact: JS error ${e.message}`));
  await p.goto(url + '#overview'); await p.waitForSelector('#view .page-head');
  const count = () => p.textContent('.result-count');
  const all = await count();
  await p.click('.pick[data-pick="agency"] > button');
  await p.fill('#pick-q-agency', 'پارک');
  const opts = await p.$$eval('.pop li label', (ls) => ls.map((l) => l.textContent));
  if (opts.length !== 1) note(`interact: agency search «پارک» gave ${opts.length} options`);
  await p.click('.pop li label input');
  await p.waitForTimeout(200);
  const afterAgency = await count();
  if (afterAgency === all) note('interact: picking an agency did not narrow the result count');
  await p.click('[data-clear]'); await p.waitForTimeout(150);
  if (await count() !== all) note('interact: clear filters did not restore the count');
  await p.click('.bar-row.click[data-act="area"]'); await p.waitForTimeout(200);
  if (!(await p.$('.chip[data-unpick="area"]'))) note('interact: clicking an area bar did not filter');
  await p.click('[data-clear]');
  await p.fill('#q', 'تحریم'); await p.waitForTimeout(500);
  if (await count() === all) note('interact: search did not narrow');
  await p.fill('#q', ''); await p.waitForTimeout(400);
  await p.click('[data-set="t"]'); await p.waitForTimeout(150);
  if (!(await count()).startsWith('۲۹')) note(`interact: set «29» shows ${await count()}`);
  await p.click('[data-set="all"]');
  await p.goto(url + '#explorer'); await p.waitForSelector('tbody tr');
  await p.goto(url + '#review');
  await p.waitForSelector('#view tr[data-ws]');
  if (await p.locator('#view tr[data-ws]').count() !== 45) note('incomplete worksheet review');
  const land = p.locator('#view tr[data-ws="ws-131"]');
  if (!(await land.textContent()).includes('۸۰ از ۲۳۰ یعنی ۳۴٫۸٪')) note('missing narrative-based irrigation comparison');
  await land.click();
  if (!(await p.locator('#drawer').textContent()).includes('۱۵۰ هکتار باقی‌مانده')) note('missing evidence in worksheet drawer');
  await p.click('#dr-close');
  await p.goto(url + '#explorer'); await p.waitForSelector('#view table');
  const agreements = p.locator('#view tr[data-ws="ws-47"]');
  const impactCheck = await p.evaluate(() => {
    const actions = actionStats(SHEETS), groups = effectStats(actions.map(x => x.l));
    const sample = actions.find(x => x.s.page === 131 && x.kind === 'remaining').l;
    const cleared = actionEffect({ manual: true, machine: sample, impact: null });
    const zero = actionEffect({ manual: true, machine: sample, impact: 0 });
    return actions.length === 1009 && groups.report.count === 88 && groups.codex.count === 921 &&
      groups.manual.count === 0 && cleared.source === 'codex' && cleared.value === 2 &&
      zero.source === 'manual' && zero.value === 0 &&
      actions.every(x => Number.isFinite(x.l.impact) !== Number.isFinite(x.l.impactEstimate));
  });
  if (!impactCheck) note('action estimates or their provenance are incorrect');
  for (const [percent, expected] of [['450', '۹ از ۲ یعنی ۴۵۰٪'], ['180', '۹ از ۵ یعنی ۱۸۰٪']]) {
    if (await agreements.locator('td[data-value="' + percent + '"]').filter({hasText: expected}).count() !== 1)
      note('incorrect agreement comparison for ' + percent);
  }
  await agreements.click();
  if (!(await p.locator('#drawer .comparison').textContent()).includes('نسبت به هدف نهایی ۱۴۰۷: ۹ از ۵ یعنی ۱۸۰٪'))
    note('worksheet drawer is missing the final agreement calculation');
  await p.click('#dr-close');
  await p.click('th button[data-sort="ach"]'); await p.waitForTimeout(150);
  const firstAch = await p.textContent('tbody tr td:nth-child(4)');
  const table = p.locator('#view table');
  const shownIds = () => table.locator('tbody tr[data-ws]:not([hidden])').evaluateAll(rows => rows.map(row => row.dataset.ws));
  const popup = p.locator('.column-pop:popover-open');
  const filter = async (key, name, value) => {
    await table.locator(`th[data-field="${key}"] .column-filter`).click();
    await popup.locator(`input[name="${name}"]`).fill(value);
    await popup.locator('[type="submit"]').click();
  };
  await filter('ach', 'min', '۱۰۰');
  await filter('done', 'min', '١');
  const expected = await p.evaluate(() => SHEETS.filter(s => s.ach >= 100 && s.done.length > 0).sort((a, b) => b.ach - a.ach).map(s => s.id));
  const actual = await shownIds();
  // Rows tied on achievement can retain their previous order.
  if (!actual.length || actual.length !== expected.length || actual.some(id => !expected.includes(id))) note('combined numeric column filters selected the wrong worksheets');
  const ach = await table.locator('tbody tr:not([hidden]) td:nth-child(4)').evaluateAll(cells => cells.map(td => Number(td.dataset.value)));
  if (ach.some((v, i) => i && v > ach[i - 1])) note('achievement sort is not numeric');
  const exported = await p.evaluate(() => {
    const original = XLSX.sheets;
    let ids;
    try {
      XLSX.sheets = list => { ids = list.map(s => s.id); };
      document.querySelector('[data-xlsx="sheets"]').click();
    } finally { XLSX.sheets = original; }
    return ids;
  });
  if (JSON.stringify(exported) !== JSON.stringify(actual)) note('Excel rows differ from the filtered table');
  await filter('title', 'query', 'xyz-no-match');
  if ((await shownIds()).length || !(await p.isVisible('.table-feedback [role=status]'))) note('empty table filter did not report zero matches');
  await p.click('.table-feedback button');
  if ((await shownIds()).length !== 160) note('clearing column filters did not restore all worksheets');
  await p.click('tbody tr'); await p.waitForTimeout(200);
  if (await p.$eval('#drawer', (d) => d.hidden)) note('interact: table row did not open the drawer');
  if (!/^#ws-\d+$/.test(await p.evaluate(() => location.hash))) note('interact: drawer did not set #ws- hash');
  const drawerTable = p.locator('#drawer table').first();
  await drawerTable.locator('th .column-filter').first().click();
  await popup.locator('[name="query"]').fill('عملکرد');
  await popup.locator('[type="submit"]').click();
  if (!(await drawerTable.locator('tbody tr:visible').count()) || (await drawerTable.locator('tbody tr:visible td:first-child').allTextContents()).some(t => !t.includes('عملکرد'))) note('worksheet column filter selected the wrong rows');
  await p.keyboard.press('Escape'); await p.waitForTimeout(150);
  if (!(await p.$eval('#drawer', (d) => d.hidden))) note('interact: Escape did not close the drawer');
  await p.click('#theme-btn'); const t1 = await p.evaluate(() => document.documentElement.dataset.theme);
  await p.click('#theme-btn'); const t2 = await p.evaluate(() => document.documentElement.dataset.theme);
  if (!t1 || !t2 || t1 === t2) note(`interact: theme toggle ${t1} -> ${t2}`);
  await p.goto(url + '#counties'); await p.waitForSelector('[data-county]');
  await p.click('path[data-county="اردکان"]'); await p.waitForTimeout(200);
  if (!(await p.$('.chip[data-unpick="county"]'))) note('interact: county tile did not filter');
  await p.click('[data-clear]');
  await p.goto(url + '#risks'); await p.waitForSelector('.theme-chips');
  const n0 = (await p.$$('.stmt')).length;
  await p.click('.theme-chips button[data-theme-k="sanction"]'); await p.waitForTimeout(200);
  const n1 = (await p.$$('.stmt')).length;
  if (!(n1 > 0 && n1 < n0)) note(`interact: risk theme chip gave ${n1} of ${n0}`);
  const p2 = await b.newPage({ viewport: { width: 900, height: 900 } });
  await p2.goto(url + '#overview'); await p2.waitForSelector('#nav-toggle');
  const navRight = await p2.$eval('#side', (s) => Math.round(s.getBoundingClientRect().right));
  if (navRight < 890) note(`narrow: menu is not on the right (right edge ${navRight})`);
  await p2.click('#nav-toggle'); await p2.waitForTimeout(150);
  await p2.screenshot({ path: `${OUT}/qa-900-menu-open.png` });
  await p2.click('#nav a[data-view="risks"]'); await p2.waitForTimeout(200);
  if (await p2.$eval('#side', (s) => s.classList.contains('open'))) note('narrow: menu stayed open after picking a page');
  if (await p2.textContent('#page-title') !== 'ریسک‌ها و موانع') note('narrow: menu link did not change the page');
  console.log(`sorted first value ${firstAch}`);
  console.log(issues.length ? issues.join('\n') : 'NO ISSUES');
  await b.close(); srv.close();
});
