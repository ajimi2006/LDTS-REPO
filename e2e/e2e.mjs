// Browser end-to-end + responsive checks. Usage: BASE_URL=http://localhost:4000 node e2e/e2e.mjs
// Requires `npm i -D playwright` (or a preinstalled Playwright) and a seeded database (npm run seed in /server).
import { createRequire } from 'module';
const require = createRequire(process.env.PLAYWRIGHT_RESOLVE_FROM ?? import.meta.url);
const { chromium } = require('playwright');
import fs from 'fs';

const BASE = process.env.BASE_URL ?? 'http://localhost:4000';
const OUT = process.env.SHOTS ?? new URL('./screenshots/', import.meta.url).pathname;
fs.mkdirSync(OUT, { recursive: true });
const PW = 'Demo1234';
let pass = 0, fail = 0; const results = [];
let lastPage = null;
const check = async (name, fn) => { try { await fn(); pass++; results.push(`PASS ${name}`); } catch (e) { fail++; results.push(`FAIL ${name}: ${String(e.message).split('\n')[0]}`); try { await lastPage?.screenshot({ path: OUT + 'fail-' + name.replace(/\W+/g, '-').slice(0, 40) + '.png' }); } catch {} } };
const ok = (c, m) => { if (!c) throw new Error(m); };

