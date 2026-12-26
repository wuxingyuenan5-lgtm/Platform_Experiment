import { expect, test, type Page } from '@playwright/test';

// Synthetic account facts exercise the real Vue page. No account or venue writes occur.
const now = new Date().toISOString();
const instance = 'strategy_cross_venue_spread_instance_default';
const accountIds = ['bybit-live-main', 'mt5-live-main'];

function snapshot(accountId: string) {
  const bybit = accountId === accountIds[0];
  return {
    strategyInstanceId: instance,
    accountId,
    accountCode: bybit ? 'BYBIT-LIVE-001' : 'MT5-LIVE-001',
    capability: 'trade_and_read',
    snapshotScope: 'strategy',
    dataQualityState: 'complete',
    syncStatus: 'ready',
    isStale: false,
    asOf: now,
    lastSuccessfulSyncAt: now,
    financialSyncStatus: 'ready',
    balance: { currency: 'USD', equity: bybit ? '1234.56' : '678.90' },
    accountRisk: {
      currency: 'USD',
      assetScope: bybit ? 'unified_trading' : 'trading',
      totalAssets: bybit ? '2345.67' : null,
      freeMargin: '500',
      assetBreakdown: [],
    },
    positions: [
      {
        accountId,
        instrumentId: bybit ? 'instrument_xau_usdt_perp' : 'instrument_xau_usd',
        symbol: bybit ? 'XAUTUSDT' : 'XAUUSD.S',
        category: bybit ? 'linear' : 'mt5',
        instrumentType: bybit ? 'crypto_perp' : 'mt5_contract',
        netQuantity: bybit ? '1' : '-0.01',
        positionValue: '3000',
        positionValueCurrency: bybit ? 'USDT' : 'USD',
        currentPrice: '3000',
      },
    ],
    orders: [],
    fills: [],
    finance: null,
    coinBalances: [],
    economicEvents: [],
    dailyPnl: [
      {
        date: '2026-09-18',
        currency: 'USD',
        pnl: bybit ? '10' : '20',
        equityOpen: '100',
        equityClose: bybit ? '110' : '120',
        returnRate: bybit ? '10' : '20',
        quality: 'estimated',
      },
    ],
    equityHistory: [
      {
        asOf: now,
        equity: bybit ? '1234.56' : '678.90',
        totalAssets: bybit ? '2345.67' : null,
        equityDrawdown: '0',
        totalAssetsDrawdown: '0',
      },
    ],
  };
}

