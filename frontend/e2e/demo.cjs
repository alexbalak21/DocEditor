// Demo-mode smoke test + portfolio screenshots.  DEMO_URL=http://localhost:5058 node e2e/demo.cjs
const { chromium } = require('playwright')
const URL = process.env.DEMO_URL || 'http://localhost:5058'
const OUT = process.env.SHOTS || '../docs/screenshots'
let n = 0
const ok = (c, m) => { if (!c) throw new Error('FAIL: ' + m); n++; console.log('  ok', m) }
;(async () => {
  const b = await chromium.launch()
  const ctx = await b.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
  const p = await ctx.newPage()
  const errors = []
  p.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
  p.on('pageerror', (e) => errors.push(String(e)))

  await p.goto(URL + '/')
  await p.waitForSelector('text=INV-', { timeout: 10000 })
  ok(!p.url().includes('login'), 'no login screen')
  ok(await p.locator('[data-test=demo-badge]').isVisible(), 'demo badge visible')
  ok((await p.locator('tbody tr').count()) >= 12, 'seeded documents listed')
  await p.waitForTimeout(400)
  await p.screenshot({ path: `${OUT}/01-documents.png` })

  await p.locator('a', { hasText: 'QUO-' }).first().click()   // open a quote
  await p.waitForSelector('iframe', { timeout: 10000 })
  await p.waitForFunction(() => document.querySelector('iframe')?.srcdoc?.includes('QUOTE'), null, { timeout: 10000 })
  ok(true, 'editor opens with a live preview')
  await p.waitForTimeout(600)
  await p.screenshot({ path: `${OUT}/02-editor-quote.png` })

  await p.goto(URL + '/documents')
  await p.waitForSelector('text=INV-')
  await p.locator('a', { hasText: 'INV-20' }).first().click()
  await p.waitForFunction(() => /\d/.test(document.querySelector('iframe')?.srcdoc || ''), null, { timeout: 10000 })
  await p.waitForTimeout(600)
  await p.screenshot({ path: `${OUT}/03-editor-invoice.png` })

  const pdf = await ctx.request.get(URL + '/api/v1/documents/1/pdf')
  ok(pdf.ok() && (pdf.headers()['content-type'] || '').includes('pdf'), 'PDF download works')

  for (const [path, shot, text] of [['/customers', '04-customers', 'Orbit Labs'], ['/items', '05-items', 'Brand identity'], ['/notes', '06-notes', 'Welcome to the demo']]) {
    await p.goto(URL + path); await p.waitForSelector('text=' + text, { timeout: 8000 })
    ok(true, path + ' shows demo data'); await p.waitForTimeout(300); await p.screenshot({ path: `${OUT}/${shot}.png` })
  }

  const blocked = await ctx.request.put(URL + '/api/v1/profile', { data: { name: 'x' } })
  ok(blocked.status() === 403, 'profile changes are blocked in the demo')
  await p.goto(URL + '/login'); await p.waitForURL('**/documents')
  ok(true, '/login redirects to the app')
  ok(errors.length === 0, 'no console errors ' + errors.join(' | '))
  await b.close()
  console.log('DEMO E2E OK —', n, 'checks')
})().catch((e) => { console.error(e.message); process.exit(1) })
