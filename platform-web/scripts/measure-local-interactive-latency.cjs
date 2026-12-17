const assert = require('node:assert/strict');
const { chromium } = require('@playwright/test');

const origin = 'http://127.0.0.1:4373';
const market = '/hedge-board/macro?view=macro-market&section=macro';
const rates = '/hedge-board/macro?view=macro-details&section=macro-rates&subsection=us';
const samples = Number(process.argv[2] || 20);
const interval = Number(process.argv[3] || 5000);
const username = process.env.E2E_CEO_USERNAME || 'demo_ceo';
const password = process.env.E2E_CEO_PASSWORD || process.env.PLATFORM_DEMO_PASSWORD;

function percentile(rows, field) {
  const sorted = rows.map((row) => row[field]).sort((left, right) => left - right);
  return sorted[Math.ceil(sorted.length * 0.95) - 1];
}

async function sample(browser) {
  const context = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
  let csrfToken;
  try {
    const page = await context.newPage();
    page.setDefaultTimeout(15000);
    const formStart = performance.now();
    await page.goto(origin + '/#/login?redirect=' + encodeURIComponent(market), {
      waitUntil: 'domcontentloaded',
    });
    await page.getByPlaceholder('请输入账号').fill(username);
    const formMs = Math.round(performance.now() - formStart);
    await page.getByPlaceholder('请输入密码').fill(password);

    const loginStart = performance.now();
    const [loginResponse] = await Promise.all([
      page.waitForResponse((response) => response.url() === origin + '/api/v1/auth/login'),
      page.getByRole('button', { name: '登录', exact: true }).click(),
    ]);
    assert.equal(loginResponse.status(), 200);
    csrfToken = (await loginResponse.json()).csrfToken;
    await page.getByRole('heading', { name: '市场明细表', exact: true }).waitFor();
    await page.waitForFunction(() => [...document.querySelectorAll('tbody tr')].some(
      (row) => row.textContent.includes('CPI') && row.cells.length > 2,
    ));
    const loginToOverviewMs = Math.round(performance.now() - loginStart);

    const switchStart = performance.now();
    await page.evaluate((route) => { location.hash = route; }, rates);
    const title = page.getByRole('heading', { name: '美联储鹰鸽指数', exact: true });
    await page.locator('.widget-card').filter({ has: title })
      .locator('.source-series-plot svg').first().waitFor();
    const switchMs = Math.round(performance.now() - switchStart);
    const healthResponse = await context.request.get(origin + '/health/monitors');
    assert.equal(healthResponse.status(), 200);
    const health = await healthResponse.json();
    assert.equal(health.liveTradingEnabled, false);
    return {
      at: new Date().toISOString(), formMs, loginToOverviewMs, switchMs,
      historyPhase: health.managementProjection.historyPhase,
      historyPending: health.managementProjection.historyPending,
      accountSyncRunning: health.accountSync.running,
      accountHistoryRunning: health.accountHistory.running,
      auditRunning: health.dataAudit.running,
    };
  } finally {
    if (csrfToken) {
      const current = await context.request.get(origin + '/api/v1/auth/me', {
        headers: { 'X-CSRF-Token': csrfToken },
      });
      if (current.ok()) {
        const logout = await context.request.post(origin + '/api/v1/auth/logout', {
          headers: { Origin: origin, 'X-CSRF-Token': (await current.json()).csrfToken },
        });
        assert.equal(logout.status(), 200);
      }
    }
    await context.close();
  }
}

async function main() {
  assert.ok(password, 'Local demo account password is required');
  assert.ok(Number.isSafeInteger(samples) && samples > 0);
  assert.ok(Number.isSafeInteger(interval) && interval >= 3000);
  const browser = await chromium.launch({
    executablePath: process.env.VG_BENCH_CHROME ||
      'C:/Program Files/Google/Chrome/Application/chrome.exe',
  });
  const rows = [];
  try {
    for (let index = 0; index < samples; index++) {
      const row = await sample(browser);
      rows.push(row);
      console.log(JSON.stringify(row));
      if (index + 1 < samples) await new Promise((resolve) => setTimeout(resolve, interval));
    }
  } finally {
    await browser.close();
  }
  const loginP95 = percentile(rows, 'loginToOverviewMs');
  console.log(JSON.stringify({
    samples: rows.length, loginP95, switchP95: percentile(rows, 'switchMs'),
    backfillOverlap: rows.filter((row) => row.historyPhase === 'backfill').length,
    syncOverlap: rows.filter((row) => row.accountSyncRunning || row.accountHistoryRunning).length,
  }));
  assert.ok(loginP95 <= 2000, 'Login to overview exceeded the 2 second p95 budget');
}

main().catch((error) => {
  console.error(error.message.replaceAll(password || '__unset__', '[redacted]'));
  process.exitCode = 1;
});