async function fixture(page: Page, canBind = false) {
  const state = {
    failBindings: false,
    failAccount: '',
    noBindings: false,
    reads: [] as string[],
    secondBeta: true,
    cancelled: false,
    submissions: 0,
  };
  await page.route('**/*', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (!['127.0.0.1', 'localhost'].includes(url.hostname)) return route.abort();
    if (!url.pathname.startsWith('/api/')) return route.continue();
    const json = (data: unknown, status = 200) =>
      route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(data) });
    if (
      canBind &&
      request.method() === 'POST' &&
      url.pathname.endsWith('/strategy_bottom_fishing_instance_default/accounts')
    ) {
      state.submissions++;
      expect(request.postDataJSON()).toEqual({ name: '趋势二号' });
      expect(request.headers()['x-csrf-token']).toBe('fixture-only');
      if (state.cancelled) return json({ detail: '本次绑定已取消或超时' }, 409);
      state.secondBeta = true;
      return json({
        accountId: accountIds[1],
        accountCode: 'Bybit · 趋势二号',
        capability: 'read_only',
        role: 'monitor',
        status: 'active',
      });
    }
    // Any unexpected mutation is a test failure, never forwarded to a service.
    expect(request.method()).toBe('GET');
    state.reads.push(url.pathname + url.search);
    if (url.pathname.endsWith('/auth/me'))
      return json({
        user: {
          userId: 'fixture-reader',
          username: 'fixture',
          realName: '验收只读用户',
          role: 'ceo',
          status: 'active',
          registeredAt: now,
          rowVersion: 1,
        },
        permissions: [
          'strategy.read',
          'profile.read_self',
          'research.read',
          ...(canBind ? ['settings.write'] : []),
        ],
        session: { sessionId: 'fixture-session', expiresAt: '2030-01-01T00:00:00Z' },
        csrfToken: 'fixture-only',
      });
    if (url.pathname.endsWith('/strategies/management-overview'))
      return json([
        {
          deskKey: 'crossSpread',
          sortOrder: 10,
          operatingStatus: 'active',
          displayName: '跨所价差',
        },
        {
          deskKey: 'shortLineTraderW',
          sortOrder: 20,
          operatingStatus: 'active',
          displayName: '短线交易员BL',
        },
        { deskKey: 'dip', sortOrder: 40, operatingStatus: 'active', strategyName: '贝塔' },
        {
          deskKey: 'shortLineTraderL',
          sortOrder: 50,
          operatingStatus: 'active',
          strategyName: '短线交易员WW',
        },
      ]);
    if (url.pathname.endsWith('/system/monitor-health'))
      return json({
        accountSync: { status: 'healthy' },
        crossExit: { status: 'healthy' },
        watchdog: { status: 'healthy' },
        crossExitExecutionEnabled: true,
      });
    if (url.pathname.endsWith(`/${instance}/accounts`)) {
      if (state.failBindings) return json({ detail: 'fixture bindings unavailable' }, 503);
      return json(
        state.noBindings
          ? []
          : accountIds.map((accountId, index) => ({
              accountId,
              accountCode: index ? 'MT5-LIVE-001' : 'BYBIT-LIVE-001',
              role: index ? 'mt5_leg' : 'venue_a',
              status: 'active',
            })),
      );
    }
    if (url.pathname.endsWith('/strategy_bottom_fishing_instance_default/accounts')) {
      return json([
        {
          accountId: accountIds[1],
          accountCode: canBind ? 'Bybit · 趋势二号' : 'BETA-02',
          capability: 'read_only',
          role: 'monitor',
          status: state.secondBeta ? 'active' : 'inactive',
        },
        {
          accountId: accountIds[0],
          accountCode: 'BYBIT-BOTTOM-FISHING',
          capability: 'read_only',
          role: 'primary',
          status: 'active',
        },
        {
          accountId: 'test',
          accountCode: 'TEST',
          capability: 'read_only',
          role: 'local_test',
          status: 'active',
        },
        {
          accountId: 'other',
          accountCode: 'OTHER',
          capability: 'trade_and_read',
          role: 'monitor',
          status: 'active',
        },
      ]);
    }
    if (url.pathname.endsWith('/strategy_short_term_l_instance_default/account-snapshot')) {
      return json({
        ...snapshot('ww'),
        syncStatus: 'paused',
        isStale: true,
        financialSyncStatus: 'failed',
      });
    }
    if (url.pathname.endsWith('/account-snapshot')) {
      const id = url.searchParams.get('accountId');
      if (!id)
        return json({
          ...snapshot(''),
          accountId: null,
          accountCode: null,
          balance: null,
          accountRisk: null,
          syncStatus: 'unbound',
          dataQualityState: 'unbound',
          asOf: null,
          isStale: true,
          dailyPnl: [],
          equityHistory: [],
        });
      if (id === state.failAccount) return json({ detail: 'fixture account unavailable' }, 503);
      if (url.pathname.includes('/strategy_bottom_fishing_instance_default/')) {
        return json({ ...snapshot(id), capability: 'read_only', snapshotScope: 'account' });
      }
      return json(snapshot(id));
    }
    if (url.pathname.endsWith('/pnl'))
      return json({
        currency: 'USD',
        byCurrency: [],
        positions: [],
        timeline: [],
        issues: [],
        dataQualityState: 'complete',
        strategyDailyPnl: [
          {
            date: '2026-09-18',
            currency: 'USD',
            pnl: '7',
            returnRate: '3.5',
            equityOpen: '200',
            equityClose: '207',
            quality: 'estimated',
          },
        ],
      });
    return json([]);
  });
  return state;
}

