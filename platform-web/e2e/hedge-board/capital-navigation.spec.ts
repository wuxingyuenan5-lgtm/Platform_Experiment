import { expect, test } from '@playwright/test';

test('capital categories keep real research and consolidate related indicators', async ({
  page,
}, testInfo) => {
  await page.route('**/*', (route) =>
    ['127.0.0.1', 'localhost'].includes(new URL(route.request().url()).hostname)
      ? route.continue()
      : route.abort(),
  );
  await page.route('**/api/v1/research/a-share/capital', (route) =>
    route.fulfill({
      json: {
        asOf: '2026-11-09',
        sources: {
          issuance: { status: 'ready', rows: [] },
          buybacks: { status: 'ready', rows: [] },
          holders: { status: 'ready', rows: [] },
          unlocks: { status: 'ready', rows: [] },
        },
        macro: {},
        moneyCreditGap: [],
        unlockWeeks: [{ date: '2026-11-09', value: '80' }],
        etf: { rows: [] },
        handbook: {
          source: '隔离验收数据',
          fetchedAt: '2026-11-09T00:00:00Z',
          institutions: [
            { date: '2026-03-31', fund: '1000', insurance: '500', broker: '200' },
            { date: '2026-06-30', fund: '1234', insurance: '567', qfii: '120' },
            { date: '2026-09-30', fund: '1500', insurance: '450', broker: '270' },
          ],
          issues: [{ date: '2026-09-01', stock: '100', mixed: '200' }],
          bank: [
            {
              date: '2026-09-30',
              assets: '30.5',
              investmentAssets: '32',
              equityPct: '3.5',
              bonds: '20',
              nonstandard: '2',
              equity: '1.12',
            },
          ],
          residents: [
            { date: '2025-01-31', personal: '100' },
            { date: '2025-02-28', personal: '120' },
          ],
        },
      },
    }),
  );
  await page.goto('/#/hedge-board/a-share?view=capital&section=overview&capitalMode=demo');
  await page.getByPlaceholder('请输入账号').fill('e2e_ceo');
  await page.getByPlaceholder('请输入密码').fill(process.env.E2E_CEO_PASSWORD!);
  await page.getByRole('button', { name: '登录', exact: true }).click();
  const panel = page.getByRole('region', { name: 'A股资金面', exact: true });
  const mode = panel.getByRole('navigation', { name: '资金面数据模式' });
  const change = panel.getByRole('group', { name: '机构持股市值变动', exact: true });
  await expect(change.getByRole('heading')).toHaveCount(1);
  await expect(
    change.locator('header').getByRole('button', { name: '机构持股市值变动' }),
  ).toHaveAttribute('aria-pressed', 'true');
  for (const color of ['#174e76', '#ce9a42']) {
    await expect(change.locator(`.plot svg path[fill="${color}"]`).first()).toBeVisible();
  }
  await change.getByRole('button', { name: '查看数据', exact: true }).click();
  await expect(change.locator('tbody tr')).toHaveCount(1);
  await expect(change.locator('tbody tr')).toContainText('2026-09-30');
  await expect(change.getByRole('cell', { name: '500', exact: true })).toBeVisible();
  await expect(change.getByRole('cell', { name: '-50', exact: true })).toBeVisible();
  await panel.getByLabel('机构角色', { exact: true }).selectOption('broker');
  await expect(change.getByRole('cell', { name: '70', exact: true })).toBeVisible();
  await panel.getByLabel('机构角色', { exact: true }).selectOption('main');
  await panel.getByRole('button', { name: '主要机构披露持股市值', exact: true }).click();
  const institutionValue = panel.getByRole('group', { name: '主要机构披露持股市值', exact: true });
  await expect(institutionValue.getByRole('heading')).toHaveCount(1);
  for (const color of ['#174e76', '#ce9a42']) {
    await expect(institutionValue.locator(`.plot svg path[fill="${color}"]`).first()).toBeVisible();
  }
  await expect(mode).toHaveCount(0);
  await expect(panel.getByRole('heading', { name: '融资余额月变化', exact: true })).toHaveCount(0);
  await expect(panel.locator('.handbook-demo')).toHaveCount(0);
  const demo = panel.getByRole('group', { name: '资金流入流出与供需差额 · Demo', exact: true });
  await expect(demo).toHaveCount(0);
  await panel.getByRole('button', { name: 'ETF跟踪', exact: true }).click();
  await expect(mode).toHaveCount(0);
  await expect(panel.locator('.handbook-demo')).toHaveCount(0);
  const etfTabs = panel.getByRole('navigation', { name: 'ETF研究分类' });
  await expect(etfTabs.getByRole('button')).toHaveText(['ETF总览', '盘中监测', '主题ETF']);
  for (const name of ['ETF总览', '盘中监测', '主题ETF']) {
    await etfTabs.getByRole('button', { name, exact: true }).click();
    await expect(panel.getByRole('region', { name: 'ETF跟踪', exact: true })).toBeVisible();
    await expect(mode).toHaveCount(0);
    await expect(panel.locator('.handbook-demo')).toHaveCount(0);
  }
  await panel.getByRole('button', { name: '两融', exact: true }).click();
  await expect(panel.getByRole('region', { name: '两融变化', exact: true })).toBeVisible();
  await expect(mode).toHaveCount(0);
  await expect(panel.locator('.handbook-demo')).toHaveCount(0);
  await panel.getByRole('button', { name: '公募', exact: true }).click();
  await expect(panel.getByRole('navigation', { name: '公募研究分类' })).toHaveCount(0);
  await expect(panel.getByRole('region', { name: '公募规模与发行' })).toBeVisible();
  await expect(panel.locator('.handbook-demo, .metric-strip')).toHaveCount(0);
  await panel.getByRole('button', { name: '其他资金', exact: true }).click();
  const categoryNav = panel.getByRole('navigation', { name: '其他资金分类' });
  await expect(categoryNav.getByRole('button')).toHaveText([
    '外资',
    '险资',
    '养老资金',
    '居民资金',
    '私募',
    '产业资本',
    '融资需求',
    '银行理财',
  ]);
  const expectedHeadings = {
    外资: '境外持有境内人民币股票市值',
    险资: '人身险公司资金配置比例',
    养老资金: '全国社保基金资产规模',
    居民资金: '上交所个人A股新开户',
    私募: '私募证券基金存续规模',
    产业资本: '回购与股东增减持',
    融资需求: '股票发行规模 · 月度',
    银行理财: '理财权益配置比例',
  };
  for (const [category, title] of Object.entries(expectedHeadings)) {
    await categoryNav.getByRole('button', { name: category, exact: true }).click();
    await expect(panel.getByRole('heading', { name: title, exact: true })).toBeVisible();
    await expect(panel.locator('.handbook-demo, .metric-strip')).toHaveCount(0);
    if (category === '外资') {
      await panel.getByRole('button', { name: 'QFII披露持股', exact: true }).click();
      const qfii = panel.getByRole('group', { name: '外资 · QFII披露持股市值', exact: true });
      await expect(qfii.getByRole('heading')).toBeVisible();
      await qfii.getByRole('button', { name: '查看数据', exact: true }).click();
      await expect(qfii.getByRole('cell', { name: '120', exact: true })).toBeVisible();
      await expect(panel.getByRole('heading', { name: title, exact: true })).toHaveCount(0);
    }
    if (category === '险资') {
      await panel.getByLabel('险资机构类型').selectOption('property');
      await panel.getByRole('button', { name: '配置余额', exact: true }).click();
      await expect(
        panel.getByRole('heading', { name: '财产险公司资金配置账面余额' }),
      ).toBeVisible();
      await panel.getByRole('button', { name: '保费收入', exact: true }).click();
      await expect(panel.getByLabel('险资机构类型')).toHaveCount(0);
    }
    if (category === '养老资金') {
      await panel.getByRole('button', { name: '企业年金', exact: true }).click();
      await panel.getByRole('button', { name: '收益率', exact: true }).click();
      await expect(panel.getByRole('heading', { name: '企业年金投资收益率' })).toBeVisible();
      await panel.getByRole('button', { name: '职业年金', exact: true }).click();
      await expect(panel.getByRole('heading', { name: '全国职业年金投资运营规模' })).toBeVisible();
      await expect(panel.getByRole('group', { name: '养老资金指标' })).toHaveCount(0);
    }
    if (category === '私募') {
      await panel.getByRole('button', { name: '基金数量', exact: true }).click();
      await expect(panel.getByRole('heading', { name: '私募证券基金数量' })).toBeVisible();
    }
    if (category === '融资需求') {
      await panel.getByRole('button', { name: '增发与分红实施', exact: true }).click();
      await expect(
        panel.getByRole('heading', { name: 'A股增发与现金分红实施 · 月度' }),
      ).toBeVisible();
      const unlock = panel.getByRole('region', { name: '解禁日历', exact: true });
      await unlock.getByRole('button', { name: '周汇总', exact: true }).click();
      await unlock.getByRole('button', { name: '查看数据', exact: true }).click();
      await expect(unlock.getByRole('cell', { name: '80', exact: true })).toBeVisible();
      await unlock.getByRole('button', { name: '日历', exact: true }).click();
      await expect(unlock.getByLabel('解禁窗口')).toBeVisible();
    }
    if (category === '银行理财') {
      const chart = panel.getByRole('group', { name: '理财权益配置比例', exact: true });
      await expect(chart.getByLabel('银行理财规模摘要')).toContainText('30.5');
    }
  }
  await panel.getByRole('button', { name: '总览', exact: true }).click();
  await expect(mode).toHaveCount(0);
  await expect(demo).toHaveCount(0);
  await page.setViewportSize({ width: 390, height: 844 });
  const mobileMask = page.locator('.ant-drawer-mask');
  if (await mobileMask.isVisible()) {
    await mobileMask.click({ position: { x: 380, y: 800 } });
    await expect(mobileMask).toBeHidden();
  }
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
  ).toBeTruthy();
  await page.screenshot({ path: testInfo.outputPath('capital-overview-mobile.png') });
});

