import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { createDemoServices } from '@/services/demo';
import { ApiError } from '@/services/errors';
import type { Services } from '@/services/types';
import { renderWithProviders } from '@/test/render';
import { NewsSentimentPage } from './NewsSentimentPage';

function servicesWith(classify: Services['aiInsights']['classifyHeadlines']): Services {
  const base = createDemoServices(() => null);
  return { ...base, aiInsights: { ...base.aiInsights, classifyHeadlines: classify } };
}

describe('NewsSentimentPage', () => {
  it('classifies a typed headline and shows the label only, newest first', async () => {
    const classify = vi.fn((texts: string[]) =>
      Promise.resolve({ model: 'finbert-gold-v1', results: texts.map((text) => ({ text, label: text.includes('falls') ? ('negative' as const) : ('positive' as const), score: 0.99 })) }),
    );
    renderWithProviders(<NewsSentimentPage />, { services: servicesWith(classify) });
    const user = userEvent.setup();
    await user.type(screen.getByLabelText('Headline'), 'Gold rises as dollar weakens');
    await user.click(screen.getByRole('button', { name: 'Classify headline' }));
    expect(classify).toHaveBeenCalledWith(['Gold rises as dollar weakens']);
    expect(await screen.findByText('إيجابي للذهب')).toBeInTheDocument();
    expect(screen.getByText(/model finbert-gold-v1/)).toBeInTheDocument();
    expect(screen.queryByText(/%/)).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Gold falls to two-week low as Treasury yields climb' }));
    expect(await screen.findByText('سلبي للذهب')).toBeInTheDocument();
    expect(screen.getByText('Earlier in this session')).toBeInTheDocument();
  });

  it('disables the button for an empty headline and explains a 503', async () => {
    const classify = vi.fn(() => Promise.reject(new ApiError('server', 'off', { status: 503 })));
    renderWithProviders(<NewsSentimentPage />, { services: servicesWith(classify) });
    expect(screen.getByRole('button', { name: 'Classify headline' })).toBeDisabled();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText('Headline'), 'Gold steady');
    await user.click(screen.getByRole('button', { name: 'Classify headline' }));
    await waitFor(() => expect(classify).toHaveBeenCalled());
    expect(await screen.findByRole('alert')).toHaveTextContent('not available on the server');
  });
});