test.beforeEach(async ({ page }, testInfo) => {
  const errors: string[] = [];
  const requests: object[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error' && !message.text().includes('Failed to load resource'))
      errors.push(message.text());
  });
  page.on('response', (response) => {
    if (new URL(response.url()).pathname.startsWith('/api/'))
      requests.push({
        url: response.url(),
        status: response.status(),
        method: response.request().method(),
      });
  });
  (page as Page & { acceptanceEvidence?: () => Promise<void> }).acceptanceEvidence = async () => {
    await testInfo.attach('api-request-summary', {
      body: JSON.stringify(requests.slice(-100), null, 2),
      contentType: 'application/json',
    });
    expect(errors, 'uncaught and console errors, including captured component errors').toEqual([]);
    await expect(page.getByText(/渲染失败，已自动跳过/)).toHaveCount(0);
  };
});

test.afterEach(async ({ page }) => {
  await (page as Page & { acceptanceEvidence?: () => Promise<void> }).acceptanceEvidence?.();
});

test('Beta enrolls from a single account and switches only after confirmed binding', async ({
  page,
}) => {
  const state = await fixture(page, true);
  state.secondBeta = false;
  await page.goto('/#/strategy/management?desk=dip&section=capital');
  const accounts = page.getByLabel('贝塔监控账户');
  await expect(accounts).toBeDisabled();
  await page.getByRole('button', { name: '绑定账户', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: '绑定 Bybit 只读账户' });
  await expect(dialog.locator('input')).toHaveCount(1);
  const submit = dialog.getByRole('button', { name: '打开本机绑定窗口' });
  await expect(submit).toBeDisabled();
  await dialog.getByLabel('账户别名').fill('趋势二号');
  await page.screenshot({ path: test.info().outputPath('beta-bind.png'), animations: 'disabled' });
  state.cancelled = true;
  await submit.click();
  await expect(dialog.getByRole('alert')).toContainText('本次绑定已取消');
  await expect(accounts).toHaveValue(accountIds[0]);
  state.cancelled = false;
  await submit.click();
  await expect(dialog).not.toBeVisible();
  await expect(accounts).toHaveValue(accountIds[1]);
  await expect(page.getByTestId('strategy-kpi-grid')).toContainText('678.90');
  expect(state.submissions).toBe(2);
});

