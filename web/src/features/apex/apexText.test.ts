import { describe, expect, it } from 'vitest';
import { exitText, stateText, strategyTitle, updateText } from './apexText';

describe('names for engine codes', () => {
  it('translates known codes and keeps unknown ones readable', () => {
    expect(strategyTitle('P03_Round50_AI', 'en')).toBe('Round $50 level');
    expect(strategyTitle('P01_Donchian55_AI', 'en')).toBe('Donchian55');
    expect(stateText('trailing', 'ar')).toBe('الوقف يلحق السعر');
    expect(updateText('some_new_kind', 'en')).toBe('Some new kind');
    expect(exitText('sl', 'ar')).toBe('الوقف');
    expect(exitText(null, 'ar')).toBe('—');
  });
});
