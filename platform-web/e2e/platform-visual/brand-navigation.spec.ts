import { expect, test } from '@playwright/test';

test('两种配色共用原生导航，商标返回起始页', async ({ page }, testInfo) => {
  const password = process.env.E2E_SHARED_PASSWORD;
  if (!password || !process.env.PLATFORM_VISUAL_FRONTEND_ORIGIN) {
    throw new Error('Use the isolated platform-visual config');
  }
  const capture = async (name: string) => {
    await page.screenshot({ path: testInfo.outputPath(name + '.png') });
  };
  await page.route(/^https?:\/\/(?!127\.0\.0\.1(?::\d+)?|localhost(?::\d+)?)/, (route) =>
    route.abort(),
  );
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/#/');
  await expect(page.locator('.entry-item')).toHaveCount(4);
  await expect(page.locator('.entry-lake')).toBeVisible();
  await expect(page.locator('.brand .brand-crystal')).toBeVisible();
  await page.getByRole('button', { name: '深色模式' }).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await page.getByRole('link', { name: '登录' }).click();
  await page.getByPlaceholder('请输入账号').fill('e2e_employee_1');
  await page.getByPlaceholder('请输入密码').fill(password);
  await page.getByRole('button', { name: '登录', exact: true }).click();
  await expect(page.locator('.workspace > header h2')).toHaveText('我的工作台');
  await expect(page.locator('.workspace > header p')).toHaveCount(0);
  await expect(page.locator('.hero-lake')).toBeVisible();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await expect(page.getByText('登录中...', { exact: true })).toBeHidden();
  await capture('home');
  await page.goto('/#/hedge-board/a-share');
  await page.locator('.research-sidebar').getByRole('link', { name: '市场结构' }).click();
  await page.getByRole('button', { name: '指数与风格', exact: true }).click();
  await expect(page.getByRole('button', { name: '大盘估值', exact: true })).toBeVisible();
  await expect(page.locator('.compact-segment-tabs .is-active').first()).toHaveText('A股');
  await expect(page.locator('.equity-observatory')).toBeVisible();
  await expect(page.getByText('正在读取市场观察…')).toBeHidden();
  await expect(page.locator('.strategy-top-toolbar')).not.toContainText('读取中');
  for (const mode of ['dark', 'light']) {
    await expect(page.locator('html')).toHaveAttribute('data-theme', mode);
    for (const selector of [
      '.strategy-top-toolbar',
      '.compact-segment-tabs',
      '.research-sidebar',
      '.object-tabs',
    ]) {
      const panel = page.locator(selector).first();
      await expect(panel).toHaveCSS('border-top-style', 'solid');
      await expect(panel).not.toHaveCSS('background-color', 'rgba(0, 0, 0, 0)');
    }
    await capture('board-' + mode);
    if (mode === 'dark') await page.getByRole('button', { name: '切换浅色模式' }).click();
  }
  const toggle = page.locator('.sidebar-toggle');
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator('.lake-menu')).toBeVisible();
  await expect(page.locator('.lake-menu')).toHaveAttribute('aria-expanded', 'false');
  await page.locator('.lake-menu').click();
  await expect(page.locator('.lake-menu')).toHaveAttribute('aria-expanded', 'true');
  await page.keyboard.press('Escape');
  await expect(page.locator('.lake-menu')).toHaveAttribute('aria-expanded', 'false');
  await expect(page.locator('.ant-drawer-mask')).toBeHidden();
  await expect(page.locator('.compact-segment-tabs').first().getByText('工具库')).toBeInViewport({
    ratio: 0.98,
  });
  await capture('mobile-board');
  await page.locator('.vg-layout-header .vg-app-logo').click();
  await expect(page.locator('.entry-lake')).toBeVisible();
  await expect(page).toHaveURL(/#\/$/);
  await expect(page.locator('.public-login')).toBeInViewport();
  await capture('mobile');
});
