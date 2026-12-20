import { expect, test } from '@playwright/test';

test('macro details groups six topics, preserves links and aligns paired cards', async ({
  page,
}, testInfo) => {
  await page.setViewportSize({ width: 1720, height: 1000 });
  const errors: string[] = [];
  const groups: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  // This verifies navigation and layout with isolated research data, not production freshness.
  await page.route('**/*', (route) => {
    const url = new URL(route.request().url());
    return ['127.0.0.1', 'localhost'].includes(url.hostname) ? route.continue() : route.abort();
  });
  await page.route('**/api/v1/research/**', (route) =>
    route.fulfill({ status: 503, json: { detail: 'Isolated research source unavailable' } }),
  );
  await page.route('**/research/macro/dashboard-v1*', (route) => {
    const requested = (new URL(route.request().url()).searchParams.get('groups') || '').split(',');
    const treasurySeries: Record<string, string[]> = {
      treasuryComparison: [
        'us_treasury_3m',
        'us_treasury_2y',
        'us_treasury_10y',
        'ust_30y_10y_pct',
      ],
      treasuryTermSpreads: ['ust_10y_2y_spread'],
      realYield: ['us_10y_real_yield'],
    };
    groups.push(...requested);
    return route.fulfill({
      json: {
        groups: Object.fromEntries(
          requested.map((group, index) => [
            group,
            (treasurySeries[group] ?? [group]).map((seriesId) => ({
              seriesId,
              label: index ? '测试指标' : '隔离宏观历史',
              unit: seriesId === 'ust_10y_2y_spread' ? 'basis_points' : 'percent',
              frequency: 'daily',
              timezone: 'UTC',
              methodologyVersion: 'fixture-v1',
              qualityFlags: [],
              source: 'isolated fixture',
              status: 'ready',
              isStale: false,
              latestValue: '3.5',
              observationDate: '2026-11-06',
              observations: Array.from({ length: 24 }, (_, n) => ({
                date: `2026-10-${String(n + 1).padStart(2, '0')}`,
                value: String(3 + n / 100),
              })),
            })),
          ]),
        ),
      },
    });
  });
  await page.goto('/#/hedge-board/macro?view=macro-details&section=macro-growth');
  await page.getByPlaceholder('请输入账号').fill('e2e_ceo');
  await page.getByPlaceholder('请输入密码').fill(process.env.E2E_CEO_PASSWORD!);
  await page.getByRole('button', { name: '登录', exact: true }).click();
  const sidebar = page.getByRole('navigation', { name: '宏观研究专题' });
  const links = sidebar.getByRole('link');
  await expect(links).toHaveCount(7);
  expect(
    await links.evaluateAll((items) => items.map((item) => item.getAttribute('aria-label'))),
  ).toEqual(['市场总览', '宏观主题', '宏观详情', '周期分析', '跨资产筛选', '观点跟踪', '全球市场']);
  await expect(sidebar.locator('.pending')).toHaveCount(1);
  await expect(sidebar.getByRole('link', { name: '观点跟踪', exact: true })).toContainText(
    '待开发',
  );
  const tabs = page.getByRole('navigation', { name: '宏观详情分类' });
  const subtabs = page.getByRole('navigation', { name: '宏观详情子分类' });
  const topics = [
    ['macro-liquidity', '流动性'],
    ['macro-rates', '利率'],
    ['macro-growth', '经济与通胀'],
    ['macro-risk-appetite', '风险偏好'],
    ['macro-fx', '汇率与海外利差'],
  ];
  await expect(tabs.getByRole('link')).toHaveText([
    ...topics.map(([, label]) => label),
    'Polymarket',
  ]);
  await expect(tabs.getByRole('link', { name: '经济与通胀', exact: true })).toHaveAttribute(
    'aria-current',
    'page',
  );
  await page
    .locator('#macro-growth .widget-card:not(.widget-card--wide)')
    .first()
    .scrollIntoViewIfNeeded();
  await expect(page.locator('#macro-growth .source-series-plot').first()).toBeVisible();
  expect(groups.length).toBeGreaterThan(0);
  expect(groups).not.toContain('fedAssets');
  expect(groups).not.toContain('majorFx');

  for (const [id, label] of topics) {
    await tabs.getByRole('link', { name: label, exact: true }).click();
    await expect(sidebar.getByRole('link', { name: '宏观详情', exact: true })).toHaveAttribute(
      'aria-current',
      'page',
    );
    await expect(page.locator('.chart-section')).toHaveCount(1);
    await expect(page.locator(`#${id}`)).toBeVisible();
    expect(await subtabs.getByRole('link').count()).toBeLessThanOrEqual(3);
    const mainRow = (await tabs.boundingBox())!;
    if (await subtabs.count()) {
      const subRow = (await subtabs.boundingBox())!;
      expect(Math.abs(mainRow.y - subRow.y)).toBeLessThan(2);
    }
    if (id === 'macro-rates') {
      await expect(subtabs.getByRole('link')).toHaveText(['美国', '中国']);
      const treasury = page.locator('#macro-rates .widget-card').filter({
        has: page.getByRole('heading', { name: '美债收益率与期限利差', exact: true }),
      });
      await expect(treasury.getByRole('heading')).toHaveText('美债收益率与期限利差');
      await treasury.scrollIntoViewIfNeeded();
      await expect(treasury.locator('.source-series-plot svg')).toBeVisible();
      await treasury.getByRole('button', { name: '查看数据', exact: true }).click();
      await expect(
        treasury.getByRole('columnheader', { name: '10年−2年利差 (bp)', exact: true }),
      ).toBeVisible();
      await expect(
        treasury.getByRole('columnheader', { name: '30年−10年利差 (bp)', exact: true }),
      ).toBeVisible();
      await expect(treasury.getByRole('columnheader', { name: /3个月/ })).toHaveCount(0);
      await treasury.getByRole('button', { name: '查看图表', exact: true }).click();
      await treasury.getByRole('button', { name: '美国10年实际利率', exact: true }).click();
      await expect.poll(() => groups.includes('realYield')).toBe(true);
      await expect(treasury.locator('.source-series-plot svg')).toBeVisible();
      await treasury.getByRole('button', { name: '收益率与期限利差', exact: true }).click();
      const corridor = page.locator('#macro-rates .widget-card').filter({
        has: page.getByRole('heading', { name: '短期利率走廊', exact: true }),
      });
      await expect(corridor.getByRole('heading')).toHaveText('短期利率走廊');
      await corridor.scrollIntoViewIfNeeded();
      await expect(corridor.getByRole('button', { name: '利率走廊', exact: true })).toHaveAttribute(
        'aria-pressed',
        'true',
      );
      await corridor.getByRole('button', { name: '资金利差', exact: true }).click();
      await expect.poll(() => groups.includes('fundingSpreads')).toBe(true);
      await expect(corridor.locator('.source-series-plot svg')).toBeVisible();
      const fomc = page.locator('#macro-rates .widget-card--fomc');
      await expect(fomc.getByRole('heading')).toHaveText([
        'CME FedWatch · FOMC 利率概率',
        'Polymarket · FOMC 利率路径',
      ]);
      expect(
        Math.abs((await fomc.first().boundingBox())!.y - (await fomc.last().boundingBox())!.y),
      ).toBeLessThan(2);
      const volatility = page.locator('#macro-rates .widget-card').filter({
        has: page.getByRole('heading', { name: '美债波动率', exact: true }),
      });
      await volatility.scrollIntoViewIfNeeded();
      await expect(volatility.getByRole('button', { name: 'MOVE', exact: true })).toHaveAttribute(
        'aria-pressed',
        'true',
      );
      await expect.poll(() => groups.includes('move')).toBe(true);
      await volatility.getByRole('button', { name: '10年期历史波动率', exact: true }).click();
      await expect.poll(() => groups.includes('treasuryRealizedVolatility')).toBe(true);
      await volatility.getByRole('button', { name: '查看数据', exact: true }).click();
      await expect(volatility.getByRole('columnheader', { name: /\(%\)$/ })).toBeVisible();
      await expect(
        page.locator('#macro-rates').getByRole('heading', {
          name: /穆迪 Baa|商业票据−SOFR|SOFR−OIS|GVLQUSD|美元资金面|收益率相对变化波动率/,
        }),
      ).toHaveCount(0);
      await expect(page.getByRole('heading', { name: '中国国债收益率', exact: true })).toHaveCount(
        0,
      );
      await subtabs.getByRole('link', { name: '中国', exact: true }).click();
      await expect(
        page.getByRole('heading', { name: '中国国债收益率', exact: true }),
      ).toBeVisible();
      await expect(
        page.getByRole('heading', { name: '美债收益率与期限利差', exact: true }),
      ).toHaveCount(0);
      await expect(page.locator('#macro-rates .widget-card')).toHaveCount(3);
      await page.reload();
      await expect(subtabs.getByRole('link', { name: '中国', exact: true })).toHaveAttribute(
        'aria-current',
        'page',
      );
      await subtabs.getByRole('link', { name: '美国', exact: true }).click();
      await expect(subtabs.getByRole('link', { name: '美国', exact: true })).toHaveAttribute(
        'aria-current',
        'page',
      );
      await expect(
        page.getByRole('heading', { name: '美债收益率与期限利差', exact: true }),
      ).toBeVisible();
    }

    const pair = page.locator(
      `#${id} .widget-grid > .widget-card:not(.widget-card--wide):not(.widget-card--fomc)`,
    );
    await pair.first().scrollIntoViewIfNeeded();
    await expect
      .poll(() => pair.first().locator('.visible-chart').getAttribute('data-loaded'))
      .toBe('true');
    // Match by actual row coordinates, including rows below the current viewport.
    await expect
      .poll(async () =>
        page.locator(`#${id} .widget-grid > .widget-card`).evaluateAll((cards) => {
          const rects = cards.map((card) => card.getBoundingClientRect());
          const pairs = rects.flatMap((left, index) =>
            rects
              .slice(index + 1)
              .filter((right) => Math.abs(left.top - right.top) < 1)
              .map((right) => Math.abs(left.bottom - right.bottom)),
          );
          return pairs.length ? Math.max(...pairs) : -1;
        }),
      )
      .toBeGreaterThanOrEqual(0);
    await expect
      .poll(async () =>
        page.locator(`#${id} .widget-grid > .widget-card`).evaluateAll((cards) => {
          const rects = cards.map((card) => card.getBoundingClientRect());
          return rects.every((left, index) =>
            rects
              .slice(index + 1)
              .every(
                (right) =>
                  Math.abs(left.top - right.top) >= 1 || Math.abs(left.bottom - right.bottom) < 2,
              ),
          );
        }),
      )
      .toBe(true);
    if (id === 'macro-growth') {
      await expect(pair.first().locator('.source-series-plot')).toBeVisible();
      await pair
        .first()
        .getByRole('button', { name: /^放大图表/ })
        .click();
      await expect(pair.first().getByRole('dialog')).toBeVisible();
      await page.keyboard.press('Escape');
      await expect(pair.first().getByRole('dialog')).toHaveCount(0);
      await page.screenshot({ path: testInfo.outputPath('macro-paired-cards.png') });
    }
  }
  await page.reload();
  await expect(tabs.getByRole('link', { name: '汇率与海外利差', exact: true })).toHaveAttribute(
    'aria-current',
    'page',
  );
  await tabs.getByRole('link', { name: '经济与通胀', exact: true }).click();
  await expect(tabs.getByRole('link', { name: '经济与通胀', exact: true })).toHaveAttribute(
    'aria-current',
    'page',
  );
  await page.goBack();
  await expect(tabs.getByRole('link', { name: '汇率与海外利差', exact: true })).toHaveAttribute(
    'aria-current',
    'page',
  );
  await page.goto('/#/hedge-board/macro?view=macro-rates');
  await expect(tabs.getByRole('link', { name: '利率', exact: true })).toHaveAttribute(
    'aria-current',
    'page',
  );
  await tabs.getByRole('link', { name: 'Polymarket' }).click();
  await expect(page).toHaveURL(/view=macro-details&section=expectations/);
  await expect(page.getByRole('heading', { name: 'Polymarket', exact: true })).toBeVisible();
  await expect(subtabs).toHaveCount(0);
  await expect(page.locator('.chart-section')).toHaveCount(0);
  await expect(sidebar.getByRole('link', { name: '宏观详情', exact: true })).toHaveAttribute(
    'aria-current',
    'page',
  );
  await page.reload();
  await expect(tabs.getByRole('link', { name: 'Polymarket' })).toHaveAttribute(
    'aria-current',
    'page',
  );
  await page.goto('/#/hedge-board/macro?view=expectations');
  await expect(page.getByRole('heading', { name: 'Polymarket', exact: true })).toBeVisible();
  await expect(tabs.getByRole('link', { name: 'Polymarket' })).toHaveAttribute(
    'aria-current',
    'page',
  );
  await page.goto('/#/hedge-board/macro?view=macro-details&section=invalid');
  await expect(tabs.getByRole('link', { name: '流动性', exact: true })).toHaveAttribute(
    'aria-current',
    'page',
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(tabs).toBeInViewport();
  await tabs.getByRole('link', { name: '经济与通胀', exact: true }).click();
  await expect(page.locator('#macro-growth')).toBeVisible();
  await subtabs.getByRole('link', { name: '中国', exact: true }).click();
  await expect(
    page.getByRole('heading', { name: '中国经济活动与消费', exact: true }),
  ).toBeVisible();
  const survey = page.getByRole('button', { name: '景气调查', exact: true });
  await survey.click();
  await expect(survey).toHaveAttribute('aria-pressed', 'true');
  const tabBounds = (await page.locator('.macro-detail-navigation').boundingBox())!;
  expect(tabBounds.x).toBeGreaterThanOrEqual(0);
  expect(tabBounds.x + tabBounds.width).toBeLessThanOrEqual(390);
  const mobileCards = page.locator('#macro-growth .widget-card:not(.widget-card--wide)');
  const first = await mobileCards.nth(0).boundingBox();
  const second = await mobileCards.nth(1).boundingBox();
  expect(first!.width).toBeGreaterThan(200);
  expect(second!.y).toBeGreaterThanOrEqual(first!.y + first!.height);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1),
  ).toBe(true);
  expect(errors).toEqual([]);
  await page.screenshot({ path: testInfo.outputPath('macro-details-mobile.png') });
});
