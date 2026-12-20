import { expect, test } from '@playwright/test';

test('data audit reads persisted backend evidence, filters and reports read failure', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('/#/login');
  await page.getByPlaceholder('请输入账号').fill('e2e_ceo');
  await page.getByPlaceholder('请输入密码').fill(process.env.E2E_SHARED_PASSWORD!);
  await page.getByRole('button', { name: '登录', exact: true }).click();
  await expect(page).not.toHaveURL(/\/login(?:\?|$)/);
  await page.goto('/#/risk/data-audit');
  await expect(page.getByRole('heading', { name: '数据质量中心', exact: true })).toBeVisible();
  await expect(page.locator('.audit-key').first()).toBeVisible({ timeout: 90000 });
  await page.getByPlaceholder('搜索数据集、模块或问题').fill('全库表登记');
  await expect(page.getByText('database.inventory', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: '查看证据', exact: true }).click();
  await expect(page.locator('.audit-evidence')).toContainText('tableCount');
  await page.getByText('原始证据', { exact: true }).click();
  await expect(page.locator('.audit-evidence pre')).toBeVisible();
  await page.getByRole('button', { name: 'Close', exact: true }).click();
  await expect(page.getByRole('dialog')).toBeHidden();
  await page.screenshot({ path: test.info().outputPath('data-audit-desktop.png') });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator('.ant-drawer-open')).toHaveCount(0);
  await expect(page.locator('.ant-drawer-mask')).toBeHidden();
  await expect(page.getByRole('button', { name: '刷新结果' })).toBeVisible();
  await expect(page.getByText('检查项与证据', { exact: true })).toBeVisible();
  for (const stat of await page.locator('.audit-stat').all())
    await expect(stat).toBeInViewport({ ratio: 0.95 });
  await expect(page.getByText('全库表登记', { exact: true })).toBeInViewport();
  await expect(page.getByRole('button', { name: '查看证据' })).toBeInViewport({ ratio: 1 });
  await page.screenshot({ path: test.info().outputPath('data-audit-mobile.png') });
  await page.route('**/api/v1/risk/data-audit', (route) =>
    route.fulfill({ status: 503, body: '{}' }),
  );
  await page.getByRole('button', { name: '刷新结果' }).click();
  await expect(
    page.getByText('无法读取审计结果，请检查平台 API；不能据此判断数据正常。'),
  ).toBeVisible();
  expect(errors).toEqual([]);
});

