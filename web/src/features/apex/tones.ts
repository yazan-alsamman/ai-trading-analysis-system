import type { BadgeTone } from '@/components/ui/Badge';
import type { ApexFitGrade } from '@/domain/apex';

export const FIT_TONE: Record<ApexFitGrade, BadgeTone> = { excellent: 'up', good: 'accent', caution: 'warning', skip: 'danger' };
export const STATE_TONE: Record<string, BadgeTone> = { signalled: 'info', open: 'accent', partial_be: 'up', trailing: 'up', closed: 'neutral' };
