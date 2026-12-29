import type { SignalDetectorService } from '../types';
import { simulateRequest } from './scenario';

const DISCLAIMER = 'Educational risk analysis only, not financial advice.';

/** Demo mode: no network call; the built-in TypeScript parser and deterministic audit engine run locally. */
export function demoSignalDetector(): SignalDetectorService {
  return {
    reader: 'rules',
    async audit(text, options) {
      // Loaded on first use, so the detector stays out of the startup bundle.
      const [{ auditSignal, extractSignal, SIGNAL_MAX_CHARS }] = await Promise.all([
        import('@/domain/signalDetector'),
        simulateRequest(options?.signal),
      ]);
      const livePrice = options?.livePrice ?? null;
      const extraction = extractSignal(text.trim().slice(0, SIGNAL_MAX_CHARS));
      const audit = auditSignal(extraction, livePrice);
      return {
        audit,
        meta: {
          method: 'rules',
          model: null,
          note: null,
          livePriceSource: livePrice !== null ? 'request' : null,
          livePriceAt: null,
        },
        disclaimer: DISCLAIMER,
      };
    },
  };
}