test('shared source drilldown, comparison and favorite retain both series', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const checkedAt = '2026-12-13T04:00:00Z';
  const series = ['宏观利率', '数字资产价格'].map((name, i) => ({
    id: 'fixture' + i,
    name,
    unit: i ? 'USD' : '%',
    group: i ? 'crypto' : 'macro',
    source: '本地样本',
    frequency: 'daily',
    asOf: '2026-12-11',
    observations: [
      { date: '2026-12-10', value: 100 + i },
      { date: '2026-12-11', value: 102 + i },
    ],
    coverage: {
      firstDate: '2026-12-10',
      explicitNullDates: [],
      missingDates: [],
      invalidDates: [],
      duplicateDates: 0,
      longGapCandidates: [],
    },
  }));
  const checks = series.map((s) => ({
    key: s.id,
    name: s.name,
    group: '研究文件库',
    status: 'warning',
    checkedAt,
    message: '等待报价',
    triage: 'watch',
    dataPriority: 'P1',
    evidence: {
      issueKey: 'source',
      issueName: '同源报价',
      chartId: s.id,
      sourceDate: s.asOf,
      source: 'FRED',
      sourceSeriesId: 'DCPN3M',
      frequency: 'monthly',
      comparisonThrough: { europeInflation: '2026-11-01' },
      expectedDate: '2026-10-29',
      trackedSince: checkedAt,
      retrievedAt: checkedAt,
      publishedAt: null,
      versionCount: 1,
      revisedPeriods: 0,
      collectionTask: '研究扩展采集',
      collector: 'refresh-research-extensions',
      collectionJob: 'liquidity_us_nonfinancial_cp_3m',
      dashboardBuild: 'build-macro-dashboard',
      boards: ['macro', 'crypto', 'unknown'],
    },
  }));
  const history = {
    key: 'fixtureHistory',
    dataPriority: 'P2',
    name: '企业持仓历史',
    group: '研究文件库',
    status: 'info',
    checkedAt,
    message: '按披露更新',
    evidence: {
      source: 'CoinGecko',
      boards: ['crypto'],
      collectionTask: '企业持仓历史回补',
      importer: 'crypto_treasuries.backfill_btc_treasury_history',
    },
  };
  await page.route('**/api/v1/risk/data-audit', (route) =>
    route.fulfill({
      json: {
        checkedAt,
        summary: { warning: 2, info: 1 },
        issueCount: 1,
        checks: [...checks, history],
        alerts: [],
      },
    }),
  );
  await page.route('**/api/v1/research/chart-catalog', (route) => route.fulfill({ json: series }));
  await page.route('**/api/v1/research/chart-series/*', (route) =>
    route.fulfill({ json: series.find((s) => route.request().url().endsWith(s.id)) }),
  );
  let cards: unknown[] = [];
  await page.route('**/api/v1/me/workspace/cards', (route) => {
    if (route.request().method() === 'PUT') cards = route.request().postDataJSON().cards;
    return route.fulfill({ json: { items: cards, rowVersion: cards.length } });
  });
  await page.goto('/#/login');
  await page.getByPlaceholder('请输入账号').fill('e2e_ceo');
  await page.getByPlaceholder('请输入密码').fill(process.env.E2E_SHARED_PASSWORD!);
  await page.getByRole('button', { name: '登录', exact: true }).click();
  await expect(page).not.toHaveURL(/\/login(?:\?|$)/);
  await page.goto('/#/risk/data-audit');
  await expect(page.getByText('同源报价', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: /暂时观察\s*1/ }).click();
  await expect(page.getByRole('button', { name: '查看 2 项' })).toBeVisible();
  await page.getByLabel('数据优先级').selectOption('P2');
  await expect(page.getByText('同源报价', { exact: true })).toBeHidden();
  await page.getByLabel('数据优先级').selectOption('');
  await page.getByRole('button', { name: '全部检查' }).click();
  await page.getByRole('button', { name: '逐项查看' }).click();
  await expect(page.getByRole('button', { name: '查看证据' })).toHaveCount(3);
  await page.getByRole('button', { name: '合并同源问题' }).click();
  const search = page.getByPlaceholder('搜索数据集、模块或问题');
  await search.fill('数字资产价格');
  await expect(page.getByText('fixture1', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: /^图\s*表$/ }).click();
  const directChart = page.getByRole('dialog').filter({ hasText: '指标详情' });
  await expect(directChart.locator('footer')).toContainText('数字资产价格');
  await directChart.getByRole('button', { name: 'Close', exact: true }).click();
  await expect(directChart).toBeHidden();
  await page.getByLabel('数据优先级').selectOption('P2');
  await expect(page.getByRole('button', { name: /暂时观察\s*0/ })).toBeVisible();
  await expect(page.getByText('没有符合筛选条件的检查项')).toBeVisible();
  await page.getByRole('button', { name: '清空筛选' }).click();
  await expect(search).toHaveValue('');
  await expect(page.getByLabel('数据优先级')).toHaveValue('');
  await expect(page.getByText('同源报价', { exact: true })).toBeVisible();
  await search.fill('backfill_btc_treasury_history');
  await page.getByRole('button', { name: '查看证据', exact: true }).click();
  const imported = page.locator('.audit-evidence .lineage');
  await expect(imported).toContainText('企业持仓历史回补');
  await expect(imported).not.toContainText('采集任务');
  await expect(imported.getByRole('link', { name: '加密' })).toBeVisible();
  await page.getByRole('button', { name: 'Close', exact: true }).click();
  await expect(page.getByRole('dialog')).toBeHidden();
  await search.fill('liquidity_us_nonfinancial_cp_3m');
  await page.getByRole('button', { name: '查看 2 项' }).click();
  const lineage = page.locator('.audit-evidence .lineage:not(.version-history)');
  await expect(page.locator('.audit-evidence .version-history')).toContainText('未提供');
  await expect(page.locator('.audit-evidence')).toContainText('共同对比截至 2026-11');
  await expect(page.locator('.audit-evidence')).toContainText('时效检查下限 2026-10-29');
  await expect(lineage).toContainText('DCPN3M');
  await expect(lineage).toContainText('研究扩展采集');
  await expect(lineage).toContainText('采集任务');
  await expect(lineage).not.toContainText('build-macro-dashboard');
  await expect(page.locator('.audit-evidence pre')).toContainText('build-macro-dashboard');
  await expect(lineage.getByRole('link')).toHaveCount(2);
  await expect(lineage.getByRole('link', { name: '宏观' })).toHaveAttribute(
    'href',
    /\/hedge-board\/macro$/,
  );
  await page.screenshot({ path: test.info().outputPath('data-audit-lineage.png') });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await lineage.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.getByRole('button', { name: '查看图表与对比' }).click();
  const modal = page.getByRole('dialog').filter({ hasText: '指标详情' });
  await expect(modal).toContainText('最新观测 2026-12-11');
  await modal.locator('.ant-select-selector').first().click();
  await page.locator('.ant-select-item-option').filter({ hasText: '数字资产价格' }).click();
  await expect(modal.locator('footer')).toContainText('数字资产价格');
  await expect(
    page.locator('.ant-select-item-option').filter({ hasText: '数字资产价格' }),
  ).toBeHidden();
  await page.screenshot({ path: test.info().outputPath('data-audit-comparison.png') });
  await modal.getByRole('button', { name: '收藏到首页' }).click();
  await expect(modal.getByRole('button', { name: '已在首页' })).toBeVisible();
  expect(cards).toEqual([
    expect.objectContaining({ seriesA: 'fixture0', seriesB: 'fixture1', type: 'chart' }),
  ]);
  await page.goto('/#/home/index');
  await page.reload();
  await expect(page.locator('.workspace')).toContainText('宏观利率 / 数字资产价格');
  await expect(page.locator('.workspace footer')).toContainText('最新观测 2026-12-11');
  expect(errors).toEqual([]);
});

