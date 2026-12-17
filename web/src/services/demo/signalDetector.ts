import type { SignalDetectorService } from '../types';
import { simulateRequest } from './scenario';

/** Demo mode: no model is called; the built-in rules read the message. */
export function demoSignalDetector(): SignalDetectorService {
  return {
    reader: 'rules',
    async extract(text, options) {
      // Loaded on first use, so the detector stays out of the startup bundle.
      const [{ extractSignal, SIGNAL_MAX_CHARS }] = await Promise.all([import('@/domain/signalDetector'), simulateRequest(options?.signal)]);
      return { extraction: extractSignal(text.trim().slice(0, SIGNAL_MAX_CHARS)), method: 'rules', model: null, note: null };
    },
  };
}
