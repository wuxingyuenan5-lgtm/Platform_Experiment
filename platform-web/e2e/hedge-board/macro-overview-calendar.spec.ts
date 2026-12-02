import { expect, test } from '@playwright/test';

test('calendar week and month show multiple dates; viewpoints use workspace scrolling', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1920, height: 1200 });
  await page.route('**/*', (route) => {
    const url = new URL(route.request().url());
    return ['127.0.0.1', 'localhost'].includes(url.hostname) ? route.continue() : route.abort();
  });
  await page.route('**/api/v1/research/**', (route) =>
    route.fulfill({ status: 503, json: { detail: 'Isolated research source unavailable' } }),
  );
  await page.route('**/api/v1/research/macro/calendar?**', (route) => {
    const query = new URL(route.request().url()).searchParams;
    const date = query.get('start')!;
    const end = query.get('end')!;
    const nextDay = new Date(Date.parse(date) + 86_400_000).toISOString().slice(0, 10);
    return route.fulfill({
      json: {
        status: 'ready',
        startDate: date,
        endDate: end,
        fetchedAt: date + 'T02:00:00Z',
        rows: [
          {
            date,
            time: '09:30',
            region: '中国',
            event: '中国11月官方制造业PMI',
            importance: 2,
            actual: 0,
            forecast: null,
            previous: 1,
          },
          {
            date: end,
            time: '21:30',
            region: '美国',
            event: '美国11月非农就业人口变动季调后',
            importance: null,
            actual: '未公布',
          },
          ...['下限', '上限'].map((bound) => ({
            date: end,
            time: '03:00',
            region: '美国',
            event: `美国12月联邦基金利率目标${bound}(%)`,
            importance: '2',
            actual: '未公布',
          })),
          {
            date: end,
            time: '03:00',
            region: '美国',
            event: '美国第四季度联邦基金利率FFR预期-当前年度(%)',
            importance: '1',
          },
          ...(nextDay < end
            ? [
                {
                  date: nextDay,
                  time: '21:30',
                  region: '美国',
                  event: '美国11月核心CPI年率',
                  importance: '2',
                },
              ]
            : []),
          {
            date,
            time: '13:00',
            region: '日本',
            event: '日本指标',
            importance: 1,
            actual: '未公布',
          },
        ],
      },
    });
  });
  await page.goto('/#/hedge-board/macro?view=macro-market');
  await page.getByPlaceholder('请输入账号').fill('e2e_ceo');
  await page.getByPlaceholder('请输入密码').fill(process.env.E2E_CEO_PASSWORD!);
  await page.getByRole('button', { name: '登录', exact: true }).click();
  const sidebar = page.getByRole('navigation', { name: '宏观研究专题' });
  await expect(sidebar.getByRole('link', { name: '市场总览', exact: true })).toHaveAttribute(
    'aria-current',
    'page',
  );
  await expect(page.locator('#macro-market')).toBeVisible();
  const events = page.locator('.event-calendar');
  const calendar = page.locator('.macro-calendar-panel');
  await expect(events).toHaveCount(1);
  await expect(calendar).toHaveCount(1);
  await expect(page.getByRole('heading', { name: '宏观日历', exact: true })).toHaveCount(1);
  await expect(
    page.locator('[data-testid="macro-calendar-panel"], #macro-calendar-content'),
  ).toHaveCount(0);
  expect(await calendar.evaluate((el) => el.parentElement?.className)).toBe(
    'board-workspace__content',
  );
  expect(
    await calendar.evaluate(
      (element) =>
        !!(
          element.compareDocumentPosition(document.getElementById('macro-market')!) &
          Node.DOCUMENT_POSITION_FOLLOWING
        ),
    ),
  ).toBe(true);
  await expect(events.getByRole('heading', { name: /事件日历.*待开发/ })).toBeVisible();
  await events.getByRole('button', { name: '添加事件', exact: true }).click();
  await expect(events.getByLabel('事件', { exact: true })).toBeVisible();
  await events.getByRole('button', { name: '取消', exact: true }).click();
  const china = calendar.getByRole('row', { name: /官方制造业PMI/ });
  await expect(china.getByRole('cell', { name: '0', exact: true })).toBeVisible();
  await expect(china.getByRole('cell', { name: '—', exact: true })).toBeVisible();
  await expect(calendar.locator('.calendar-summary')).toHaveText('5 项重点');
  const decisions = calendar.getByRole('row', { name: /FOMC · .*联邦基金利率目标[上下]限/ });
  await expect(decisions).toHaveCount(2);
  await expect(calendar.getByRole('row', { name: /FFR预期/ })).toHaveCount(0);
  await expect(china).not.toContainText('2 星');
  await calendar.getByLabel('重要性').selectOption('0');
  await expect(china).toContainText('2 星');
  await expect(china).toContainText('重点');
  for (const decision of await decisions.all()) {
    await expect(decision).toContainText('2 星');
    await expect(decision).toContainText('重点');
  }
  await calendar.getByLabel('重要性').selectOption('key');
  await expect(calendar.getByRole('row', { name: /非农就业人口/ })).toContainText('未公布');
  await expect(calendar.locator('.calendar-day')).toHaveCount(3);
  await calendar.getByRole('button', { name: '月览', exact: true }).click();
  await expect(calendar.locator('.calendar-week')).not.toHaveCount(0);
  expect(await calendar.locator('.calendar-week').count()).toBeGreaterThan(3);
  const preview = calendar.getByRole('navigation', { name: '月览分周' });
  const firstFullWeek = preview.getByRole('button').filter({ hasText: '官方制造业PMI' }).first();
  await expect(firstFullWeek.getByText('美联储 FOMC 利率决议', { exact: true })).toHaveCount(1);
  await expect(firstFullWeek.locator('small').first()).toHaveText('美联储 FOMC 利率决议');
  await calendar.getByRole('button', { name: '周览', exact: true }).click();
  await calendar.getByLabel('地区').selectOption('日本');
  await expect(calendar.getByText('期间没有符合筛选条件的事件。')).toBeVisible();
  await calendar.getByLabel('重要性').selectOption('0');
  await expect(calendar.getByRole('row', { name: /日本指标/ })).toContainText('未公布');
  await calendar.getByRole('combobox', { name: /地区/ }).selectOption('custom');
  await calendar.getByRole('checkbox', { name: '日本', exact: true }).check();
  await expect(china).toBeVisible();
  await expect(calendar.getByRole('row', { name: /日本指标/ })).toBeVisible();
  await calendar.getByRole('combobox', { name: /地区/ }).selectOption('日本');
  const currentRange = await calendar.locator('.calendar-range strong').innerText();
  await calendar.getByRole('button', { name: /后七天/ }).click();
  await expect(calendar.locator('.calendar-range strong')).not.toHaveText(currentRange);
  await expect(calendar.getByRole('row', { name: /日本指标/ })).toBeVisible();
  await sidebar.getByRole('link', { name: '宏观详情', exact: true }).click();
  await expect(calendar).toHaveCount(0);
  await expect(events).toHaveCount(0);
  await page.goto('/#/hedge-board/macro?view=calendar');
  await expect(sidebar.getByRole('link', { name: '市场总览', exact: true })).toHaveAttribute(
    'aria-current',
    'page',
  );
  await expect(calendar).toHaveCount(1);
  await sidebar.getByRole('link', { name: '观点跟踪', exact: true }).click();
  await page.getByRole('button', { name: '其他市场观点', exact: true }).click();
  const grid = page.locator('.viewpoints__sources');
  expect(await grid.locator('article').count()).toBeGreaterThan(30);
  const layout = await grid.evaluate((el) => ({
    height: el.clientHeight,
    scrollHeight: el.scrollHeight,
    overflow: getComputedStyle(el).overflowY,
  }));
  expect(layout.height).toBeGreaterThan(600);
  expect(layout.scrollHeight).toBeLessThanOrEqual(layout.height + 1);
  expect(layout.overflow).toBe('visible');
  await grid.locator('article').last().scrollIntoViewIfNeeded();
  expect(
    await page.locator('.board-workspace__viewport').evaluate((el) => el.scrollTop),
  ).toBeGreaterThan(0);
  await page.getByLabel('搜索观点来源').fill('0xWizard');
  await expect(grid.locator('article')).toHaveCount(1);
});