test('Beta isolates the selected monitor across tabs, reload and binding loss', async ({
  page,
}) => {
  const state = await fixture(page);
  await page.goto('/#/strategy/management?desk=dip&section=capital');
  const selector = page.getByLabel('贝塔监控账户');
  const assets = page.getByTestId('strategy-kpi-grid');
  await expect(selector).toHaveValue(accountIds[0]);
  await expect(selector.locator('option')).toHaveCount(2);
  await page.getByRole('button', { name: '绑定账户', exact: true }).click();
  await expect(page.getByRole('dialog')).toContainText('仅 CEO 和技术负责人');
  await expect(page.getByRole('dialog').locator('input')).toHaveCount(0);
  await page.getByRole('button', { name: '知道了' }).click();
  await expect(assets).toContainText('1,234.56');
  await selector.selectOption(accountIds[1]);
  await expect(assets).toContainText('678.90');
  await expect(assets).not.toContainText('1,234.56');
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole('button', { name: '主菜单' })).toBeVisible();
  await expect(selector).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(391);
  await page.screenshot({
    path: test.info().outputPath('beta-mobile.png'),
    animations: 'disabled',
  });
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.getByRole('button', { name: '订单信息', exact: true }).click();
  await expect(page.getByText('XAUUSD.S', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('XAUTUSDT', { exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: '策略损益', exact: true }).click();
  await expect(selector).toHaveValue(accountIds[1]);
  await expect(page.getByRole('heading', { name: '损益总览', exact: true })).toBeVisible();
  await page.reload();
  await expect(selector).toHaveValue(accountIds[1]);
  await page.getByRole('button', { name: '账户资金', exact: true }).click();
  await expect(assets).toContainText('678.90');
  await selector.selectOption(accountIds[0]);
  await expect(assets).toContainText('1,234.56');
  await selector.selectOption(accountIds[1]);
  await expect(assets).toContainText('678.90');
  expect(
    state.reads
      .filter((r) => r.includes('bottom_fishing') && r.includes('/account-snapshot'))
      .every((r) => r.includes('accountId=')),
  ).toBeTruthy();
  state.secondBeta = false;
  await page.reload();
  await expect(page.getByText('原账户已不可用，请重新选择贝塔账户')).toBeVisible();
  await expect(assets).toHaveCount(0);
  await selector.selectOption(accountIds[0]);
  await expect(selector).toBeDisabled();
  await expect(assets).toContainText('1,234.56');
  await expect(page.locator('[data-write-action="true"]')).toHaveCount(0);
  await page.getByRole('button', { name: '短线交易员WW', exact: true }).click();
  await expect(page.locator('.paused-account')).toContainText('已暂停自动同步');
  await expect(page.getByText(/后台定时重试同步/)).toHaveCount(0);
  await expect(selector).toHaveCount(0);
});

test('isolated seeded API and SQLite drive an authenticated management page', async ({
  page,
  request,
}) => {
  const backend = process.env.PLATFORM_VISUAL_BACKEND_ORIGIN!;
  const runtime = process.env.PLATFORM_VISUAL_RUNTIME_ORIGIN!;
  expect(await (await request.get(`${backend}/health`)).json()).toMatchObject({
    service: 'platform-api',
    environment: 'test',
  });
  expect(await (await request.get(`${runtime}/health`)).json()).toMatchObject({
    service: 'execution-runtime',
    gateway: 'fake',
  });
  await page.route(/^https?:\/\/(?!127\.0\.0\.1(?::\d+)?\/|localhost(?::\d+)?\/)/, (route) =>
    route.abort(),
  );
  await page.goto('/#/login');
  await page.getByPlaceholder('请输入账号').fill('e2e_ceo');
  await page.getByPlaceholder('请输入密码').fill(process.env.E2E_SHARED_PASSWORD!);
  await page.getByRole('button', { name: '登录', exact: true }).click();
  await expect(page).not.toHaveURL(/\/login(?:\?|$)/);
  await page.goto('/#/strategy/management?desk=shortLineTraderW&section=capital');
  await expect(page.getByTestId('strategy-management-original-structure')).toBeVisible();
  await expect(page.locator('.risk-item').filter({ hasText: '数据状态' })).toContainText(
    '暂未绑定账号',
  );
  await page.getByRole('button', { name: '策略损益', exact: true }).click();
  await expect(page.getByRole('heading', { name: '损益总览', exact: true })).toBeVisible();
  await page.getByRole('button', { name: '账户资金', exact: true }).click();
  await expect(page.locator('.capital-net-value-board')).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole('button', { name: '主菜单' })).toBeVisible();
  await expect(page.locator('.ant-drawer-open')).toHaveCount(0);
  await expect(page.locator('.ant-drawer-content-wrapper')).toBeHidden();
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(391);
});

