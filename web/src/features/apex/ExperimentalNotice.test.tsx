import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ExperimentalNotice } from './ExperimentalNotice';

describe('ExperimentalNotice', () => {
  it('shows the notice in Arabic and in English', () => {
    const { rerender } = render(<ExperimentalNotice lang="ar" />);
    expect(screen.getByRole('note')).toHaveTextContent('إشارات تجريبية');
    rerender(<ExperimentalNotice lang="en" />);
    expect(screen.getByRole('note')).toHaveTextContent('Experimental signals');
  });
});
