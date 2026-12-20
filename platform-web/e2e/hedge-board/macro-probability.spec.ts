import { expect, test } from '@playwright/test';

test('event probabilities preserve observations and filters across sorting, errors and refresh', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.route('**/*', (route) => {
    const url = new URL(route.request().url());
    return url.hostname === '127.0.0.1' ? route.continue() : route.abort();
  });
  await page.route('**/api/v1/research/**', (route) => route.fulfill({ status: 503, json: {} }));
  const observedAt = '2026-12-18T16:10:00Z';
  const history = (values: number[]) =>
    values.map((probability, index) => ({
      probability,
      observedAt: ['2026-12-11T16:10:00Z', '2026-12-17T16:10:00Z', observedAt][index],
    }));
  let requests = 0;
  let refreshHeader = '';
  await page.route('**/api/v1/research/macro/expectations?include_fomc=false', async (route) => {
    requests++;
    if (requests === 2) {
      refreshHeader = route.request().headers()['cache-control'];
      return route.fulfill({ status: 503, json: {} });
    }
    if (requests === 3) {
      return route.fulfill({ json: { status: 'error', source: 'test', events: [] } });
    }
    return route.fulfill({
      json: {
        status: 'ready',
        source: 'Polymarket',
        updatedAt: observedAt,
        events:
          requests === 4
            ? []
            : [
                {
                  id: 'first',
                  label: '经济数据',
                  originalLabel: 'GDP growth',
                  category: 'macro',
                  probability: 0,
                  expiryAt: '2027-02-03T16:30:00Z',
                  history: history([42, 2, 0]),
                },
                {
                  id: 'second',
                  label: '政策事件',
                  category: 'election',
                  probability: 20,
                  expiryAt: '2027-01-02T16:30:00Z',
                  history: history([20, 50, 20]),
                },
                {
                  id: 'third',
                  label: '地区事件',
                  category: 'geopolitics',
                  probability: 40,
                  history: [],
                },
              ],
      },
    });
  });
  await page.goto('/#/login');
  await page.getByPlaceholder('请输入账号').fill('e2e_ceo');
  await page.getByPlaceholder('请输入密码').fill(process.env.E2E_CEO_PASSWORD!);
  await page.getByRole('button', { name: '登录', exact: true }).click();
  await expect(page).not.toHaveURL(/\/login(?:\?|$)/);
  await page.goto('/#/hedge-board/macro?view=expectations');
  const panel = page.locator('.macro-expectation-panel');
  const cards = panel.locator('article');
  await expect(cards).toHaveCount(3);
  await expect(cards.first()).toContainText('0.0%');
  await expect(cards.first()).toContainText('2027-02-04 00:30');
  const order = panel.getByLabel('事件排序');
  await order.selectOption('expiry');
  await expect(cards.first()).toContainText('政策事件');
  await expect(cards.last()).toContainText('地区事件');
  await order.selectOption('change1d');
  await expect(cards.first()).toContainText('-30.0pp');
  await order.selectOption('change7d');
  await expect(cards.first()).toContainText('-42.0pp');
  await expect(cards.last()).toContainText('暂无历史观测');
  const curve = cards.first().getByRole('slider');
  await curve.focus();
  await curve.press('Home');
  await expect(curve).toHaveAttribute('aria-valuetext', '2026-12-12 00:10 · 42.00%');
  await curve.press('ArrowRight');
  await expect(curve).toHaveAttribute('aria-valuetext', '2026-12-18 00:10 · 2.00%');
  await curve.press('End');
  await expect(curve).toHaveAttribute('aria-valuetext', '2026-12-19 00:10 · 0.00%');
  await panel.getByLabel('事件主题').selectOption('macro');
  await expect(cards).toHaveCount(1);
  await panel.getByLabel('概率走势范围').selectOption('1');
  await curve.press('Home');
  await expect(curve).toHaveAttribute('aria-valuetext', '2026-12-18 00:10 · 2.00%');
  await expect(cards.first()).toContainText('-42.0pp');
  const calendar = panel.locator('.event-calendar');
  await cards.first().getByRole('button', { name: '加入日历' }).click();
  await expect(calendar.getByLabel('日期', { exact: true })).toHaveValue('2027-02-04');
  await expect(calendar.getByLabel('观察与判定条件')).toHaveValue(/GDP growth.*\n.*0.0%/);
  await expect(calendar.getByRole('button', { name: '编辑' })).toHaveCount(0);
  await calendar.getByRole('button', { name: '保存事件' }).click();
  await expect(calendar).toContainText('事件已保存');
  await cards.first().getByRole('button', { name: '加入日历' }).click();
  await expect(calendar).toContainText('已加入日历');
  await calendar.getByLabel('实际结果').fill('已发布');
  await calendar.getByRole('combobox', { name: '状态', exact: true }).selectOption('confirmed');
  await calendar.getByRole('button', { name: '保存事件' }).click();
  await expect(calendar.locator('tbody')).toContainText('已发布');
  await expect(calendar.locator('tbody tr')).toHaveCount(1);
  await panel.getByRole('button', { name: '事件日历', exact: true }).click();
  await panel.getByLabel('事件主题').selectOption('');
  await panel.getByLabel('概率走势范围').selectOption('0');
  const search = panel.getByLabel('搜索事件');
  await search.fill('  gdp  ');
  await expect(cards).toHaveCount(1);
  await search.fill('unmatched');
  await panel.getByRole('button', { name: '清空搜索' }).click();
  await expect(cards).toHaveCount(3);
  expect(requests).toBe(1);
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(panel.getByLabel('事件排序')).toBeInViewport();
  expect(await panel.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
  const refresh = panel.getByRole('button', { name: '刷新', exact: true });
  await refresh.click();
  await expect(panel.getByRole('alert')).toContainText('刷新失败');
  await expect(panel.locator('.research-source-state')).toContainText('上一份有效数据');
  await expect(cards).toHaveCount(3);
  expect(refreshHeader).toBe('no-cache');
  await refresh.click();
  await expect(panel.getByRole('alert')).toContainText('刷新失败');
  await expect(cards).toHaveCount(3);
  await refresh.click();
  await expect(cards).toHaveCount(0);
  await expect(panel.getByRole('status')).toContainText('暂无可用的市场预期事件');
  await page.route('**/api/v1/research/macro/expectations?include_fomc=true', (route) =>
    route.fulfill({
      json: {
        status: 'no_data',
        events: [],
        fomcStatus: 'stale',
        fomcMeetings: [
          {
            id: 'archive',
            closed: true,
            status: 'ready',
            meetingDate: '2026-06-17',
            outcomes: [{ id: 'up', label: '25 bps increase', probability: 0, history: [] }],
          },
          {
            id: 'next',
            closed: false,
            status: 'stale',
            meetingDate: '2099-01-28',
            expiryAt: '2099-01-28T22:00:00Z',
            updatedAt: '2026-12-19T16:20:00Z',
            outcomes: [
              { id: 'hold', label: 'No change', probability: 70, history: history([40, 50, 50]) },
            ],
          },
        ],
      },
    }),
  );
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto('/#/hedge-board/macro?view=macro-details&section=macro-rates');
  const fomc = page.locator('.fomc-panel');
  await expect(fomc).toContainText('报价更新 2026-12-20 00:20 北京时间');
  await expect(fomc).toContainText('历史数据待更新 · 最近观测 2026-12-19 00:10');
  const chart = fomc.locator('.fomc-chart');
  await chart.scrollIntoViewIfNeeded();
  await expect(chart.locator('canvas, svg').first()).toBeVisible();
  await fomc.getByRole('button', { name: '近30日' }).click();
  await fomc.getByLabel('FOMC 会议', { exact: true }).selectOption('archive');
  await expect(fomc).toContainText('该会议暂无所选范围的历史数据');
  await expect(fomc).not.toContainText('历史数据待更新');
  await expect(chart).toBeHidden();
  await fomc.getByLabel('FOMC 会议', { exact: true }).selectOption('next');
  await expect(chart.locator('canvas, svg').first()).toBeVisible();
  expect(errors).toEqual([]);
});
