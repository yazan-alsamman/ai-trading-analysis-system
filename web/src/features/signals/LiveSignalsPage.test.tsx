import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ApexSetup } from '@/domain/apex';
import type { AssistantMessage } from '@/domain/assistant';
import { createDemoServices } from '@/services/demo';
import { ApiError } from '@/services/errors';
import type { Services } from '@/services/types';
import { renderWithProviders } from '@/test/render';
import { SignalsPage } from './SignalsPage';

const T = '2026-12-30T00:30:00Z';
const setup = (patch: Partial<ApexSetup> = {}): ApexSetup => ({
  advisory: '', setup_id: 'live_0', symbol: 'XAUUSD', pillar: 'P03_Round50_AI', pillar_title_en: null, pillar_title_ar: null, magic: null,
  direction: 'buy', state: 'partial_be', locked: false, entry_price: 3641.04, initial_sl: 3616.04, current_sl: 3616.04, sl_dist: 25, tp_price: null,
  partial_tp1_price: null, multi_tp: null, percentile_score: 0.89, threshold: 0.72, conviction_mult: 1, sl_taper_applied: false, shap_why: null,
  explanation_ar: null, explanation_en: null, context: {}, updates: [{ kind: 'tp1_partial_closed', ts: T }], realized_r: null, net_pnl_usd: null,
  slippage_pts: null, exit_price: null, exit_reason: null, opened_at: T, closed_at: null, created_at: T, updated_at: T, personal_plan: null, ...patch,
});
const summary = { trades: 1, wins: 0, losses: 1, win_rate_pct: 0, profit_factor: null, total_r: -1, mean_r: -1, net_pnl_usd: -25 };

function services() {
  const base = createDemoServices(() => null);
  let push: ((e: 'setup' | 'radar' | 'heartbeat') => void) | null = null;
  const open = vi.fn().mockResolvedValue({ advisory: '', entitled: true, subscription_required: true, items: [setup()], total: 1, limit: 50, offset: 0 });
  const reply = vi.fn().mockImplementation(() => Promise.resolve({ id: String(Math.random()), content: 'ok', createdAt: 0, provider: 'remote', contextUsed: [] }));
  const svc: Services = {
    ...base,
    source: 'api',
    assistant: { describe: () => ({ provider: 'remote', label: 'AI model', description: '' }), reply },
    apex: {
      ...base.apex,
      subscribe: (fn) => {
        push = fn;
        return () => undefined;
      },
      overview: vi.fn().mockResolvedValue({ entitled: true, heartbeat_stale: false, last_heartbeat_at: T }),
      openSetups: open,
      closedSetups: vi.fn().mockResolvedValue({ advisory: '', items: [setup({ setup_id: 'c1', state: 'closed', realized_r: -1, exit_price: 3616.04, exit_reason: 'sl', closed_at: T })], total: 1, limit: 50, offset: 0, summary }),
      radar: vi.fn().mockRejectedValue(new ApiError('forbidden', 'Active signals subscription required', { status: 403 })),
    },
  };
  return { svc, open, reply, subscribed: () => push !== null, push: () => push?.('setup') };
}

describe('Signals (backend mode)', () => {
  beforeEach(() => window.localStorage.clear());

  it('lists the engine’s open signals in plain words and re-reads them when the server pushes', async () => {
    const s = services();
    const { container } = renderWithProviders(<SignalsPage />, { services: s.svc, route: '/signals' });
    expect(await screen.findByText('اختراق مستوى 50$')).toBeInTheDocument();
    expect(screen.getByText('تحقق الهدف الأول والوقف عند الدخول')).toBeInTheDocument();
    expect(screen.getByRole('note')).toHaveTextContent('إشارات تجريبية');
    expect(container.textContent).not.toMatch(/P03_|partial_be|tp1_partial_closed/);
    // The page subscribes only once the server has said the reader is entitled.
    await waitFor(() => expect(s.subscribed()).toBe(true));
    const before = s.open.mock.calls.length;
    act(() => s.push());
    await waitFor(() => expect(s.open.mock.calls.length).toBe(before + 1));
  });

  it('keeps the sign on the left of a result in Arabic', async () => {
    renderWithProviders(<SignalsPage />, { services: services().svc, route: '/signals?tab=results' });
    const cell = within(await screen.findByRole('table')).getByText('−1.00R');
    expect(cell).toHaveAttribute('dir', 'ltr');
  });

  it('says a subscription is needed instead of reporting a failure', async () => {
    renderWithProviders(<SignalsPage />, { services: services().svc, route: '/signals?tab=radar' });
    expect(await screen.findByText('هذا القسم للمشتركين')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('asks about the chosen signal, and every ready question is sent, not only the first', async () => {
    const user = userEvent.setup();
    const s = services();
    renderWithProviders(<SignalsPage />, { services: s.svc, route: '/signals' });
    await user.click(await screen.findByRole('button', { name: 'اسأل عن هذه الإشارة' }));
    await user.click(await screen.findByRole('button', { name: 'لماذا ظهرت هذه الإشارة؟' }));
    await waitFor(() => expect(s.reply).toHaveBeenCalledTimes(1));
    await user.click(await screen.findByRole('button', { name: 'ما الحجم والهدف المناسبان لحسابي؟' }));
    await waitFor(() => expect(s.reply).toHaveBeenCalledTimes(2));
    const thread = s.reply.mock.calls.at(-1)?.[0] as AssistantMessage[];
    expect(thread.at(-1)).toMatchObject({ role: 'user', focus: { apexSetupId: 'live_0' } });
  });

  it('shows open exposure summary, hides unmapped raw feature codes, and exposes MT5 copy button', async () => {
    const s = services();
    s.open.mockResolvedValue({
      advisory: '',
      entitled: true,
      subscription_required: true,
      items: [
        setup({
          shap_why: {
            top_positive: [
              { feature: 'ret_15m', label_ar: 'الزخم قصير المدى', contribution: 0.2 },
              { feature: 'xyz_internal_secret_gate', contribution: 0.15 },
            ],
            top_negative: [],
          },
        }),
      ],
      total: 1,
      limit: 50,
      offset: 0,
    });
    const { container } = renderWithProviders(<SignalsPage />, { services: s.svc, route: '/signals' });
    expect(await screen.findByRole('region', { name: 'ملخص الصفقات المفتوحة' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'نسخ لـ MT5' })).toBeInTheDocument();
    expect(container.textContent).not.toContain('xyz_internal_secret_gate');
  });
});
