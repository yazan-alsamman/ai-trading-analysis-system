import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { createDemoServices } from '@/services/demo';
import { ApiError } from '@/services/errors';
import type { Services, SignalAuditResult } from '@/services/types';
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

function makeApiServices(audit: Services['signalDetector']['audit']): Services {
  const base = createDemoServices(() => null);
  return {
    ...base,
    source: 'api',
    signalDetector: { reader: 'model', audit },
  };
}

const SAMPLE_SERVER_RESULT: SignalAuditResult = {
  audit: {
    extraction: {
      symbol: 'XAUUSD',
      direction: 'BUY',
      entry_price: 4120,
      entry_zone: null,
      stop_loss: 4118,
      take_profits: [4126],
      has_open_or_trailing_sl: false,
      hype_phrases: [],
      is_pure_advertisement: false,
    },
    metrics: {
      entryReference: 4120,
      entrySource: 'entry',
      slPoints: 200,
      tp1Points: 600,
      riskRewardRatio: 3,
      riskRewardFormatted: '1 : 3.00',
      livePrice: 4120.5,
      livePriceDeviation: -0.5,
      livePriceDeviationPoints: 50,
    },
    flags: [],
    credibilityScore: 100,
    verdict: 'PROFESSIONAL_SETUP',
    explanation: {
      en: 'Professional setup: credibility score 100 out of 100.',
      ar: 'إعداد احترافي: درجة المصداقية 100 من 100.',
    },
  },
  meta: {
    method: 'model',
    model: 'gemini-2.5-flash',
    note: null,
    livePriceSource: 'market',
    livePriceAt: Date.parse('2026-12-28T14:05:00Z'),
  },
  disclaimer: 'Educational risk analysis only, not financial advice.',
};

describe('Signal BS Detector page (api service metadata & errors)', () => {
  it('shows model method, platform market live-price source with timestamp, and passes livePrice: null', async () => {
    const user = userEvent.setup();
    const auditMock = vi.fn().mockResolvedValue(SAMPLE_SERVER_RESULT);
    renderWithProviders(<SignalDetectorPage />, { services: makeApiServices(auditMock) });

    await user.type(screen.getByLabelText('Signal message'), 'XAUUSD BUY @ 4120 SL 4118 TP1 4126');
    await user.click(screen.getByRole('button', { name: 'Audit signal' }));

    expect(await screen.findByText('Read by the model (gemini-2.5-flash)')).toBeInTheDocument();
    expect(screen.getByText(/platform market \(28 Dec/i)).toBeInTheDocument();
    expect(auditMock).toHaveBeenCalledWith(
      'XAUUSD BUY @ 4120 SL 4118 TP1 4126',
      expect.objectContaining({ livePrice: null }),
    );
  });

  it('shows rules method, meta.note, and null live-price source when the server falls back to rules', async () => {
    const user = userEvent.setup();
    const rulesResult: SignalAuditResult = {
      ...SAMPLE_SERVER_RESULT,
      meta: {
        method: 'rules',
        model: 'gemini-2.5-flash',
        note: 'The daily AI quota is used up. The built-in rules read the message.',
        livePriceSource: null,
        livePriceAt: null,
      },
    };
    renderWithProviders(<SignalDetectorPage />, { services: makeApiServices(vi.fn().mockResolvedValue(rulesResult)) });

    await user.type(screen.getByLabelText('Signal message'), 'EURUSD BUY 1.1000 SL 1.0950 TP 1.1100');
    await user.click(screen.getByRole('button', { name: 'Audit signal' }));

    expect(await screen.findByText('Read by rules')).toBeInTheDocument();
    expect(screen.getByText('The daily AI quota is used up. The built-in rules read the message.')).toBeInTheDocument();
    expect(screen.getByText(/none \(stale-entry check skipped\)/i)).toBeInTheDocument();
  });

  it('displays server 422 field validation errors cleanly', async () => {
    const user = userEvent.setup();
    const err = new ApiError('validation', 'Some fields need attention.', {
      status: 422,
      fieldErrors: { text: ['the signal text is empty'] },
    });
    renderWithProviders(<SignalDetectorPage />, { services: makeApiServices(vi.fn().mockRejectedValue(err)) });

    await user.type(screen.getByLabelText('Signal message'), 'x');
    await user.click(screen.getByRole('button', { name: 'Audit signal' }));

    expect(await screen.findByText('the signal text is empty')).toBeInTheDocument();
  });
});
