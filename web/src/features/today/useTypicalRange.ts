import { useServices } from '@/app/contexts';
import type { VolatilityToday } from '@/domain/aiInsights';
import type { InstrumentSymbol } from '@/domain/instruments';
import { useResource, type Resource } from '@/hooks/useResource';

/** Today's typical high-to-low range of an instrument, or null when the backend does not know the instrument. */
export function useTypicalRange(symbol: InstrumentSymbol): Resource<VolatilityToday | null> {
  const services = useServices();
  return useResource(`typical-range:${symbol}`, async (signal) => {
    const all = await services.instruments.list({ signal });
    const inst = all.find((i) => i.isActive && i.symbol.replace('/', '').toUpperCase() === symbol);
    return inst ? services.aiInsights.volatilityToday(inst.id, { signal }) : null;
  });
}