test('account failure is distinct from unbound, refresh restores both legs, and stale data remains labelled', async ({
  page,
}) => {
  const state = await fixture(page);
  state.failAccount = accountIds[1];
  await page.goto('/#/strategy/management?desk=crossSpread&section=capital');
  await expect(page.getByTestId('strategy-management-original-structure')).toBeVisible();
  await expect(
    page.locator('.strategy-sync-alert').filter({ hasText: '账户数据同步中断' }),
  ).toBeVisible();
  await expect(page.locator('.risk-item').filter({ hasText: '数据状态' })).not.toContainText(
    '全部正常',
  );
  await expect(page.locator('.pnl-calendar-summary')).not.toContainText('+10.00');
  expect(
    state.reads.filter((url) => url.includes('/account-snapshot') && url.includes('accountId=')),
  ).toHaveLength(2);
  expect(
    state.reads.filter((url) => url.includes('/account-snapshot') && url.includes('accountId=')),
  ).toEqual(expect.arrayContaining([expect.stringContaining('includeDetails=false')]));
  expect(state.reads.filter((url) => url.endsWith(`/${instance}/pnl`))).toHaveLength(1);

  state.failAccount = '';
  await page.getByRole('button', { name: '刷新状态', exact: true }).click();
  await expect(
    page.locator('.strategy-sync-alert').filter({ hasText: '账户数据同步中断' }),
  ).toHaveCount(0);
  await expect(page.locator('.risk-item').filter({ hasText: '数据状态' })).toContainText(
    '全部正常',
  );
  await expect(page.locator('.pnl-calendar-summary')).toContainText('7.00');
  await expect(page.locator('.pnl-calendar-summary')).not.toContainText('30.00');
  await expect(page.locator('.position-distribution-card')).toContainText('USDT');
  await expect(page.locator('.position-distribution-card')).toContainText('USD');
  await expect(page.locator('.position-distribution-card')).toContainText('oz');
  const curve = page.locator('.capital-net-value-board');
  await curve.locator('select').first().selectOption('mt5Equity');
  await expect(curve.locator('h3')).toHaveText('MT5-LIVE-001 · 交易账户权益');
  await expect(curve.locator('.curve-summary')).toContainText('678.90');
  await page.locator('.pnl-calendar-title').click();
  await expect(page.locator('.pnl-calendar-switch')).toContainText('按月');
  await page.getByRole('button', { name: '上一年', exact: true }).click();
  await expect(page.locator('.pnl-calendar-cursor')).toContainText(
    String(new Date().getFullYear() - 1),
  );

  state.failAccount = accountIds[1];
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
  await expect(
    page.locator('.strategy-sync-alert').filter({ hasText: '账户数据同步中断' }),
  ).toBeVisible();
  await expect(curve.locator('.curve-summary')).toContainText('678.90');
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole('button', { name: '主菜单' })).toBeVisible();
  await expect(page.locator('.ant-drawer-open')).toHaveCount(0);
  await expect(page.locator('.ant-drawer-content-wrapper')).toBeHidden();
  await page.getByRole('button', { name: '刷新状态', exact: true }).scrollIntoViewIfNeeded();
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(391);
  await page.screenshot({
    path: test.info().outputPath('account-stale-mobile.png'),
    animations: 'disabled',
  });
  const overflow = await page
    .locator('.strategy-management-page')
    .evaluate((element) => element.scrollWidth - element.clientWidth);
  expect(overflow, 'management content should wrap on a narrow screen').toBeLessThanOrEqual(2);
  state.failAccount = '';
  await page.getByRole('button', { name: '刷新状态', exact: true }).click();
  await expect(
    page.locator('.strategy-sync-alert').filter({ hasText: '账户数据同步中断' }),
  ).toHaveCount(0);
  await page.getByRole('button', { name: '策略损益', exact: true }).click();
  await expect(page.getByRole('heading', { name: '损益总览', exact: true })).toBeVisible();
  await page.getByLabel('收益曲线时间精度').selectOption({ label: '1H' });
  await page.getByRole('button', { name: '账户资金', exact: true }).click();
  await expect(curve).toBeVisible();
  await page.screenshot({
    path: test.info().outputPath('account-recovered-mobile.png'),
    animations: 'disabled',
  });
});

test('binding transport failure is not an empty binding and switching desks does not duplicate refresh subscriptions', async ({
  page,
}) => {
  const state = await fixture(page);
  state.failBindings = true;
  await page.goto('/#/strategy/management?desk=crossSpread&section=capital');
  await expect(
    page.locator('.strategy-sync-alert').filter({ hasText: '账户数据同步中断' }),
  ).toBeVisible();
  state.failBindings = false;
  state.noBindings = true;
  await page.getByRole('button', { name: '刷新状态', exact: true }).click();
  await expect(page.locator('.risk-item').filter({ hasText: '数据状态' })).toContainText(/未绑定/);
  state.noBindings = false;
  await page.getByRole('button', { name: '短线交易员BL', exact: true }).click();
  await expect(page.locator('.risk-item').filter({ hasText: '数据状态' })).toContainText(
    '暂未绑定账号',
  );
  await page.getByRole('button', { name: '跨所价差', exact: true }).click();
  await expect(page.locator('.risk-item').filter({ hasText: '数据状态' })).toContainText(
    '全部正常',
  );
  const before = state.reads.filter((url) => url.endsWith(`/${instance}/accounts`)).length;
  await page.evaluate(() => {
    document.dispatchEvent(new Event('visibilitychange'));
    document.dispatchEvent(new Event('visibilitychange'));
  });
  await expect
    .poll(() => state.reads.filter((url) => url.endsWith(`/${instance}/accounts`)).length)
    .toBe(before + 1);
});
