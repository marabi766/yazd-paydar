// Run: node qa/search-check.js web   (prints hits for sample queries: typos, stems, plurals, layout, synonyms, operators)
const http = require('http'), fs = require('fs'), path = require('path');
const { chromium } = require('playwright');
const ROOT = process.argv[2];
const T = { '.json': 'application/json', '.html': 'text/html; charset=utf-8', '.svg': 'image/svg+xml', '.woff2': 'font/woff2' };
const srv = http.createServer((q, r) => { const f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0]).replace(/^\/+/, '') || 'index.html'); fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': T[path.extname(f)] || 'application/octet-stream' }); r.end(b); }); }).listen(0, async () => {
  const url = `http://127.0.0.1:${srv.address().port}/index.html`;
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1300, height: 900 } });
  const errs = []; p.on('pageerror', (e) => errs.push(e.message));
  await p.goto(url + '#overview'); await p.waitForSelector('#view .page-head');
  const Q = ['تحریم', 'تحریمم', 'jpvdl', 'شرکتها', 'شرکت‌ها', 'مدارس', 'مدرسه', 'صنایع', 'توریست', 'AI', 'آبفا', 'FDI', 'ریزگرد', 'قطار', '"آب شرب"', 'تحریم -ارز', 'ص ۴۵', '45', 'دانش بنیان', 'كاشي', 'گردشگران خارجی', 'برنامه نویسی', 'سرطن', 'xqzv', 'اعتبارات عمرانی'];
  for (const q of Q) {
    const r = await p.evaluate((q) => { const t = performance.now(); runSearch(q); const ms = performance.now() - t;
      return { ms: Math.round(ms), n: SEARCH.hits.length, sh: SEARCH.sheets.size, notes: SEARCH.notes.join(' | '), sug: SEARCH.suggest, page: SEARCH.page && SEARCH.page.page, top: SEARCH.hits[0] ? (SEARCH.hits[0].e.sheet ? SEARCH.hits[0].e.sheet.title : SEARCH.hits[0].e.text).slice(0, 60) : '-' }; }, q);
    console.log(`${q} => ${r.n} hits/${r.sh} sheets ${r.ms}ms${r.page ? ' page ' + r.page : ''}${r.sug ? ' sug ' + r.sug : ''}${r.notes ? ' [' + r.notes + ']' : ''} | ${r.top}`);
  }
  await p.keyboard.press('/'); await p.waitForTimeout(200);
  console.log('slash focus:', await p.evaluate(() => document.activeElement.id), 'panel:', await p.isVisible('#sr'));
  
  await p.type('#q', 'مدارس', { delay: 5 }); await p.waitForTimeout(450);
  
  await p.keyboard.press('Enter'); await p.waitForTimeout(300);
  console.log('enter drawer open:', !(await p.$eval('#drawer', (d) => d.hidden)));
  await p.keyboard.press('Escape'); await p.fill('#q', ''); await p.waitForTimeout(300);
  await p.click('#q'); await p.waitForTimeout(300);
  console.log('recent:', await p.$$eval('#sr .sr-item[data-q]', (x) => x.map((y) => y.textContent)));
  console.log('errors:', errs.join(' | ') || 'none');
  await b.close(); srv.close();
});