const browser = await chromium.launch();
async function session(viewport, creds) {
  const ctx = await browser.newContext({ viewport, deviceScaleFactor: 1 });
  await ctx.route(/fonts\.(googleapis|gstatic)\.com/, (r) => r.abort()); // sandbox has no font CDN access
  const page = await ctx.newPage(); page.setDefaultTimeout(8000); lastPage = page; const errors = []; page.on('pageerror', (e) => errors.push(e.message)); page.on('console', (m) => m.type() === 'error' && !/favicon|Failed to load resource/.test(m.text()) && errors.push(m.text()));
  if (creds) { await page.goto(`${BASE}/login`); await page.fill('input[type=email]', creds[0]); await page.fill('input[type=password]', PW); await page.click('button[type=submit]'); await page.waitForURL(/\/(app|portal|admin)/); }
  return { ctx, page, errors };
}
const overflow = (page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

// ---- Desktop owner journey
const D = await session({ width: 1366, height: 820 }, ['owner@demo-store.test']);
await check('owner lands on dashboard with real figures', async () => {
  await D.page.waitForSelector('text=Total outstanding'); const t = await D.page.textContent('main');
  ok(/RM\s?2,460\.00/.test(t), 'outstanding RM2,460.00 expected, got: ' + t.slice(0, 200)); ok(/Overdue/.test(t), 'overdue card'); await D.page.screenshot({ path: OUT + 'desktop-dashboard.png' });
});
await check('customers list searches and opens profile', async () => {
  await D.page.click('nav >> text=Customers'); await D.page.fill('input[type=search]', 'aminah'); await D.page.waitForFunction(() => document.querySelectorAll('tbody tr').length === 1 && /Aminah/.test(document.querySelector('tbody tr').textContent)); ok(true);
  await D.page.click('tbody tr'); await D.page.waitForSelector('text=Payment history'); ok(/RM\s?500\.00/.test(await D.page.textContent('main')), 'outstanding 500'); await D.page.screenshot({ path: OUT + 'desktop-customer.png' });
});
await check('add customer via form (validation then success)', async () => {
  await D.page.goto(`${BASE}/app/customers?new=1`); await D.page.waitForSelector('[role=dialog]');
  await D.page.fill('[role=dialog] input >> nth=0', 'Test E2E Customer'); await D.page.fill('[role=dialog] input[type=tel]', 'abc'); await D.page.click('[role=dialog] button:has-text("Save")');
  await D.page.waitForSelector('[role=alert]'); await D.page.fill('[role=dialog] input[type=tel]', '0171112222'); await D.page.click('[role=dialog] button:has-text("Save")');
  await D.page.waitForURL(/customers\/[0-9a-f-]{36}/); await D.page.waitForSelector('text=Test E2E Customer');
});
let newDebtUrl;
await check('create instalment debt for the new customer', async () => {
  await D.page.click('a:has-text("New debt")'); await D.page.waitForSelector('text=What is owed');
  await D.page.fill('input[type=number] >> nth=0', '900'); await D.page.fill('input:not([type]) >> nth=0', 'E2E laptop'); await D.page.click('[role=radio]:has-text("Instalments")');
  await D.page.fill('label:has-text("Number of instalments") input', '3'); await D.page.click('button:has-text("Create debt")'); await D.page.waitForURL(/debts\/[0-9a-f-]{36}/);
  await D.page.waitForSelector('text=Outstanding balance'); const t = await D.page.textContent('main'); ok(/RM\s?900\.00/.test(t), 'balance 900'); ok(/300\.00/.test(t), 'instalments of 300'); newDebtUrl = D.page.url();
});
await check('record partial payment -> balance 700 + status partially paid', async () => {
  await D.page.click('button:has-text("Record payment")'); await D.page.fill('[role=dialog] input[type=number]', '200'); await D.page.click('[role=dialog] button:has-text("Record payment")');
  await D.page.waitForSelector('text=Payment recorded'); await D.page.waitForSelector('text=Partially paid'); ok(/RM\s?700\.00/.test(await D.page.textContent('main')), 'balance 700');
});
await check('reverse payment needs reason and restores balance', async () => {
  await D.page.click('button:has-text("Reverse")'); const btn = D.page.locator('[role=dialog] button:has-text("Reverse")'); ok(await btn.isDisabled(), 'disabled without reason');
  await D.page.fill('[role=dialog] textarea', 'Entered by mistake'); await btn.click(); await D.page.waitForSelector('text=Payment reversed'); await D.page.waitForFunction(() => /RM\s?900\.00/.test(document.querySelector('main').textContent));
  await D.page.screenshot({ path: OUT + 'desktop-debt.png', fullPage: true });
});
await check('over-balance payment is rejected with a clear message', async () => {
  await D.page.click('button:has-text("Record payment")'); await D.page.evaluate(() => document.querySelector('[role=dialog] input[type=number]').removeAttribute('max')); await D.page.fill('[role=dialog] input[type=number]', '9999');
  await D.page.click('[role=dialog] button:has-text("Record payment")'); await D.page.waitForSelector('[role=dialog] [role=alert]:has-text("exceeds")'); await D.page.keyboard.press('Escape');
});
await check('debts list filters overdue', async () => { await D.page.goto(`${BASE}/app/debts`); await D.page.selectOption('select[aria-label=Status]', 'overdue'); await D.page.waitForSelector('tbody tr'); ok((await D.page.locator('tbody tr:has-text("Overdue")').count()) >= 1, 'overdue row'); });
await check('payments page shows the pending customer submission and owner can confirm', async () => {
  await D.page.goto(`${BASE}/app/payments?status=pending`); await D.page.waitForSelector('tbody tr:has-text("customer")'); await D.page.click('tbody tr:has-text("customer") button:has-text("Confirm")');
  await D.page.click('[role=dialog] button:has-text("Confirm payment")'); await D.page.waitForSelector('text=Payment updated'); await D.page.screenshot({ path: OUT + 'desktop-payments.png' });
});
await check('reports render, filter and export CSV', async () => {
  await D.page.goto(`${BASE}/app/reports`); await D.page.waitForSelector('text=Total outstanding'); await D.page.click('[role=tab]:has-text("Payment history")'); await D.page.waitForSelector('thead >> text=Reference');
  const [dl] = await Promise.all([D.page.waitForEvent('download'), D.page.click('button:has-text("Export CSV")')]); ok(dl.suggestedFilename().endsWith('.csv'), 'csv download'); await D.page.screenshot({ path: OUT + 'desktop-reports.png' });
});
await check('notification centre lists items and marks all read', async () => {
  await D.page.goto(`${BASE}/app/notifications`); await D.page.waitForSelector('li'); await D.page.click('button:has-text("Mark all as read")'); await D.page.waitForSelector('text=0 unread');
});
await check('audit history and team pages load', async () => { await D.page.goto(`${BASE}/app/audit`); await D.page.waitForSelector('text=payment.reversed'); await D.page.goto(`${BASE}/app/staff`); await D.page.waitForSelector('text=Siti Nurhaliza'); await D.page.goto(`${BASE}/app/settings`); await D.page.waitForSelector('text=Payment & debt rules'); });
await check('sign out returns to login and protects /app', async () => { await D.page.click('button[aria-label="Sign out"]'); await D.page.waitForURL(/login/); await D.page.goto(`${BASE}/app`); await D.page.waitForURL(/login/); });
await check('no console/page errors on desktop journey', async () => ok(D.errors.length === 0, D.errors.join(' | ')));
await D.ctx.close();

// ---- Staff with limited permissions
const S = await session({ width: 1366, height: 800 }, ['staff@demo-store.test']);
await check('staff nav hides owner-only areas and API blocks direct access', async () => {
  const nav = await S.page.textContent('aside nav'); ok(!/Team|Settings|Audit|Reports/.test(nav), 'owner links hidden: ' + nav);
  await S.page.goto(`${BASE}/app/staff`); await S.page.waitForSelector('[role=alert]'); });
await S.ctx.close();

// ---- Customer portal on a phone
const M = await session({ width: 390, height: 844 }, ['aminah@customer.test']);
await check('customer portal home (mobile) shows own balance only', async () => { await M.page.waitForSelector('text=You owe'); const t = await M.page.textContent('main'); ok(/RM\s?(400|500)\.00/.test(t), 'own balance (500, or 400 after the owner confirmed her pending RM100)'); ok(!/Kumar|Farid/.test(t), 'no other customers'); await M.page.screenshot({ path: OUT + 'mobile-portal-home.png' }); });
await check('portal has no horizontal overflow on phone', async () => { for (const p of ['/portal', '/portal/debts', '/portal/payments', '/portal/notifications', '/portal/profile']) { await M.page.goto(BASE + p); await M.page.waitForLoadState('networkidle'); ok((await overflow(M.page)) <= 1, `overflow on ${p}`); } });
await check('portal debt detail, schedule and payment submission (pending)', async () => {
  await M.page.goto(`${BASE}/portal/debts`); await M.page.click('a:has-text("Acer")'); await M.page.waitForSelector('text=Repayment plan'); await M.page.screenshot({ path: OUT + 'mobile-portal-debt.png', fullPage: true });
  await M.page.click('button:has-text("made a payment")'); await M.page.fill('[role=dialog] input[type=number]', '50'); await M.page.click('[role=dialog] button:has-text("Submit")'); await M.page.waitForSelector('text=Payment submitted'); });
await check('customer cannot open staff pages', async () => { await M.page.goto(`${BASE}/app`); await M.page.waitForURL(/portal/); });
await check('no console/page errors in portal', async () => ok(M.errors.length === 0, M.errors.join(' | ')));
await M.ctx.close();

// ---- Responsive owner app (phone + tablet)
for (const [name, vp] of [['phone', { width: 390, height: 844 }], ['tablet', { width: 820, height: 1100 }]]) {
  const R = await session(vp, ['owner@demo-store.test']);
  await check(`owner app has no horizontal page overflow at ${name} width`, async () => { for (const p of ['/app', '/app/customers', '/app/debts', '/app/debts/new', '/app/payments', '/app/reports', '/app/notifications', '/app/settings']) { await R.page.goto(BASE + p); await R.page.waitForLoadState('networkidle'); const o = await overflow(R.page); ok(o <= 1, `${p} overflows by ${o}px`); } await R.page.goto(BASE + '/app'); await R.page.waitForLoadState('networkidle'); await R.page.screenshot({ path: OUT + `${name}-dashboard.png` }); });
  await check(`${name}: mobile menu opens and navigates`, async () => { if (vp.width < 1024) { await R.page.goto(BASE + '/app'); await R.page.click('button[aria-label="Open menu"]'); await R.page.click('aside >> text=Debts >> nth=-1'); await R.page.waitForURL(/\/app\/debts/); } });
  await R.ctx.close();
}

// ---- Landing / auth pages responsive
const L = await session({ width: 390, height: 844 });
await check('landing, login, register render without overflow on phone', async () => { for (const p of ['/', '/login', '/register']) { await L.page.goto(BASE + p); await L.page.waitForLoadState('networkidle'); ok((await overflow(L.page)) <= 1, p + ' overflow'); } await L.page.goto(BASE + '/'); await L.page.screenshot({ path: OUT + 'mobile-landing.png' }); });
await check('registration flow creates a business and opens an empty dashboard', async () => {
  await L.page.goto(BASE + '/register'); const email = `e2e${Date.now()}@t.test`;
  await L.page.fill('label:has-text("Business name") input', 'E2E Bakery'); await L.page.fill('label:has-text("Your full name") input', 'Eve Baker'); await L.page.fill('label:has-text("Email") input', email); await L.page.fill('label:has-text("Password") input', 'Passw0rdTest'); await L.page.click('button[type=submit]');
  await L.page.waitForURL(/\/app/); await L.page.waitForSelector('text=first debt on record'); });
await check('wrong password shows an error, not a crash', async () => { await L.page.context().clearCookies(); await L.page.goto(BASE + '/login'); await L.page.fill('input[type=email]', 'owner@demo-store.test'); await L.page.fill('input[type=password]', 'nope12345'); await L.page.click('button[type=submit]'); await L.page.waitForSelector('[role=alert]:has-text("Incorrect")'); });
await L.ctx.close();

// ---- Platform admin
const A = await session({ width: 1280, height: 800 }, ['admin@ldts.test']);
await check('platform admin sees tenants metadata but no financial data', async () => { await A.page.waitForSelector('text=Rahman Laptops'); const t = await A.page.textContent('main'); ok(/Rahman Laptops/.test(t), 'tenant listed'); ok(!/RM\s?\d/.test(t), 'no money shown'); await A.page.goto(BASE + '/app'); await A.page.waitForURL(/admin/); });
await A.ctx.close();

await browser.close();
console.log(results.join('\n')); console.log(`\n${pass} passed, ${fail} failed`); process.exit(fail ? 1 : 0);
