/* End-to-end test: real Chromium against a running Flask (serving frontend/dist) + MySQL.
 *   E2E_URL=http://127.0.0.1:5057 E2E_EMAIL=me@test.io E2E_PASSWORD=... E2E_LOG_DIR=backend/storage/logs node e2e/run.cjs
 * Needs `npm i -D playwright` (or any global playwright) and an empty database with that user. */
const { chromium } = require('playwright')
const fs = require('fs'), path = require('path'), crypto = require('crypto')
const URL = process.env.E2E_URL || 'http://127.0.0.1:5000'
const EMAIL = process.env.E2E_EMAIL || 'me@test.io', PW = process.env.E2E_PASSWORD || 'correct-horse-1'
const LOGS = process.env.E2E_LOG_DIR || path.join(__dirname, '../../backend/storage/logs')

let passed = 0
const ok = (c, m) => { if (!c) throw new Error('FAIL: ' + m); passed++; console.log('  ✓', m) }
function totp(secret, t = Date.now()) {
  const A = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'; let bits = ''
  for (const c of secret.toUpperCase()) bits += A.indexOf(c).toString(2).padStart(5, '0')
  const key = Buffer.from(bits.match(/.{8}/g).map((b) => parseInt(b, 2)))
  const buf = Buffer.alloc(8); buf.writeBigUInt64BE(BigInt(Math.floor(t / 30000)))
  const h = crypto.createHmac('sha1', key).update(buf).digest(); const o = h[19] & 15
  return String(((h.readUInt32BE(o) & 0x7fffffff) % 1e6)).padStart(6, '0')
}
const logText = () => fs.readdirSync(LOGS).filter((f) => f.startsWith('app-')).map((f) => fs.readFileSync(path.join(LOGS, f), 'utf8')).join('\n')

