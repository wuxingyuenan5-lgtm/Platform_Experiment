const path = require('path');

const assert = require('node:assert/strict');
const { chromium, expect } = require(path.join(
  process.cwd(),
  'node_modules',
  '@playwright',
  'test',
));

const origin = 'http://127.0.0.1:4373';

function requiredEnv(name) {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is required for authenticated E2E checks`);
  return value;
}

async function login(page) {
  await page.goto(`${origin}/#/login`, { waitUntil: 'domcontentloaded' });
  await page.getByPlaceholder(/账号|账户|请输入账号/).fill(requiredEnv('E2E_CEO_USERNAME'));
  await page.getByPlaceholder(/密码|请输入密码/).fill(requiredEnv('E2E_CEO_PASSWORD'));
  const response = page.waitForResponse((item) => item.url().endsWith('/api/v1/auth/login'));
  await page.getByRole('button', { name: /登录/ }).click();
  if (!(await response).ok()) throw new Error('login failed');
  await page.waitForURL((url) => !url.hash.includes('/login'), { timeout: 20_000 });
}

(async () => {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1366, height: 768 }, locale: 'zh-CN' });
  try {
    await login(page);
    const loaded = page.waitForResponse((r) =>
      r.url().endsWith('/api/v1/research/crypto/barker-campaigns'),
    );
    await page.goto(`${origin}/#/hedge-board/crypto?view=wealth`, {
      waitUntil: 'domcontentloaded',
    });
    const panel = page.getByTestId('crypto-wealth-panel');
    await expect(panel).toBeVisible();
    const response = await loaded;
    assert.equal(response.status(), 200);
    const { campaigns, status, source } = await response.json();
    assert.equal(source, 'https://app.barker.money/campaigns');
    assert.ok(
      ['ready', 'stale'].includes(status) && campaigns.length,
      'No Barker snapshot to test',
    );
    const active = campaigns.filter(
      (item) => !item.expiresAt || Date.parse(item.expiresAt) > Date.now(),
    );
    const rows = panel.locator('.wealth-row');
    await expect(rows).toHaveCount(active.length);
    for (const [filter, match] of [
      ['flex', (r) => r.lockDays === 0],
      ['locked', (r) => r.lockDays > 0],
      ['short', (r) => r.redemptionDays != null && r.redemptionDays <= 7],
    ]) {
      await panel.getByLabel('期限', { exact: true }).selectOption(filter);
      const matches = active.filter(match);
      await expect(rows).toHaveCount(matches.length);
      const expected = matches
        .map((item) => `https://app.barker.money/campaigns/${item.id}`)
        .sort();
      assert.deepEqual(
        (await rows.locator('a').evaluateAll((links) => links.map((a) => a.href))).sort(),
        expected,
      );
    }
    await panel.getByRole('button', { name: '重置' }).click();
    await panel.getByRole('button', { name: /年化收益率/ }).click();
    await expect(panel.locator('th[aria-sort="ascending"]')).toContainText('年化收益率');
    const rates = (await rows.locator('.apy').allTextContents()).map(parseFloat);
    assert.deepEqual(
      rates,
      active.map((c) => Number(c.apyPct)).sort((a, b) => a - b),
    );
    await panel.getByLabel('搜索理财活动').fill('NO_MATCH_TERM');
    await expect(panel.locator('.wealth-empty')).toBeVisible();
    await panel.getByRole('button', { name: '清除条件' }).click();
    await expect(rows).toHaveCount(active.length);
    console.log(
      `Barker ${status}: ${active.length} active cards, rates, source links and filters passed.`,
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
