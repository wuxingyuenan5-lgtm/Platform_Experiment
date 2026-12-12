import { expect, test } from '@playwright/test';

test('research uses real isolated API, preserves unknowns and removes carry templates', async ({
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
  const requests: string[] = [];
  page.on('request', (request) => {
    if (request.url().includes('/research/strategies/'))
      requests.push(request.method() + ' ' + request.url());
  });
  await page.goto('/#/strategy/platform?desk=funding&section=analysisDemo');
  await expect(page).toHaveURL(/section=analysis$/);
  await expect(page.getByRole('button', { name: '行情分析（新）', exact: true })).toHaveCount(0);
  const research = page.getByTestId('funding-research');
  await expect(research.getByRole('heading', { name: '单笔持有测算' })).toBeVisible();
  await expect(research.getByRole('heading', { name: '标的价与资费走势' })).toBeVisible();
  await expect(
    research.locator('button[aria-pressed="true"]').filter({ hasText: /^近90日$/ }),
  ).toHaveCount(4);
  await expect(research.locator('tbody tr')).toHaveCount(16);
  await research.getByRole('button', { name: 'A股相关', exact: true }).click();
  await expect(research.locator('tbody tr th button')).toHaveText([
    'KSTR / USDT',
    'UNITREE / USDT',
    'ZHONGJI / USDT',
    'CXMT / USDT',
  ]);
  await research.getByRole('button', { name: '全部', exact: true }).first().click();
  await research.getByPlaceholder('搜索标的', { exact: true }).fill('eth');
  await expect(research.locator('tbody tr th button')).toHaveText(['ETH / USDT']);
  await research.getByPlaceholder('搜索标的', { exact: true }).fill('');
  await expect(research.getByRole('button', { name: /资费与收益|基差与拥挤/ })).toHaveCount(0);
  await expect(research.getByRole('heading', { name: '借贷费率', exact: true })).toBeVisible();
  await expect(research.getByRole('heading', { name: '资费基差', exact: true })).toBeVisible();
  await expect(research.getByRole('button', { name: '明细', exact: true })).toHaveCount(2);
  await expect(research.getByText('查询已采集历史', { exact: true })).toHaveCount(0);
  await expect(research.getByRole('heading', { name: '资费基差表', exact: true })).toHaveCount(0);
  expect(requests.some((entry) => entry.includes('/data-status'))).toBe(false);
  expect(requests.filter((entry) => entry.startsWith('POST'))).toHaveLength(0);
  await expect(research.getByText(/条件实验/)).toHaveCount(0);
  for (const [label, view] of [
    ['资费基差时间级别', 'basis'],
    ['借贷费率时间级别', 'borrow'],
    ['价格与持仓量时间级别', 'oi'],
  ]) {
    const select = research.getByLabel(label, { exact: true });
    await expect(select).toHaveValue('15m');
    const changed = page.waitForResponse(
      (response) =>
        response.url().includes('view=' + view) && response.url().includes('resolution=4h'),
    );
    await select.selectOption('4h');
    expect((await (await changed).json()).data.bucketMs).toBe(14_400_000);
  }
  const trendLevel = research.getByLabel('标的价与资费时间级别', { exact: true });
  await expect(trendLevel).toHaveValue('15m');
  const finer = page.waitForResponse(
    (response) => response.url().includes('view=trend') && response.url().includes('resolution=5m'),
  );
  await trendLevel.selectOption('5m');
  expect((await (await finer).json()).data.bucketMs).toBe(300_000);
});

test('cross-spread research exposes the trend windows and calculates without trading', async ({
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
  const defaultHistory = page.waitForResponse((r) =>
    r.url().includes('/cross-spread/history?window=90d'),
  );
  await page.goto('/#/strategy/platform?desk=crossSpread&section=analysis');
  const pane = page.getByRole('region', { name: '跨所价差研究' });
  const range = pane.getByRole('group', { name: '价差时间范围' });
  await expect(pane.getByRole('heading', { name: '跨所价差走势' })).toBeVisible();
  expect((await defaultHistory).status()).toBe(200);
  await expect(range.getByRole('button', { name: '近90日', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  for (const [name, window] of [
    ['近7日', '7d'],
    ['近30日', '30d'],
    ['近3年', '3y'],
    ['全部', 'all'],
  ]) {
    const read = page.waitForResponse((r) =>
      r.url().includes('/cross-spread/history?window=' + window),
    );
    await range.getByRole('button', { name, exact: true }).click();
    expect((await read).status()).toBe(200);
  }
  for (const label of [
    '查询已采集历史',
    '实时三价差',
    '机会分析',
    '黄金价格',
    '历史价格与已结算资费',
  ])
    await expect(pane.getByText(label, { exact: true })).toHaveCount(0);

  await expect(pane.getByRole('heading', { name: '价差统计分析', exact: true })).toBeVisible();
  await expect(pane.getByText('25% 分位', { exact: true })).toBeVisible();
  await expect(pane.getByText('75% 分位', { exact: true })).toBeVisible();
  const crossLevel = pane.getByLabel('跨所价差时间级别', { exact: true });
  await expect(crossLevel).toHaveValue('1d');
  const finerHistory = page.waitForResponse(
    (r) => r.url().includes('/cross-spread/history') && r.url().includes('resolution=4h'),
  );
  await crossLevel.selectOption('4h');
  expect((await (await finerHistory).json()).bucketMs).toBe(14_400_000);

  const writes: string[] = [];
  page.on('request', (r) => {
    if (r.method() === 'POST' && /trading.*(instructions|market-command|commands)/.test(r.url()))
      writes.push(r.url());
  });
  await pane.getByRole('button', { name: '填入示例' }).click();
  const calculation = page.waitForResponse((r) => r.url().endsWith('/cross-spread/scenario'));
  await pane.getByRole('button', { name: '计算损益', exact: true }).click();
  const response = await calculation;
  expect(response.status()).toBe(200);
  expect(await response.json()).toEqual({
    pricePnl: '25',
    netPnl: '14',
    breakEvenExitSpread: '5.8',
  });
  await expect(pane.getByLabel('情景结果')).toContainText('+14.00');
  await expect(pane.getByLabel('情景结果')).toContainText('开平仓手续费');
  await expect(pane.getByLabel('情景结果')).toContainText('持仓净收支');
  expect(writes).toHaveLength(0);

  await page.setViewportSize({ width: 390, height: 844 });
  const closeMenu = page.locator('.ant-drawer-close');
  if (await closeMenu.isVisible()) await closeMenu.click();
  await expect
    .poll(() => pane.evaluate((el) => el.scrollWidth - el.clientWidth))
    .toBeLessThanOrEqual(2);
});

// Presentation fixtures intentionally exercise populated data and a partial failure.
// Real venue coverage is checked separately against the running service.
test('funding price survives an unavailable borrow series and the budget uses matched legs', async ({
  page,
}) => {
  await page.goto('/#/login');
  await page.getByPlaceholder('请输入账号').fill('e2e_ceo');
  await page.getByPlaceholder('请输入密码').fill(process.env.E2E_SHARED_PASSWORD!);
  await page.getByRole('button', { name: '登录', exact: true }).click();
  await expect(page).not.toHaveURL(/\/login(?:\?|$)/);
  const day = 86_400_000;
  const stamp = Date.now() - 3_600_000;
  await page.route('**/research/strategies/funding/analysis?**', (route) => {
    const view = new URL(route.request().url()).searchParams.get('view');
    const data =
      view === 'board'
        ? {
            groups: [
              {
                id: 'crypto',
                label: '主流加密',
                symbols: [
                  {
                    symbol: 'BTC',
                    rate: '0.000123',
                    observedAt: new Date().toISOString(),
                    nextFundingTime: String(Date.now() + day),
                    markPrice: '1000',
                    fundingIntervalHours: 8,
                  },
                ],
              },
            ],
          }
        : view === 'trend'
        ? {
            bucketMs: day,
            price: [[stamp, '1000']],
            funding: [[stamp, '0.000123', 1]],
            latestPrice: '1000',
            latestPriceAt: stamp,
            stats: { total: '0.000123', count: 1, streak: 1, concentration: '1' },
          }
        : view === 'basis'
        ? {
            bucketMs: day,
            basis: [{ at: stamp, closeBasis: '7.123' }],
          }
        : view === 'oi'
        ? {
            bucketMs: day,
            price: [[stamp, '1000']],
            openInterest: [[stamp, '42', '1000']],
          }
        : null;
    return data === null
      ? route.fulfill({ status: 503, json: { detail: 'unavailable' } })
      : route.fulfill({ json: { data } });
  });
  await page.goto('/#/strategy/platform?desk=funding&section=analysis');
  const research = page.getByTestId('funding-research');
  await expect(research.locator('tbody')).toContainText('0.0123%');
  const chart = research.getByRole('img', { name: '永续收盘价与已结算资费走势' });
  await chart.scrollIntoViewIfNeeded();
  await expect(chart.locator('svg')).toBeVisible();
  await research.getByLabel('单期资费（%）').fill('0.01');
  await research.getByLabel('进出基差变化（USDT / 单位）').fill('1');
  await research.getByLabel('双腿开平总费用（bp）').fill('10');
  await expect(research.getByText('预计净收益').locator('..')).toContainText('21.00');
  await research.getByLabel('资费基差展示方式').getByRole('button', { name: '明细' }).click();
  await expect(research.getByText('7.123', { exact: true })).toBeVisible();
  await expect(research.getByRole('alert')).toContainText('行情暂不可用');
  await expect(research.getByRole('img', { name: '价格、OI 数量与估算名义 OI' })).toBeVisible();
});
