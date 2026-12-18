import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
let chromium;
try {
  ({ chromium } = require('playwright'));
} catch (error) {
  console.log(`PLAYWRIGHT_UNAVAILABLE=${error.message}`);
  process.exit(0);
}

async function measure(browser, name, url) {
  const context = await browser.newContext();
  const page = await context.newPage();
  const apiRequests = [];
  const failed = [];
  page.on('response', (response) => {
    if (response.url().includes('/api/')) {
      apiRequests.push({ url: response.url(), status: response.status() });
    }
  });
  page.on('requestfailed', (request) => failed.push(request.url()));
  const started = Date.now();
  await page.goto(url, { waitUntil: 'networkidle', timeout: 60000 });
  const elapsed = Date.now() - started;
  const resources = await page.evaluate(() => performance.getEntriesByType('resource').map((r) => ({
    name: r.name,
    type: r.initiatorType,
    duration: Math.round(r.duration),
  })));
  console.log(JSON.stringify({
    name,
    elapsedMs: elapsed,
    apiRequests,
    failed,
    resources: resources.length,
    jsResources: resources.filter((r) => r.name.includes('.js') || r.name.includes('.tsx')).length,
  }));
  await context.close();
}

const browser = await chromium.launch({ headless: true });
await measure(browser, 'vite-dev-login', 'http://127.0.0.1:5173/login');
await measure(browser, 'vite-dev-landing', 'http://127.0.0.1:5173/');
await measure(browser, 'production-login', 'http://127.0.0.1:4000/login');
await measure(browser, 'production-landing', 'http://127.0.0.1:4000/');
await browser.close();