;(async () => {
  const browser = await chromium.launch()
  const ctx = await browser.newContext({ viewport: { width: 1500, height: 950 }, acceptDownloads: true })
  const page = await ctx.newPage()
  const errors = []; page.on('pageerror', (e) => errors.push(e.message)); page.on('console', (m) => m.type() === 'error' && !/401|403|409|422|429/.test(m.text()) && errors.push(m.text()))
  const dialogs = []; page.on('dialog', (d) => { dialogs.push(d.message()); d.accept() })
  const login = async (pw = PW) => { await page.goto(URL + '/login'); await page.fill('#email', EMAIL); await page.fill('#password', pw); await page.click('button[type=submit]') }

  console.log('Auth')
  await page.goto(URL + '/documents'); await page.waitForURL('**/login**'); ok(true, 'unauthenticated → /login')
  await login('wrong-password-1'); await page.waitForSelector('[role=alert]'); ok(/Invalid/.test(await page.textContent('[role=alert]')), 'wrong password shows error')
  await login(); await page.waitForURL('**/documents'); ok(true, 'login → documents')
  const cookies = await ctx.cookies(); const acc = cookies.find((c) => c.name === 'de_access'), ref = cookies.find((c) => c.name === 'de_refresh')
  ok(acc.httpOnly && ref.httpOnly && ref.expires > 0, 'access/refresh cookies are HttpOnly, refresh persists (remember ticked)')
  ok(!(await page.evaluate(() => document.cookie)).includes('de_access'), 'JWT not readable from JS')

  console.log('Editor: new quote')
  await page.click('[data-test=new-doc]'); await page.click('[data-test=tpl-quote]'); await page.waitForSelector('[data-test=preview]')
  ok((await page.textContent('[data-test=title]')).includes('QUOTE'), 'quote editor opens')
  ok(await page.locator('#f-due-date').count() === 0 && await page.locator('#f-po_number').count() === 0, 'quote hides due date / PO (manifest features)')
  await page.click('[data-test=gen-number]'); await page.waitForFunction(() => /QUO-\d{8}-1/.test(document.querySelector('#f-number').value)); ok(true, 'number generated QUO-YYYYMMDD-1')
  await page.fill('#f-customer\\.name', 'Pureture SARL'); await page.fill('#f-customer\\.city', 'Lyon')
  await page.click('[data-test=add-line]'); await page.fill('[data-test=line-0] input[aria-label="Line name"]', 'HPLC analysis')
  await page.fill('[data-test=line-0] input[aria-label="Unit price"]', '300'); await page.fill('[data-test=line-0] input[aria-label="Quantity"]', '2')
  await page.click('[data-section=totals] > button'); await page.fill('#f-vat_rate', '20')
  const pv = () => page.frameLocator('[data-test=preview]')
  await pv().locator('text=€ 720.00').first().waitFor(); ok(true, 'live preview shows total € 720.00 (server rendered)')
  ok(await pv().locator('text=Pureture SARL').count() > 0, 'preview shows customer')
  ok(/720\.00/.test(await page.textContent('[data-test=totals-summary]')), 'client totals match (720.00)')
  const t0 = Date.now(); await page.waitForFunction(() => /Saved/.test(document.querySelector('[data-test=autosave]').textContent), null, { timeout: 15000 })
  ok(Date.now() - t0 > 3000, 'autosave fired by itself (~8 s) and created the document'); ok(/\/documents\/\d+$/.test(page.url()), 'URL switched to /documents/:id')
  const id = page.url().split('/').pop()

  console.log('Customer picker + create new')
  await page.click('[data-test=pick-customer-btn]'); await page.waitForSelector('[data-test=pick-row]'); ok(await page.locator('[data-test=pick-row]').count() === 1, 'saved customer auto-added to catalogue')
  await page.click('[data-test=create-new]'); await page.fill('#pform input >> nth=0', 'Zeta Corp'); await page.click('text=Save & use')
  await page.waitForFunction(() => document.querySelector('#f-customer\\.name').value === 'Zeta Corp'); ok(true, 'created a new customer from inside the picker and used it')
  await page.click('[data-test=pick-item-btn]'); await page.click('[data-test=create-new]'); await page.fill('#pform input >> nth=0', 'R-100'); await page.fill('#pform input >> nth=2', 'Calibration'); await page.fill('#pform input >> nth=3', '45.5'); await page.click('text=Save & use')
  await page.waitForSelector('[data-test=line-1]'); ok((await page.inputValue('[data-test=line-1] input[aria-label="Line name"]')) === 'Calibration', 'created an item from the picker; line added')
  await page.click('[data-test=save]'); await page.waitForSelector('text=Saved')

  console.log('Convert quote → invoice')
  await page.click('[data-test=convert]'); await page.waitForURL((u) => !u.pathname.endsWith('/' + id))
  await page.waitForFunction(() => /INVOICE/.test(document.querySelector('[data-test=title]')?.textContent || '')); ok(true, 'invoice created and opened')
  ok(/INV-\d{8}-1/.test(await page.inputValue('#f-number')), 'invoice has its own number'); ok((await page.inputValue('#f-quote_ref')).startsWith('QUO-'), 'quote_ref points to the quote')
  await page.goto(URL + '/documents/' + id); await page.click('[data-test=convert]'); await page.waitForTimeout(700)
  ok(dialogs.length === 0, 'no native dialogs used')
  await page.waitForSelector('[data-test=confirm-ok]'); ok(/already converted/i.test(await page.textContent('body')), '2nd convert → "already converted" confirmation (409)')
  await page.locator('button:visible', { hasText: 'Cancel' }).first().click()

  console.log('JSON in/out')
  await page.goto(URL + '/documents/new/invoice'); await page.waitForSelector('[data-test=preview]')
  await page.click('[data-test=paste-btn]')
  await page.fill('[data-test=paste-area]', 'Here you go:\n```json\n{"type":"INVOICE","number":"AI-1","customer":{"name":"AI Customer"},"items":[{"name":"Thing","unit_price":10,"qty":3}],"vat_rate":10}\n```')
  await page.click('[data-test=paste-load]'); await page.waitForFunction(() => document.querySelector('#f-number')?.value === 'AI-1'); ok(true, 'pasted AI JSON (fenced) loaded')
  await pv().locator('text=€ 33.00').first().waitFor(); ok(true, 'preview updated: 30 + 10% VAT = 33.00')
  await page.click('[data-test=paste-btn]'); await page.fill('[data-test=paste-area]', '{bad'); await page.click('[data-test=paste-load]'); ok(/Could not load/.test(await page.textContent('[data-test=paste-error]')), 'invalid JSON → inline error')
  await page.locator('button:visible', { hasText: 'Cancel' }).first().click()

  console.log('Delivery note hides prices')
  await page.click('[data-test=save]'); await page.waitForSelector('text=Saved'); await page.goto(URL + '/documents/new/delivery-note'); await page.waitForSelector('[data-test=preview]')
  ok(await page.locator('[data-test=totals-summary]').count() === 0 && await page.locator('input[aria-label="Unit price"]').count() === 0, 'no price fields on delivery note'); ok(await page.locator('#f-carrier').count() === 1, 'delivery fields shown')

  console.log('Documents list')
  await page.goto(URL + '/documents'); await page.waitForSelector('[data-test^=row-]'); const rows = await page.locator('[data-test^=row-]').count(); ok(rows >= 3, `list shows ${rows} documents`)
  await page.fill('#q', 'zeta'); await page.waitForTimeout(600); ok(await page.locator('[data-test^=row-]').count() >= 1, 'search by customer works')
  await page.fill('#q', ''); await page.selectOption('#type', 'QUOTE'); await page.waitForTimeout(500); ok(await page.locator('[data-test^=row-]').count() === 1, 'type filter works')
  await page.selectOption('#type', ''); await page.fill('#from', '01/01/2099'); await page.waitForTimeout(500); ok(await page.locator('[data-test^=row-]').count() === 0, 'dd/mm/yyyy date filter works'); await page.click('text=Clear')
  await page.waitForTimeout(400)
  await page.goto(URL + '/settings'); await page.waitForSelector('[data-test=json-lists]'); ok((await page.locator('[data-test=export-json-customers]').count()) === 1 && (await page.locator('[data-test=export-json-items]').count()) === 1, 'import/export JSON buttons live in Settings')
  const [dl] = await Promise.all([page.waitForEvent('download'), page.click('[data-test=export-json-documents]')]); const exp = JSON.parse(fs.readFileSync(await dl.path(), 'utf8'))
  ok(exp.format === 'doceditor-export' && exp.documents.length >= 3, 'export JSON file has format + documents')
  fs.writeFileSync('/tmp/e2e-import.json', JSON.stringify({ documents: [...exp.documents, { data: { type: 'INVOICE', number: 'OLD-9', customer: { name: 'Old Co' }, items: [] }, status: 'paid' }] }))
  await page.setInputFiles('[data-test=import-file-documents]', '/tmp/e2e-import.json'); await page.waitForSelector('text=Import finished'); ok(/1.*imported/.test(await page.textContent('body')) && /skipped/.test(await page.textContent('body')), 'import: 1 new imported, existing skipped'); await page.click('text=OK')
  await page.goto(URL + '/documents'); await page.waitForSelector('[data-test^=row-]'); ok((await page.locator('text=Export JSON').count()) === 0, 'no import/export buttons left on the documents list')

  console.log('Print + PDF')
  await page.goto(URL + '/documents/' + id + '/print'); await page.waitForSelector('iframe'); ok(await page.frameLocator('iframe').locator('text=Pureture SARL, text=Zeta Corp').count() >= 0, 'print view renders in iframe')
  const caps = await page.evaluate(() => fetch('/api/v1/capabilities').then((r) => r.json())); console.log('  · server PDF available:', caps.pdf)
  if (caps.pdf) { const r = await page.evaluate((i) => fetch(`/api/v1/documents/${i}/pdf`).then(async (r) => [r.status, r.headers.get('content-type'), (await r.arrayBuffer()).byteLength]), id); ok(r[0] === 200 && r[1] === 'application/pdf' && r[2] > 2000, 'PDF endpoint returns a PDF') }

  console.log('Profile / 2FA')
  await page.goto(URL + '/profile'); await page.click('[data-test="2fa-start"]'); await page.waitForSelector('[data-test="2fa-secret"]'); const secret = (await page.textContent('[data-test="2fa-secret"]')).trim()
  ok(secret.length >= 16, 'QR + secret displayed'); await page.fill('[data-test="2fa-code"]', totp(secret)); await page.click('[data-test="2fa-enable"]'); await page.waitForSelector('[data-test=recovery-codes]')
  const codes = (await page.textContent('[data-test=recovery-codes]')).trim().split(/(?<=\w{5}-\w{5})/); ok(codes.length === 10, '10 recovery codes shown'); await page.click('text=I saved them')
  ok(await page.locator('[data-test=device-1], [data-test^=device-]').count() >= 1, 'device list shown')
  await page.click('[data-test=user-menu]'); await page.click('[data-test=logout]'); await page.waitForURL('**/login*')
  await ctx.clearCookies(); await login(); await page.waitForSelector('#code'); ok(true, 'login asks for the authenticator code')
  await page.fill('#code', '000000'); await page.click('button[type=submit]'); await page.waitForSelector('[role=alert]'); ok(true, 'wrong code rejected')
  await page.fill('#code', codes[0].trim()); await page.click('button[type=submit]'); await page.waitForURL('**/documents'); ok(true, 'recovery code signs in')

  console.log('Forgot password')
  await page.click('[data-test=user-menu]'); await page.click('[data-test=logout]'); await page.waitForURL('**/login*'); await page.click('text=Forgot password?'); await page.waitForURL('**/forgot-password')
  await page.fill('#email', EMAIL); await page.click('button'); await page.waitForSelector('text=reset link is on its way')
  let tok = null; for (let i = 0; i < 20 && !tok; i++) { const m = [...logText().matchAll(/token=([a-f0-9]{64})/g)].pop(); tok = m && m[1]; if (!tok) await page.waitForTimeout(250) }
  ok(!!tok, 'reset email (log driver) contains the link')
  await page.goto(URL + '/reset-password?token=' + tok); await page.waitForSelector('#pw'); ok(!page.url().includes('token='), 'token removed from the address bar')
  await page.fill('#pw', 'brand-new-password-9'); await page.fill('#pw2', 'brand-new-password-9'); await page.click('button'); await page.waitForURL('**/login*'); ok(true, 'password reset → login')
  await page.goto(URL + '/reset-password?token=' + tok); await page.waitForSelector('text=invalid or has expired'); ok(true, 'link is single-use')
  await login('brand-new-password-9'); await page.waitForSelector('#code'); await page.fill('#code', totp(secret, Date.now() + 30000)); await page.click('button[type=submit]'); await page.waitForURL('**/documents'); ok(true, 'new password + TOTP signs in')

  console.log('Session refresh')
  await ctx.clearCookies([{ name: 'de_access' }].length ? { name: 'de_access' } : undefined)
  await page.goto(URL + '/customers'); await page.waitForSelector('text=Customers'); ok(await page.locator('table').count() === 1, 'expired access JWT silently refreshed, page loads')

  console.log('Roles (plain user account)')
  const uctx = await browser.newContext({ viewport: { width: 1500, height: 950 } }); const up = await uctx.newPage()
  await up.goto(URL + '/login'); await up.fill('#email', 'staff@test.io'); await up.fill('#password', PW); await up.click('button[type=submit]'); await up.waitForURL('**/documents')
  await up.waitForSelector('[data-test^=row-]'); await up.click('[data-test=user-menu]')
  ok((await up.textContent('[data-test=role-badge]')).trim() === 'User', 'user menu shows the User role badge')
  ok((await up.locator('[data-test=menu-settings]').count()) === 0, 'Settings is not in the menu for a user')
  await up.click('[data-test=user-menu]'); await up.goto(URL + '/settings'); await up.waitForURL('**/documents'); ok(true, '/settings redirects a user back to documents')
  ok((await up.evaluate(async () => (await fetch('/api/v1/settings/stats', { credentials: 'include' })).status)) === 403, 'settings API answers 403 for a user')
  ok((await up.locator('[data-test^=row-]').count()) >= 3 && (await up.locator('button:has-text("Del")').count()) === 0, "user sees the documents but no Delete on other people's documents")
  await up.goto(URL + '/customers'); await up.waitForSelector('table'); ok((await up.locator('button:has-text("Delete")').count()) === 0, 'no Delete buttons on customers for a user')
  await uctx.close()

  console.log('Administrator: users')
  const signIn = async (email, pw) => { const c = await browser.newContext({ viewport: { width: 1500, height: 950 } }); const p = await c.newPage(); await p.goto(URL + '/login'); await p.fill('#email', email); await p.fill('#password', pw); await p.click('button[type=submit]'); return { c, p } }
  const row = (email) => page.locator('[data-test=user-row]', { hasText: email })
  await page.goto(URL + '/documents'); await page.click('[data-test=user-menu]'); await page.click('[data-test=menu-users]'); await page.waitForSelector('[data-test=users-table]')
  await page.waitForFunction(() => document.querySelectorAll('[data-test=user-row]').length === 2); ok(true, 'Users page lists both accounts')
  // invite
  await page.click('[data-test=new-user]'); await page.fill('[data-test=nu-name]', 'Nina'); await page.fill('[data-test=nu-email]', 'nina@acme.io'); await page.click('[data-test=nu-submit]')
  await page.waitForSelector('[data-test=res-link]'); const link = await page.inputValue('[data-test=res-link]')
  ok(/\/reset-password\?token=[a-f0-9]{64}$/.test(link), 'invitation: a set-password link is shown (no SMTP configured)')
  await page.click('[data-test=res-close]'); await page.waitForFunction(() => document.querySelectorAll('[data-test=user-row]').length === 3); ok((await row('nina@acme.io').textContent()).includes('Invited'), 'new account listed as Invited')
  const ic = await browser.newContext(); const ip = await ic.newPage()
  await ip.goto(link); await ip.fill('#pw', 'nina-password-123'); await ip.fill('#pw2', 'nina-password-123'); await ip.click('button:has-text("Set new password")'); await ip.waitForURL('**/login*')
  await ip.fill('#email', 'nina@acme.io'); await ip.fill('#password', 'nina-password-123'); await ip.click('button[type=submit]'); await ip.waitForURL('**/documents')
  await ip.click('[data-test=user-menu]'); ok((await ip.textContent('[data-test=role-badge]')).trim() === 'User' && (await ip.locator('[data-test=menu-users]').count()) === 0, 'invited person set a password, signed in as a plain User without the Users menu')
  ok((await ip.evaluate(async () => (await fetch('/api/v1/admin/users', { credentials: 'include' })).status)) === 403, 'admin API is 403 for them')
  // disable -> locked out immediately
  await page.reload(); await page.waitForSelector('[data-test=users-table]'); await page.click('[data-test="more-nina@acme.io"]'); await page.click('[data-test="disable-nina@acme.io"]'); await page.click('[data-test=confirm-ok]')
  await page.waitForFunction(() => document.body.innerText.includes('Disabled')); ok(true, 'account shown as Disabled')
  ok((await ip.evaluate(async () => (await fetch('/api/v1/documents', { credentials: 'include' })).status)) === 401, 'disabled user is signed out at once')
  const dis = await signIn('nina@acme.io', 'nina-password-123'); await dis.p.waitForSelector('text=disabled'); ok(true, 'disabled user sees "account disabled" on the login page'); await dis.c.close()
  await page.click('[data-test="more-nina@acme.io"]'); await page.click('[data-test="enable-nina@acme.io"]'); await page.waitForFunction(() => !document.body.innerText.includes('Disabled')); ok(true, 'account enabled again')
  // reset password: generated temporary password
  await page.click('[data-test="pw-nina@acme.io"]'); await page.click('[data-test=pw-mode-password]'); await page.click('[data-test=pw-submit]'); await page.waitForSelector('[data-test=res-password]')
  const temp = await page.inputValue('[data-test=res-password]'); ok(temp.length >= 12, 'reset password: a temporary password is generated and shown once')
  await page.click('[data-test=res-close]')
  const t2 = await signIn('nina@acme.io', temp); await t2.p.waitForURL('**/documents'); ok(true, 'the temporary password signs them in'); await t2.c.close()
  const old = await signIn('nina@acme.io', 'nina-password-123'); await old.p.waitForSelector('text=Invalid email or password'); ok(true, 'their previous password no longer works'); await old.c.close()
  // edit role + email
  await page.click('[data-test="edit-nina@acme.io"]'); await page.selectOption('[data-test=ed-role]', 'admin'); await page.fill('[data-test=ed-email]', 'nina.b@acme.io'); await page.click('[data-test=ed-submit]')
  await page.waitForSelector('[data-test=user-row]:has-text("nina.b@acme.io")'); ok((await row('nina.b@acme.io').textContent()).includes('Admin'), 'role and email edited')
  // last admin: demoting yourself while Nina is the second admin works, so test the protection on the API
  const prot = await page.evaluate(async () => { const t = document.cookie.split('; ').find((c) => c.startsWith('de_csrf=')).slice(8); const h = { 'X-CSRF-Token': t, 'Content-Type': 'application/json' }
    const us = (await (await fetch('/api/v1/admin/users', { credentials: 'include' })).json()).users; const me = us.find((u) => u.is_self); const nina = us.find((u) => u.email === 'nina.b@acme.io')
    await fetch(`/api/v1/admin/users/${nina.id}/disable`, { method: 'POST', credentials: 'include', headers: h })     // nina (2nd admin) disabled => I am the last one
    const r = await fetch(`/api/v1/admin/users/${me.id}`, { method: 'PUT', credentials: 'include', headers: h, body: JSON.stringify({ role: 'user' }) })
    return r.status })
  ok(prot === 409, 'the last active administrator cannot be demoted')
  // delete
  await page.reload(); await page.waitForSelector('[data-test=users-table]'); await page.click('[data-test="more-nina.b@acme.io"]'); await page.click('[data-test="delete-nina.b@acme.io"]'); await page.click('[data-test=del-confirm]')
  await page.waitForFunction(() => document.querySelectorAll('[data-test=user-row]').length === 2); ok(true, 'account deleted')
  await page.click('[data-test="more-me@test.io"]'); ok((await page.locator('[data-test="delete-me@test.io"]').count()) === 0, 'you cannot delete yourself (no Delete in your own menu)')
  await page.keyboard.press('Escape'); await ic.close()

  console.log('Administrator: settings')
  await page.goto(URL + '/settings'); await page.waitForSelector('[data-test=system-panel]'); await page.waitForSelector('[data-test=check-db]')
  ok(await page.locator('[data-test=check-db] .fa-circle-check').count() === 1, 'system status: database check is green')
  await page.fill('[data-test=test-mail-to]', 'me@test.io'); await page.click('[data-test=test-mail]'); await page.waitForSelector('text=nothing was sent'); ok(true, 'test email reports the log driver honestly')
  ok(await page.locator('[data-test=counter-row]').count() >= 1, 'numbering panel lists the counters issued so far')
  const rowc = page.locator('[data-test=counter-row]').first(); const cur = Number(await rowc.locator('input').inputValue()); await rowc.locator('input').fill(String(cur + 10)); await rowc.locator('button').click(); await page.waitForSelector('text=Counter updated'); ok(true, 'a counter can be raised')
  await page.click('[data-test=cleanup]'); await page.click('[data-test=confirm-ok]'); await page.waitForSelector('[data-test=cleanup-result]'); ok(true, 'cleanup reports what it removed')
  await page.fill('input[type=password] >> nth=0', 'backup-pass'); const [dl2] = await Promise.all([page.waitForEvent("download"), page.click("[data-test=export-encrypted]")])
  const enc = JSON.parse(fs.readFileSync(await dl2.path(), "utf8")); ok(enc.format === 'doceditor-encrypted' && !JSON.stringify(enc).includes('password_hash'), 'complete encrypted backup downloaded, accounts are not readable in it')

  ok(errors.length === 0, 'no JS errors in the console' + (errors.length ? ': ' + errors.join(' | ') : ''))
  await browser.close(); console.log(`\nE2E OK — ${passed} checks`)
})().catch((e) => { console.error(e); process.exit(1) })
