import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { SignalDetectorPage } from '@/features/signalDetector/SignalDetectorPage';
import { renderWithProviders } from '@/test/render';
import { AR } from './ar';
import { formatDateTime, formatPips } from './format';
import { tr, trx, useTranslationsReady } from './i18n';

vi.mock('@/services/config', async (original) => {
  const actual = await original<{ config: object }>();
  return { ...actual, config: { ...actual.config, dataSource: 'api' } };
});

const KEY = 'ata.signals.lang.v1';

/** The part of the app shell that turns translation on. */
function InShell({ children }: { children: () => React.ReactNode }) {
  return useTranslationsReady() ? <div data-testid="ready">{children()}</div> : null;
}

describe('page translations', () => {
  beforeEach(() => localStorage.setItem(KEY, JSON.stringify('ar')));

  it('shows Arabic inside the app and English outside it', async () => {
    expect(tr('Try again')).toBe('Try again');
    renderWithProviders(<InShell>{() => tr('Something went wrong. Please try again.')}</InShell>);
    expect(await screen.findByText('حدث خطأ. جرّب مرة أخرى.')).toBeInTheDocument();
  });

  it('fills in values, keeps an unknown text as it is, and writes dates with Arabic months and Latin digits', async () => {
    renderWithProviders(<InShell>{() => [tr('{0} pips', [5]), tr('No such text {0}', ['x']), formatPips(0.5, 0.1), formatDateTime(Date.UTC(2026, 11, 29, 16, 37), 'UTC'), trx('Enter {0}.', [<b key="b">X</b>])].map((t, i) => <p key={i}>{t}</p>)}</InShell>);
    const text = (await screen.findByTestId('ready')).textContent;
    expect(text).toContain('5 نقطة');
    expect(text).toContain('No such text x');
    expect(text).toContain('5.0 نقطة');
    expect(text).toMatch(/29 كانون الأول.*16:37/);
    expect(text).toContain('أدخل X.');
  });

  it('shows the signal detector’s result in the page’s language', async () => {
    const user = userEvent.setup();
    renderWithProviders(<InShell>{() => <SignalDetectorPage />}</InShell>);
    const sample = await screen.findByRole('button', { name: 'توصية جيدة 1:3' });
    await waitFor(() => expect(sample).toBeEnabled(), { timeout: 3000 });
    await user.click(sample);
    const verdict = await screen.findByText('إعداد احترافي', {}, { timeout: 3000 });
    expect(verdict.closest('[dir]')).toHaveAttribute('dir', 'rtl');
    expect(screen.getByRole('region', { name: 'علامات التحذير' })).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'الشرح المبني على الأرقام' })).toBeInTheDocument();
  });

  it('keeps every placeholder a translation uses in the English text', () => {
    const wrong = Object.entries(AR).filter(([en, ar]) => (ar.match(/\{\d\}/g) ?? []).some((p) => !en.includes(p)));
    expect(wrong).toEqual([]);
  });
});
