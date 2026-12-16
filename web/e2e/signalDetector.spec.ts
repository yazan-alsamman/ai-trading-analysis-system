import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { settle, useTheme, type Theme } from './fixtures';

/** Signal BS Detector (demo mode): full preset flow, bilingual RTL toggle, and WCAG 2.1 AA in both themes. */

test('signal detector: sidebar link, quick tests, verdicts and the Arabic RTL result', async ({ page }) => {
  await useTheme(page, 'dark');
  await page.goto('/overview');
  await page.getByRole('navigation', { name: 'Primary' }).getByRole('link', { name: 'Signal detector' }).click();
  await expect(page).toHaveURL(/\/signal-detector$/);
  await expect(page.getByRole('heading', { name: 'Signal BS Detector', level: 1 })).toBeVisible();

  await page.getByRole('button', { name: '800-pt SL vs 15-pt TP trap' }).click();
  await expect(page.getByText('Likely a misleading trap', { exact: true })).toBeVisible();
  await expect(page.getByRole('meter', { name: 'Credibility score' })).toHaveAttribute('aria-valuenow', '25');
  await expect(page.getByRole('region', { name: 'Red flags' }).getByText(/1 : 0\.02/)).toBeVisible();

  await page.getByRole('button', { name: 'Pro 1:3 RR setup' }).click();
  await expect(page.getByText('Professional setup', { exact: true })).toBeVisible();
  await page.getByRole('radio', { name: 'العربية' }).click();
  await expect(page.getByText('إعداد احترافي', { exact: true })).toBeVisible();
  await expect(page.locator('[lang="ar"][dir="rtl"]')).toBeVisible();

  await page.getByRole('button', { name: 'Pure VIP scam ad' }).click();
  await expect(page.getByText('على الأرجح فخ مضلل', { exact: true })).toBeVisible();
});

for (const theme of ['light', 'dark'] as Theme[]) {
  test(`signal detector a11y ${theme}`, async ({ page }) => {
    await useTheme(page, theme);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/signal-detector');
    await page.getByRole('button', { name: 'Missing stop loss' }).click();
    await expect(page.getByRole('meter', { name: 'Credibility score' })).toBeVisible();
    await settle(page);
    const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
    const serious = results.violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
    const summary = serious.map((v) => `${v.id}: ${v.help} → ${v.nodes.map((n) => n.target.join(' ')).slice(0, 3).join(' | ')}`);
    expect(summary, summary.join('\n')).toEqual([]);
  });
}
