import { expect, test } from '@playwright/test';

test('the former cross-spread demo link opens unified analysis and imports a chart quote', async ({
  page,
}) => {
  await page.route(/^https?:\/\/(?!127\.0\.0\.1(?::\d+)?\/|localhost(?::\d+)?\/)/, (route) =>
    route.abort(),
  );
  await page.goto('/#/login');
  await page.getByPlaceholder('请输入账号').fill('e2e_ceo');
  await page.getByPlaceholder('请输入密码').fill(process.env.E2E_SHARED_PASSWORD!);
  await page.getByRole('button', { name: '登录', exact: true }).click();
  await expect(page).not.toHaveURL(/\/login(?:\?|$)/);

  const bucketMs = 900_000;
  const end = Math.floor(Date.now() / bucketMs) * bucketMs;
  const points = [
    { at: end - 3 * bucketMs, midSpread: '-4.75', buySpread: '-4.55', sellSpread: '-4.95' },
    { at: end - 2 * bucketMs, midSpread: '-5.75', buySpread: '-5.55', sellSpread: '-5.95' },
    { at: end - bucketMs, midSpread: '-7.00', buySpread: '-6.80', sellSpread: '-7.20' },
  ].map((point, index) => ({
    ...point,
    bucket: point.at,
    sample: index === 2 ? 'partial_minute_close' : 'paired_sample',
  }));
  const stats = { sampleCount: 2, p10: '-5.65', p50: '-5.25', p90: '-4.85' };
  await page.route('**/cross-spread/history?*', (route) =>
    route.fulfill({
      json: {
        windowStart: end - 86_400_000,
        windowEnd: end,
        archiveThrough: points[2].at,
        bucketMs,
        points,
        distribution: { ...stats, p25: '-5.5', p75: '-5' },
        sessionDistribution: { asia: stats, europe: { sampleCount: 0 }, us: { sampleCount: 0 } },
      },
    }),
  );
  await page.route('**/research/strategies/pairs/cross-gold/latest', (route) =>
    route.fulfill({
      status: 200,
      json: {
        status: 'unavailable',
        stale: false,
        receivedAt: null,
        data: null,
      },
    }),
  );
  await page.goto('/#/strategy/platform?desk=crossSpread&section=analysisDemo');
  await expect(page).toHaveURL(/section=analysis$/);
  await expect(page.getByRole('button', { name: '行情分析 · 新版', exact: true })).toHaveCount(0);
  const pane = page.getByRole('region', { name: '跨所价差研究' });
  await expect(pane.getByText('暂无有效的最新配对报价', { exact: true })).toBeVisible();
  await expect(pane.getByText(/P10–P90 -5.65 至 -4.85/)).toBeVisible();
  const plot = pane.locator('.trend-plot');
  await expect(plot.locator('svg')).toBeVisible();
  const x = await plot.evaluate((el) => (62 + el.clientWidth - 25) / 2);
  await plot.click({ position: { x, y: 150 } });
  const quote = pane.getByLabel('图中历史报价');
  await expect(quote).toContainText('图中选点');
  await quote.getByRole('button', { name: '带入卖出 -5.95' }).click();
  await expect(pane.getByRole('textbox', { name: '开仓卖出价差（U/oz）' })).toHaveValue('-5.95');
  await expect(pane.getByRole('textbox', { name: '平仓买入价差（U/oz）' })).toHaveValue('');
  await expect(pane.getByRole('heading', { name: '价差统计分析' })).toBeVisible();
  await expect(pane.getByRole('row', { name: /亚洲/ })).toContainText('-5.25');
  await expect(pane.getByRole('row', { name: /欧洲/ })).toContainText('—');
});