test('audit pagination retains page size and an open check follows its own refreshed evidence', async ({
  page,
}) => {
  const checkedAt = '2026-12-13T04:00:00Z';
  const checks = Array.from({ length: 42 }, (_, i) => ({
    key:
      i >= 40
        ? 'artifact.crypto.btc_treasury_coinstats_sample' + (i === 41 ? '_cost' : '')
        : 'check.' + i,
    name: i >= 40 ? '同一公司' : '报价复核 ' + i,
    group: '宏观',
    status: 'healthy',
    checkedAt,
    message: '初次核对',
    evidence: { rows: i, frequency: i >= 40 ? 'collected_disclosure_snapshot' : 'daily' },
  }));
  const report = {
    checkedAt,
    checks,
    summary: { healthy: checks.length },
    issueCount: 0,
    alerts: [],
  };
  await page.route('**/api/v1/risk/data-audit', (route) => route.fulfill({ json: report }));
  await page.goto('/#/login');
  await page.getByPlaceholder('请输入账号').fill('e2e_ceo');
  await page.getByPlaceholder('请输入密码').fill(process.env.E2E_SHARED_PASSWORD!);
  await page.getByRole('button', { name: '登录', exact: true }).click();
  await expect(page).not.toHaveURL(/\/login(?:\?|$)/);
  await page.goto('/#/risk/data-audit');
  const panel = page.locator('.audit-panel').first();
  const details = panel.getByRole('button', { name: '查看证据' });
  await expect(details).toHaveCount(15);
  await panel.locator('.ant-pagination-options-size-changer .ant-select-selector').click();
  await panel.locator('.ant-select-item-option').filter({ hasText: /^20\D/ }).click();
  await expect(details).toHaveCount(20);
  await panel.locator('.ant-pagination-item-2').click();
  await expect(panel.getByText('check.20', { exact: true })).toBeVisible();
  await panel.getByPlaceholder('搜索数据集、模块或问题').fill('报价复核');
  await expect(panel.getByText('check.0', { exact: true })).toBeVisible();
  await expect(details).toHaveCount(20);

  // Let a pending refresh complete after the evidence dialog is opened.
  let release!: () => void;
  const ready = new Promise<void>((resolve) => (release = resolve));
  await page.route('**/api/v1/risk/data-audit', async (route) => {
    await ready;
    await route.fulfill({
      json: {
        ...report,
        checks: [...checks.slice(1), { ...checks[0], message: '原检查项已更新' }],
      },
    });
  });
  await page.getByRole('button', { name: '刷新结果' }).click();
  await details.first().click();
  const evidence = page.locator('.audit-evidence');
  await expect(evidence).toContainText('初次核对');
  release();
  await expect(evidence).toContainText('原检查项已更新');
  await expect(evidence).toContainText('报价复核 0');
  await page.getByRole('button', { name: 'Close', exact: true }).click();
  await panel.getByPlaceholder('搜索数据集、模块或问题').fill('同一公司');
  await expect(panel.getByText('同一公司 · BTC 持仓量', { exact: true })).toBeVisible();
  await expect(panel.getByText('同一公司 · BTC 平均成本', { exact: true })).toBeVisible();
  await panel.getByPlaceholder('搜索数据集、模块或问题').fill('平均成本');
  await expect(details).toHaveCount(1);
  await details.click();
  await expect(evidence).toContainText('同一公司 · BTC 平均成本');
  await expect(evidence).toContainText('历史记录 41 条');
});