test('capital summary and ETF controls share the workspace header while intraday provenance stays in the chart', async ({
  page,
}, testInfo) => {
  await page.setViewportSize({ width: 1920, height: 1100 });
  await page.route('**/*', (route) => {
    const url = new URL(route.request().url());
    return ['127.0.0.1', 'localhost'].includes(url.hostname) ? route.continue() : route.abort();
  });
  await page.route('**/api/v1/research/a-share/capital', (route) =>
    route.fulfill({
      json: {
        asOf: '2026-11-08',
        sources: {
          issuance: { status: 'ready', rows: [{ date: '2026-10-01', total: '1442.84' }] },
        },
        macro: {
          cn_margin_financing_balance: {
            latestValue: '22785.14',
            observationDate: '2026-11-05',
            status: 'ready',
          },
          cn_dr007: { latestValue: '1.36', observationDate: '2026-11-02', status: 'stale' },
        },
        etf: { status: 'ready', rows: [{ date: '2026-11-06', value: '47.99' }] },
        broadEtf: {
          status: 'ready',
          date: '2026-11-06',
          basketCount: 220,
          coveredCount: 220,
          flow1Yi: '57.51',
          flow5Yi: '2028.28',
        },
        comparisons: { marginChange5d: '-781.94', etfFlow5d: '1849.52', rateSpreadBp: null },
      },
    }),
  );
  await page.goto('/#/hedge-board/a-share?view=capital&section=etf');
  await page.getByPlaceholder('请输入账号').fill('e2e_ceo');
  await page.getByPlaceholder('请输入密码').fill(process.env.E2E_CEO_PASSWORD!);
  await page.getByRole('button', { name: '登录', exact: true }).click();
  const metrics = page.locator('.capital-panel > .metric-strip');
  await expect(metrics.locator('article')).toHaveCount(4);
  await expect(metrics.locator('article').nth(1)).toContainText('宽基ETF（220只）');
  await expect(metrics.locator('article').nth(1)).toContainText('57.51');
  await expect(metrics.locator('article').nth(1)).toContainText('2,028.28');
  await expect(metrics).not.toContainText('1,849.52');
  const primary = page.getByRole('navigation', { name: '资金面分类' });
  const secondary = page.getByRole('navigation', { name: 'ETF研究分类' });
  await expect(secondary.getByRole('button')).toHaveText(['ETF总览', '盘中监测', '主题ETF']);
  const broadFlow = page.getByRole('region', { name: '宽基ETF资金图表与数据表' });
  await expect(broadFlow.getByRole('heading')).toHaveText('宽基ETF日度净流入与累计净流入');
  await expect(broadFlow.getByRole('button', { name: '1年', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  const navBoxes = await Promise.all([primary.boundingBox(), secondary.boundingBox()]);
  expect(Math.abs(navBoxes[0]!.y - navBoxes[1]!.y)).toBeLessThan(3);
  expect((await metrics.boundingBox())!.y).toBeLessThan(navBoxes[0]!.y);
  await expect(page.getByRole('heading', { name: 'ETF跟踪', exact: true })).toHaveCount(0);
  for (const card of await metrics.locator('article').all()) {
    const note = card.locator('.metric-comparison');
    if (await note.count()) {
      const value = await card.locator('strong').boundingBox();
      const comparison = await note.boundingBox();
      expect(comparison!.x).toBeGreaterThanOrEqual(value!.x + value!.width - 1);
      expect(comparison!.y).toBeLessThan(value!.y + value!.height);
    }
  }
  await secondary.getByRole('button', { name: '盘中监测', exact: true }).click();
  const intraday = page.getByRole('region', { name: '盘中ETF监测' });
  const source = intraday.locator('.intraday-primary-chart .intraday-provenance');
  await expect(source).toContainText('分时截至');
  await expect(intraday.locator('.observation-provenance')).toHaveCount(0);
  await expect(intraday.locator('#chart svg')).toHaveCount(1);
  await primary.getByRole('button', { name: '两融变化', exact: true }).click();
  await expect(secondary).toHaveCount(0);
  await expect(metrics.locator('article')).toHaveCount(4);
  await primary.getByRole('button', { name: 'ETF跟踪', exact: true }).click();
  await expect(secondary.getByRole('button', { name: '盘中监测', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await secondary.getByRole('button', { name: '主题ETF', exact: true }).click();
  await expect(page.getByText('单只ETF完整分析', { exact: true })).toBeVisible();
  await secondary.getByRole('button', { name: '盘中监测', exact: true }).click();
  await page.getByRole('button', { name: '刷新当前页', exact: true }).click();
  await expect(source).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath('capital-desktop.png') });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(source).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1),
  ).toBeTruthy();
  await page.screenshot({ path: testInfo.outputPath('capital-mobile.png') });
});

test('public funds switch independent statistics and open archive details only on demand', async ({
  page,
}) => {
  await page.route('**/*', (route) =>
    ['127.0.0.1', 'localhost'].includes(new URL(route.request().url()).hostname)
      ? route.continue()
      : route.abort(),
  );
  await page.route('**/api/v1/research/a-share/capital', (route) =>
    route.fulfill({
      json: {
        asOf: '2026-11-09',
        sources: { issuance: { status: 'ready', rows: [] } },
        macro: {},
        moneyCreditGap: [],
        unlockWeeks: [],
        etf: { rows: [] },
        institutions: {
          public: {
            provider: '隔离统计',
            status: 'ready',
            rows: [
              {
                date: '2026-08-31',
                basis: 'all',
                stockAssets: '30000',
                mixedAssets: '40000',
                bondAssets: '90000',
                moneyAssets: '100000',
                stockShares: '21000',
                mixedShares: '32000',
              },
              {
                date: '2026-08-31',
                basis: 'open',
                stockAssets: '29000',
                mixedAssets: '39500',
                stockShares: '20000',
                mixedShares: '31500',
              },
              {
                date: '2026-09-30',
                basis: 'all',
                stockAssets: '31000',
                mixedAssets: '42000',
                bondAssets: '95000',
                moneyAssets: '110000',
                stockShares: '22000',
                mixedShares: '33000',
              },
            ],
          },
        },
        handbook: {
          holdings: [{ date: '2026-09-30', name: '电子', code: 'B_009001006006', fund: '12.3' }],
          issues: [
            { date: '2026-09-01', stock: '100', mixed: '200', stockCount: 10, mixedCount: 20 },
          ],
        },
      },
    }),
  );
  await page.route('**/api/v1/research/a-share/mutual-funds?*', (route) =>
    route.fulfill({ json: fundFixture() }),
  );
  await page.route('**/api/v1/research/a-share/mutual-funds', (route) =>
    route.fulfill({ json: fundFixture() }),
  );
  await page.route('**/api/v1/research/a-share/mutual-funds/000001', (route) =>
    route.fulfill({
      json: {
        fund: { code: '000001', name: '查询基金01', type: '股票型', classes: [] },
        status: 'ready',
        attemptedAt: '2026-11-09T00:00:00Z',
        sources: {},
        data: {},
      },
    }),
  );
  function fundFixture() {
    return {
      date: '2026-09-30',
      expectedPeriod: '2026-09-30',
      dates: ['2026-09-30'],
      status: 'ready',
      history: [],
      stocks: Array.from({ length: 25 }, (_, i) => ({
        code: String(i),
        name: '股票' + String(i + 1).padStart(2, '0'),
        market: 'CN',
        valueYuan: '100000000',
        shares: '1000',
      })),
      funds: Array.from({ length: 25 }, (_, i) => ({
        code: String(i + 1).padStart(6, '0'),
        name: '查询基金' + String(i + 1).padStart(2, '0'),
        type: '股票型',
        classes: [],
        date: '2026-09-30',
      })),
    };
  }
  await page.goto('/#/hedge-board/a-share?view=capital&section=funds&capitalMode=demo');
  await page.getByPlaceholder('请输入账号').fill('e2e_ceo');
  await page.getByPlaceholder('请输入密码').fill(process.env.E2E_CEO_PASSWORD!);
  await page.getByRole('button', { name: '登录', exact: true }).click();
  const panel = page.getByRole('region', { name: 'A股资金面', exact: true });
  const scale = panel.getByRole('region', { name: '公募规模与发行' });
  const metrics = scale.getByRole('group', { name: '公募规模与发行指标' });
  await expect(scale.getByRole('heading', { name: '公募基金资产净值', exact: true })).toBeVisible();
  await expect(panel.locator('.handbook-demo')).toHaveCount(0);
  await expect(panel.getByRole('region', { name: '公募持仓跟踪' })).toBeVisible();
  await expect(scale.locator('.financing-chart')).toHaveCount(1);
  await metrics.getByRole('button', { name: '份额月变化', exact: true }).click();
  await scale.getByRole('button', { name: '查看数据', exact: true }).click();
  await expect(scale.locator('tbody tr').first()).toContainText('1,000');
  await scale.getByLabel('统计口径').selectOption('open');
  await expect(scale.locator('tbody tr')).toHaveCount(1);
  await expect(scale.locator('tbody tr').first().locator('td')).toHaveText(['—', '—']);
  await metrics.getByRole('button', { name: '新发份额', exact: true }).click();
  await expect(scale.getByLabel('统计口径')).toHaveCount(0);
  await expect(scale.locator('tbody tr').first()).toContainText('200');
  await metrics.getByRole('button', { name: '资产净值', exact: true }).click();
  await expect(scale.getByLabel('统计口径')).toHaveValue('open');
  await expect(scale.locator('tbody tr')).toHaveCount(1);
  await expect(scale.locator('tbody tr').first()).toContainText('29,000');

  const holding = panel.getByRole('region', { name: '公募规模与持股' });
  await expect(
    holding.getByRole('heading', { name: '基金 · 行业持股比例', exact: true }),
  ).toBeVisible();
  await holding.getByRole('button', { name: '行业历史', exact: true }).click();
  await expect(
    holding.getByRole('heading', { name: '电子 · 基金持股比例历史', exact: true }),
  ).toBeVisible();

  const archive = panel.getByRole('navigation', { name: '公募档案视图' });
  await archive.getByRole('button', { name: '行业配置', exact: true }).click();
  await expect(panel.getByRole('heading', { name: '基金组合行业配置', exact: true })).toBeVisible();
  await archive.getByRole('button', { name: '重仓股', exact: true }).click();
  const stocks = panel.getByRole('region', { name: '公募重仓股排行', exact: true });
  await expect(stocks.locator('tbody tr')).toHaveCount(20);
  await panel.getByPlaceholder('名称 / 代码', { exact: true }).fill('股票01');
  await expect(stocks.locator('tbody tr')).toHaveCount(1);
  await panel.getByPlaceholder('名称 / 代码', { exact: true }).clear();
  await expect(stocks.locator('tbody tr')).toHaveCount(20);
  await archive.getByRole('button', { name: '基金查询', exact: true }).click();
  const list = panel.getByRole('region', { name: '基金列表', exact: true });
  await expect(list).toHaveCount(0);
  const search = panel.getByPlaceholder('基金、代码、现任经理');
  await search.fill('查询基金01');
  await expect(list.locator('tbody tr')).toHaveCount(1);
  await list.getByRole('button', { name: /查询基金01/ }).click();
  await expect(panel.getByRole('region', { name: '单基金历史', exact: true })).toContainText(
    '查询基金01',
  );
  await search.clear();
  await expect(list).toHaveCount(0);
  await expect(panel.getByRole('region', { name: '单基金历史', exact: true })).toHaveCount(0);
});
