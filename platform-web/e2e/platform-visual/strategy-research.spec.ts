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
  await expect(research.getByRole('heading', { name: '标的走势', exact: true })).toBeVisible();
  await expect(research.getByRole('columnheader', { name: '预测费率' })).toBeVisible();
  await expect(research.getByRole('columnheader', { name: '上笔资费' })).toBeVisible();
  await expect(
    research.getByRole('columnheader', { name: '7日累计资费', exact: true }),
  ).toBeVisible();
  await expect(
    research.getByRole('columnheader', { name: '30日累计资费', exact: true }),
  ).toBeVisible();
  await expect(
    research.locator('button[aria-pressed="true"]').filter({ hasText: /^近90日$/ }),
  ).toHaveCount(1);
  await expect(
    research.getByRole('group', { name: '标的走势范围' }).getByRole('button', { name: '近30日' }),
  ).toHaveAttribute('aria-pressed', 'true');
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
  await expect(research.getByRole('button', { name: '明细', exact: true })).toHaveCount(1);
  await expect(research.getByRole('button', { name: /P10–P90|重置纵轴/ })).toHaveCount(0);
  await expect(research.getByText('查询已采集历史', { exact: true })).toHaveCount(0);
  await expect(research.getByRole('heading', { name: '资费基差表', exact: true })).toHaveCount(0);
  expect(requests.some((entry) => entry.includes('/data-status'))).toBe(false);
  expect(requests.filter((entry) => entry.startsWith('POST'))).toHaveLength(0);
  await expect(research.getByText(/条件实验/)).toHaveCount(0);
  const borrowLevel = research.getByLabel('借贷费率时间级别', { exact: true });
  await borrowLevel.scrollIntoViewIfNeeded();
  await expect(borrowLevel).toHaveValue('15m');
  const changed = page.waitForResponse(
    (response) =>
      response.url().includes('view=borrow') && response.url().includes('resolution=4h'),
  );
  await borrowLevel.selectOption('4h');
  expect((await (await changed).json()).data.bucketMs).toBe(14_400_000);
  await expect(research.getByText('近7日累计', { exact: true })).toBeVisible();
  await expect(research.getByText('已观测 0 / 168 小时')).toBeVisible();
  const trendLevel = research.getByLabel('标的走势时间级别', { exact: true });
  await expect(trendLevel).toHaveValue('1h');
  const finer = ['trend', 'basis'].map((view) =>
    page.waitForResponse(
      (response) =>
        response.url().includes(`view=${view}`) && response.url().includes('resolution=5m'),
    ),
  );
  await trendLevel.selectOption('5m');
  for (const response of await Promise.all(finer)) {
    expect((await response.json()).data.bucketMs).toBe(300_000);
  }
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
    r.url().includes('/cross-spread/history?window=30d&resolution=1h'),
  );
  await page.goto('/#/strategy/platform?desk=crossSpread&section=analysis');
  const pane = page.getByRole('region', { name: '跨所价差研究' });
  const range = pane.getByRole('group', { name: '价差时间范围' });
  await expect(pane.getByRole('heading', { name: '跨所价差走势' })).toBeVisible();
  expect((await defaultHistory).status()).toBe(200);
  await expect(range.getByRole('button', { name: '近30日', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await expect(pane.getByLabel('跨所价差时间级别', { exact: true })).toHaveValue('1h');
  for (const [name, window] of [
    ['近7日', '7d'],
    ['近90日', '90d'],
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

test('cross-spread tabs share statistics and keep the execution monitor', async ({ page }) => {
  await page.setViewportSize({ width: 1680, height: 1050 });
  await page.route(/^https?:\/\/(?!127\.0\.0\.1(?::\d+)?\/|localhost(?::\d+)?\/)/, (route) =>
    route.abort(),
  );
  await page.goto('/#/login');
  await page.getByPlaceholder('请输入账号').fill('e2e_ceo');
  await page.getByPlaceholder('请输入密码').fill(process.env.E2E_SHARED_PASSWORD!);
  await page.getByRole('button', { name: '登录', exact: true }).click();
  await expect(page).not.toHaveURL(/\/login(?:\?|$)/);

  // Deliberate sample data keeps this UI test independent of the isolated archive's date coverage.
  await page.route('**/research/strategies/cross-spread/history?**', (route) => {
    const query = new URL(route.request().url()).searchParams;
    const selected =
      query.get('window') === '30d' &&
      query.get('resolution') === '4h' &&
      query.get('mode') === 'filtered';
    const bucketMs =
      query.get('resolution') === '1d'
        ? 86_400_000
        : query.get('resolution') === '4h'
        ? 14_400_000
        : 900_000;
    const end = Date.now();
    const baseline = selected ? 0 : 5;
    return route.fulfill({
      json: {
        bucketMs,
        archiveThrough: end,
        windowStart: end - 2 * bucketMs,
        windowEnd: end,
        points: [],
        referenceMt5Close: '4000',
        closePoints: [2, 4].map((value, index) => ({
          at: end + (index - 1) * bucketMs,
          bucket: end + (index - 1) * bucketMs,
          spread: String(value + baseline),
          breakBefore: false,
          fromTicks: false,
        })),
        distribution: {
          sampleCount: 2,
          mean: String(3 + baseline),
          stdDev: '1',
          minimum: String(2 + baseline),
          maximum: String(4 + baseline),
          latestPercentile: '1',
          p10: String(2.2 + baseline),
          p25: String(2.5 + baseline),
          p50: String(3 + baseline),
          p75: String(3.5 + baseline),
          p90: String(3.8 + baseline),
        },
      },
    });
  });

  await page.goto('/#/strategy/platform?desk=crossSpread&section=analysis');
  const pane = page.getByRole('region', { name: '跨所价差研究' });
  const stats = page.getByRole('article', { name: '价差统计分析' });
  const range = pane.getByRole('group', { name: '价差时间范围', exact: true });
  const level = pane.getByLabel('跨所价差时间级别', { exact: true });
  const rateAxis = pane.getByRole('group', { name: '价差率，按最近样本对应的 MT5 收盘价换算' });
  await expect(rateAxis).toBeVisible();
  await pane.getByRole('button', { name: '过滤价差', exact: true }).click();
  await range.getByRole('button', { name: '近30日', exact: true }).click();
  await level.selectOption('4h');
  await expect(pane.getByRole('article', { name: '价差统计分析' })).toBeVisible();
  await expect(stats.locator('dd')).toHaveCount(10);
  await expect(stats.locator('dd').first()).toHaveText('3.00');
  await expect(stats.getByText('P25', { exact: true })).toBeVisible();
  await expect(stats.getByText('P75', { exact: true })).toBeVisible();
  const expected = await stats.locator('dd').allTextContents();

  await page.getByRole('button', { name: '交易执行', exact: true }).click();
  await expect(page).toHaveURL(/section=execution/);
  await expect(pane.getByRole('button', { name: '过滤价差', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await expect(range.getByRole('button', { name: '近30日', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await expect(level).toHaveValue('4h');
  await expect(rateAxis).toBeVisible();
  await expect(stats.locator('dd')).toHaveText(expected);
  await expect(page.getByRole('heading', { name: '价差统计分析', exact: true })).toHaveCount(1);
  const sidebar = page.locator('.cross-execution-sidebar');
  await expect(sidebar.getByRole('article', { name: '价差统计分析' })).toBeVisible();
  await expect(pane.getByRole('article', { name: '价差统计分析' })).toHaveCount(0);
  const monitor = sidebar.getByRole('heading', { name: '价差监控', exact: true });
  expect((await stats.boundingBox())!.y).toBeLessThan((await monitor.boundingBox())!.y);
  const monitorType = page.getByLabel('价差监控类型');
  await expect(monitorType).toHaveValue('做多价差');
  await monitorType.selectOption('做空价差');
  await expect(monitorType).toHaveValue('做空价差');
  await expect(stats.locator('dd')).toHaveText(expected);

  await range.getByRole('button', { name: '全部', exact: true }).click();
  await expect(level).toHaveValue('1d');
  await page.getByRole('button', { name: '行情分析', exact: true }).click();
  await expect(level).toHaveValue('1d');
  await range.getByRole('button', { name: '近30日', exact: true }).click();
  await expect(level).toHaveValue('4h');
  await expect(stats.locator('dd')).toHaveText(expected);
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
  const quarter = 900_000;
  const stamp = Math.floor(Date.now() / quarter) * quarter - 3_600_000;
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
            bucketMs: quarter,
            price: [
              [stamp - quarter, '990'],
              [stamp, '1000'],
              [stamp + quarter, '1005'],
            ],
            settlementPoints: [[stamp, '0']],
            openInterest: [[stamp, '42']],
            latestPrice: '1000',
            latestPriceAt: stamp,
          }
        : view === 'basis'
        ? {
            bucketMs: quarter,
            basis: [{ at: stamp, closeBasis: '7.123' }],
          }
        : null;
    return data === null
      ? route.fulfill({ status: 503, json: { detail: 'unavailable' } })
      : route.fulfill({ json: { data } });
  });
  await page.goto('/#/strategy/platform?desk=funding&section=analysis');
  const research = page.getByTestId('funding-research');
  await expect(research.getByRole('row', { name: /BTC \/ USDT/ })).toContainText('0.0123%');
  const chart = research.getByRole('img', { name: '标的走势三联图' });
  await chart.evaluate((item) => item.scrollIntoView({ block: 'start' }));
  await expect(chart.locator('svg')).toBeVisible();
  const stacked = research.locator('.funding-plot--stacked');
  await expect(stacked.getByRole('heading', { name: '资费基差' })).toBeVisible();
  await expect(stacked.getByRole('heading', { name: '持仓量' })).toBeVisible();
  await expect(stacked.locator('svg')).toHaveCount(1);
  const frame = (await chart.boundingBox())!;
  const plotWidth = frame.width - 76 - 70;
  await page.mouse.move(frame.x + 76 + plotWidth / 2, frame.y + 130);
  const zeroSettlement = chart.locator('svg text').filter({ hasText: /^已结算资费\s+0%$/ });
  await expect(zeroSettlement).toBeVisible();
  await page.mouse.move(frame.x + 76 + plotWidth * 0.94, frame.y + 130);
  await expect(zeroSettlement).toHaveCount(0);
  await research.getByRole('button', { name: '查看数据' }).click();
  await expect(chart.locator('svg')).toBeVisible();
  await expect(
    research.getByRole('table', { name: '已结算资费明细' }).locator('tbody tr'),
  ).toHaveCount(1);
  await expect(research.getByRole('heading', { name: '资费统计分析' })).toBeVisible();
  await expect(research.getByRole('heading', { name: '基差统计分析' })).toBeVisible();
  await research.getByLabel('单期资费（%）').fill('0.01');
  await research.getByLabel('进出基差变化（USDT / 单位）').fill('1');
  await research.getByLabel('双腿开平总费用（bp）').fill('10');
  await expect(research.getByText('预计净收益').locator('..')).toContainText('21.00');
  await expect(research.getByRole('heading', { name: '资费基差表' })).toHaveCount(0);
  await expect(research.getByRole('alert')).toContainText('行情暂不可用');
});
