import { expect, test } from '@playwright/test';

test('manual review keeps available markets, requires a terminal response and reopens local drafts', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.route('**/*', (route) =>
    new URL(route.request().url()).hostname === '127.0.0.1' ? route.continue() : route.abort(),
  );
  await page.route('**/api/v1/research/**', (route) => route.fulfill({ status: 503, json: {} }));
  await page.route('**/api/v1/financial-ai/**', (route) =>
    route.fulfill({ status: 503, json: {} }),
  );
  let reads = 0;
  await page.route('**/api/v1/research/market-detail/macro*', (route) => {
    reads++;
    return route.fulfill({
      json: {
        status: 'ready',
        rows: [
          {
            id: 'macro-us10y',
            name: '美国 10Y',
            observationDate: '2026-12-18',
            status: 'ready',
            unit: 'percent',
            changeUnit: 'basis_points',
            source: '测试利率',
            close: '4.25',
            change1d: 0,
          },
        ],
      },
    });
  });
  const requests: Array<{ prompt: string; context: string }> = [];
  await page.route('**/api/v1/financial-ai/chat', (route) => {
    const data = route.request().postDataJSON();
    requests.push(data);
    const result =
      requests.length === 2
        ? JSON.stringify({
            report_meta: { headline: '利率观察' },
            summary: { china: 'A 股资料不足' },
          })
        : '模拟生成';
    const lines = [JSON.stringify({ type: 'delta', text: result })];
    if (requests.length !== 1) lines.push('{"type":"done"}');
    return route.fulfill({ contentType: 'application/x-ndjson', body: lines.join('\n') });
  });
  await page.goto('/#/login');
  await page.getByPlaceholder('请输入账号').fill('e2e_ceo');
  await page.getByPlaceholder('请输入密码').fill(process.env.E2E_CEO_PASSWORD!);
  await page.getByRole('button', { name: '登录', exact: true }).click();
  await expect(page).not.toHaveURL(/\/login(?:\?|$)/);
  await page.goto('/#/financial-ai/daily-review');
  const generate = page.getByRole('button', { name: '生成 AI 复盘' });
  await expect(generate).toBeDisabled();
  expect(reads).toBe(0);
  await page.getByRole('button', { name: '更新数据', exact: true }).click();
  await expect(generate).toBeEnabled();
  await expect(page.locator('.asset-grid')).toContainText('0.00bp');
  await expect(page.locator('.focus')).toContainText('A 股 · 读取失败');
  await page.getByLabel('本次研究重点').fill('利率变动');
  await generate.click();
  await expect(page.locator('.ai-card')).toContainText('连接提前结束');
  await expect(page.getByRole('button', { name: '保存研究记录' })).toHaveCount(0);
  await generate.click();
  await expect(page.locator('.review-report')).toContainText('利率观察');
  expect(requests[1].prompt).toContain('利率变动');
  expect(JSON.parse(requests[1].context).crossAssets[0].change1d).toBe(0);
  await page.getByRole('button', { name: '保存研究记录' }).click();
  await expect(page.locator('.records')).toContainText('已保存到本机');
  await page.reload();
  await page.locator('.records summary').first().click();
  await page.locator('.record summary').first().click();
  await expect(page.locator('.record pre')).toContainText('利率观察');
  await page.getByRole('button', { name: '标记已复核' }).click();
  await expect(page.locator('.record summary')).toContainText('已复核');
  expect(reads).toBe(1);
  await page.route('**/api/v1/financial-ai/global-stock/SHOP*', (route) =>
    route.fulfill({
      json: {
        symbol: 'SHOP',
        name: 'Test',
        price: 25,
        source: 'Example',
        sourceUrl: 'https://example.org/',
        chart: [{ time: '2026-12-18', open: 25, high: 26, low: 24, close: 25 }],
      },
    }),
  );
  await page.goto('/#/financial-ai/stock-analysis');
  await page.getByLabel('证券代码').fill('shop');
  await page.getByRole('button', { name: '查询个股' }).click();
  await expect(page.locator('.global-overview')).toContainText('25.00');
  await page.getByRole('button', { name: '执行深度分析' }).click();
  await expect(page.locator('.ai-panel')).toContainText('模拟生成');
  expect(JSON.parse(requests[2].context).code).toBe('SHOP');
  await page.getByLabel('证券代码').fill('MSFT');
  await expect(page.locator('.global-overview,.ai-panel')).toHaveCount(0);
  await expect(page.getByRole('button', { name: '问AI' })).toBeDisabled();
  const scopes: string[] = [];
  let fullResearch = 0;
  await page.route('**/api/v1/financial-ai/global-stock/600519*', (route) => {
    const scope = new URL(route.request().url()).searchParams.get('scope')!;
    scopes.push(scope);
    return route.fulfill({
      json: {
        symbol: '600519',
        market: 'A 股',
        currency: 'CNY',
        name: '测试股份',
        source: scope === 'chart' ? '测试K线' : '平台 A 股',
        price: scope === 'chart' ? 100 : '98.10',
        changePct: '0',
        chartKind: scope === 'chart' ? 'ohlc' : 'close',
        chart:
          scope === 'chart'
            ? [{ time: '2026-12-18', open: 98, high: 101, low: 97, close: 100 }]
            : [
                { time: '2026-12-17', close: '92' },
                { time: '2026-12-18', close: '98.1' },
              ],
      },
    });
  });
  await page.route('**/api/v1/research/a-share/stocks/600519/snapshot*', (route) => {
    fullResearch++;
    return route.fulfill({ json: { securityCode: '600519', modules: {}, completenessPct: '0' } });
  });
  await page.getByLabel('证券代码').fill('600519');
  await page.getByRole('button', { name: '查询个股' }).click();
  const board = page.locator('.global-overview');
  await expect(board.getByRole('img', { name: '收盘价走势' })).toBeVisible();
  await expect(board.locator('svg rect')).toHaveCount(0);
  await expect(board).toContainText('0.00%');
  expect(fullResearch).toBe(0);
  await board.getByRole('button', { name: '日K' }).click();
  await expect(board.locator('svg rect')).toHaveCount(2);
  await expect(board).toContainText('98.10');
  await board.getByRole('button', { name: '收盘走势' }).click();
  await expect(board.locator('svg rect')).toHaveCount(0);
  expect(scopes).toEqual(['snapshot', 'chart']);
  await page.getByRole('button', { name: '补充财报、研报与公告' }).click();
  await expect(page.getByText('数据完整度 0%')).toBeVisible();
  expect(fullResearch).toBe(1);
  await page.route('**/api/v1/financial-ai/news-radar*', (route) =>
    route.fulfill({
      json: {
        generatedAt: '2026-12-19T00:00:00Z',
        partialFailures: [],
        industries: [
          {
            key: 'macro',
            name: '财经',
            items: [
              {
                title: '行业动态',
                source: '参考',
                publishedAt: '2026-12-18T23:00:00Z',
                url: 'https://example.org/',
              },
            ],
          },
        ],
      },
    }),
  );
  await page.route('**/api/v1/me/research-watchlist', (route) =>
    route.fulfill({ json: { items: [{ code: '600000', name: '个股', group: '测试' }] } }),
  );
  await page.route('**/api/v1/research/a-share/stocks/600000/snapshot?scope=news', (route) =>
    route.fulfill({
      json: {
        modules: {
          announcements: { meta: { status: 'ready' }, data: [] },
          news: {
            meta: { status: 'ready' },
            data: [
              { title: '新产品发布', source: '测试来源', publishedAt: new Date().toISOString() },
            ],
          },
        },
      },
    }),
  );
  await page.goto('/#/financial-ai/news-radar');
  await page.getByRole('button', { name: '刷新全部' }).click();
  await expect(page.locator('.feed-row')).toContainText('行业动态');
  await expect(page.locator('.warning')).toContainText('Polymarket');
  await page.getByRole('button', { name: /公开新闻/ }).click();
  await expect(page.locator('.feed-row')).toContainText('新产品发布');
  await page.getByRole('button', { name: '提炼当前列表' }).click();
  await expect(page.locator('.ai-summary')).toContainText('模拟生成');
  await page.getByRole('button', { name: /事件概率/ }).click();
  await expect(page.locator('.ai-summary')).toHaveCount(0);
  expect(requests).toHaveLength(4);
  expect(errors).toEqual([]);
});
