const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium, expect } = require('@playwright/test');

const origin = process.env.FUNDING_DEMO_ORIGIN || 'http://127.0.0.1:4477';
const output = path.resolve('test-results/funding-analysis-demo');
fs.mkdirSync(output, { recursive: true });

(async () => {
  const browser = await chromium.launch({ headless: true });
  const errors = [],
    requests = [];
  try {
    const page = await browser.newPage({
      viewport: { width: 1440, height: 1050 },
      acceptDownloads: true,
    });
    page.on('pageerror', (error) => errors.push(error.message));
    await page.route('**/*', (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== origin || url.pathname.startsWith('/api')) {
        requests.push(url.href);
        return route.abort();
      }
      return route.continue();
    });
    await page.goto(`${origin}/funding-analysis-demo.html`);
    await expect(page.getByTestId('funding-analysis-demo')).toBeVisible();
    await expect(page.locator('.opportunity-table tbody tr')).toHaveCount(8);
    await expect(page.getByTestId('scenario-net')).toHaveText('+119.56');
    await page.screenshot({ path: path.join(output, 'desktop.png'), fullPage: true });
    await expect(page.locator('.depth-row')).toHaveCount(2);
    await page.getByLabel('资费延续比例').evaluate((el) => {
      el.value = '0';
      el.dispatchEvent(new Event('input', { bubbles: true }));
    });
    await expect(page.getByTestId('scenario-net')).toHaveText('-174.44');
    await expect(page.locator('.scenario-explanation')).toContainText('正资费条件不满足');
    await page.getByRole('button', { name: '恢复基准情景', exact: true }).click();
    await expect(page.getByTestId('scenario-net')).toHaveText('+119.56');
    await page.getByRole('button', { name: '产品与事件', exact: true }).click();
    await page.getByRole('button', { name: /急涨现金压力 ↗/ }).click();
    await expect(page.locator('.scenario-explanation')).toContainText('假设储备不足');
    await page.getByRole('button', { name: '容量与现金', exact: true }).click();
    await expect(page.locator('.ledger-total dd')).toHaveClass(/negative/);
    await page.screenshot({ path: path.join(output, 'cash-stress.png'), fullPage: false });
    await page.getByRole('button', { name: '恢复基准情景', exact: true }).click();
    await page.getByLabel('持有期', { exact: true }).selectOption('1');
    await expect(page.getByTestId('scenario-net')).toHaveText('-132.44');
    await page.getByLabel('持有期', { exact: true }).selectOption('7');
    await page.getByLabel('单腿名义金额', { exact: true }).selectOption('500000');
    await page.locator('[data-pair="sol-bg"] .pair-button').click();
    await expect(page.locator('.capacity-verdict')).toContainText('深度不足');
    await page.getByLabel('单腿名义金额', { exact: true }).selectOption('100000');
    await page.getByRole('button', { name: '股票', exact: true }).click();
    await expect(page.locator('.opportunity-table tbody tr')).toHaveCount(1);
    await expect(page.getByTestId('scenario-net')).toHaveText('待核验');
    const downloadPromise = page.waitForEvent('download');
    await page.getByRole('button', { name: '导出当前情景 ↓', exact: true }).click();
    const download = await downloadPromise;
    const csv = fs.readFileSync(await download.path(), 'utf8');
    assert.ok(csv.includes('"净收益_USDT","待核验"'));
    assert.ok(csv.includes('全部为合成模拟情景'));
    await page.getByRole('button', { name: '全部', exact: true }).click();
    await page.getByLabel('搜索配对').fill('not-found');
    await expect(page.getByText('没有符合条件的配对', { exact: true })).toBeVisible();
    await expect(page.locator('.pair-research')).toHaveCount(0);
    await page.getByRole('button', { name: '清除筛选', exact: true }).click();
    await page.getByLabel('交易所', { exact: true }).selectOption('Bybit');
    await expect(page.locator('.opportunity-table tbody tr')).toHaveCount(3);
    await page.getByLabel('仅可研究', { exact: true }).check();
    await expect(page.locator('.opportunity-table tbody tr')).toHaveCount(1);
    await page.getByLabel('仅可研究', { exact: true }).uncheck();
    await page.getByLabel('交易所', { exact: true }).selectOption('全部交易所');
    await page.getByLabel('机会排序').selectOption('funding');
    await expect(page.locator('.opportunity-table tbody tr').first()).toHaveAttribute(
      'data-pair',
      'sol-bg',
    );
    await page.locator('[data-pair="btc-bn"] .pair-button').click();
    await page.getByRole('button', { name: '容量与现金', exact: true }).click();
    await page.setViewportSize({ width: 390, height: 844 });
    await page.evaluate(() => window.scrollTo(0, 0));
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    );
    assert.ok(overflow <= 1, `Mobile overflow: ${overflow}`);
    await page.screenshot({ path: path.join(output, 'mobile.png'), fullPage: true });
    await page.getByRole('button', { name: '研究口径 ↗', exact: true }).click();
    await expect(page.getByLabel('研究口径', { exact: true })).toContainText(
      '持仓收益与下单留在各自工作区',
    );
    assert.deepEqual(requests, [], 'Standalone demo must not call APIs or external services');

    assert.deepEqual(errors, []);
    console.log(
      JSON.stringify(
        {
          result: 'passed',
          standalone: 'filters, depth, scenarios, CSV, 390px',
          externalRequests: requests.length,
          pageErrors: errors.length,
          screenshots: output,
        },
        null,
        2,
      ),
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
