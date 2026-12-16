import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { renderWithProviders } from '@/test/render';
import { SignalDetectorPage } from './SignalDetectorPage';

describe('Signal BS Detector page (demo services)', () => {
  it('audits the 800-pt SL vs 15-pt TP preset: meter, verdict, RR bar, live deviation, and red flags', async () => {
    const user = userEvent.setup();
    renderWithProviders(<SignalDetectorPage />);
    const sample = screen.getByRole('button', { name: '800-pt SL vs 15-pt TP trap' });
    await waitFor(() => expect(sample).toBeEnabled(), { timeout: 3000 });
    await user.click(sample);

    const meter = await screen.findByRole('meter', { name: 'Credibility score' }, { timeout: 3000 });
    expect(meter).toHaveAttribute('aria-valuenow', '25');
    expect(screen.getByText('Likely a misleading trap')).toBeInTheDocument();
    expect(screen.getAllByText('800 pts').length).toBeGreaterThan(0);
    expect(screen.getAllByText('15 pts').length).toBeGreaterThan(0);
    expect(screen.getAllByText('1 : 0.02').length).toBeGreaterThan(0);

    const flags = within(screen.getByRole('region', { name: 'Red flags' }));
    expect(flags.getByText('Poor Risk-to-Reward Trap')).toBeInTheDocument();
    expect(flags.getByText('Excessively Wide Stop Loss Designed to Pad Win Rate')).toBeInTheDocument();
    expect(screen.getByText('Educational risk analysis only, not financial advice.')).toBeInTheDocument();
  });

  it('switches the verdict and explanation output to Arabic RTL (dir="rtl")', async () => {
    const user = userEvent.setup();
    renderWithProviders(<SignalDetectorPage />);
    const sample = screen.getByRole('button', { name: 'Pro 1:3 RR setup' });
    await waitFor(() => expect(sample).toBeEnabled(), { timeout: 3000 });
    await user.click(sample);

    expect(await screen.findByText('Professional setup', {}, { timeout: 3000 })).toBeInTheDocument();
    expect(screen.getAllByText('1 : 3.00').length).toBeGreaterThan(0);

    await user.click(screen.getByRole('radio', { name: 'العربية' }));
    const verdict = screen.getByText('إعداد احترافي');
    expect(verdict.closest('[dir]')).toHaveAttribute('dir', 'rtl');
    expect(verdict.closest('[lang]')).toHaveAttribute('lang', 'ar');
    expect(screen.getByRole('region', { name: 'علامات التحذير' })).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'الشرح المبني على الأرقام' })).toBeInTheDocument();
  });

  it('flags a pasted message with no stop loss as Critical (-40)', async () => {
    const user = userEvent.setup();
    renderWithProviders(<SignalDetectorPage />);
    await user.type(screen.getByLabelText('Signal message'), 'BUY GOLD 4120 TP 4126 SL open');
    await user.click(screen.getByRole('button', { name: 'Audit signal' }));

    const flags = within(await screen.findByRole('region', { name: 'Red flags' }, { timeout: 3000 }));
    expect(flags.getByText('No Stop Loss — Unlimited Account Risk')).toBeInTheDocument();
    expect(Number(screen.getByRole('meter', { name: 'Credibility score' }).getAttribute('aria-valuenow'))).toBeLessThanOrEqual(60);
    expect(screen.queryByText('Professional setup')).toBeNull();
  });

  it('audits the Pure VIP scam ad preset to score 0 and LIKELY_BS_TRAP', async () => {
    const user = userEvent.setup();
    renderWithProviders(<SignalDetectorPage />);
    const sample = screen.getByRole('button', { name: 'Pure VIP scam ad' });
    await waitFor(() => expect(sample).toBeEnabled(), { timeout: 3000 });
    await user.click(sample);

    const meter = await screen.findByRole('meter', { name: 'Credibility score' }, { timeout: 3000 });
    expect(meter).toHaveAttribute('aria-valuenow', '0');
    expect(screen.getByText('Likely a misleading trap')).toBeInTheDocument();
    const flags = within(screen.getByRole('region', { name: 'Red flags' }));
    expect(flags.getByText('Pure Promotional Advertisement')).toBeInTheDocument();
  });
});
