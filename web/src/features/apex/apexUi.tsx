import { Lock, TrendingDown, TrendingUp } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { Badge } from '@/components/ui/Badge';
import { cn } from '@/lib/cn';
import type { UiLang } from './apexText';

/** Figures keep their left-to-right order inside Arabic text ("+2.00R", never "2.00R+"). */
export function Num({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span dir="ltr" className={cn('num inline-block', className)}>
      {children}
    </span>
  );
}

export function SideBadge({ direction, lang }: { direction: string; lang: UiLang }) {
  const buy = direction === 'buy';
  const Icon = buy ? TrendingUp : TrendingDown;
  return (
    <Badge tone={buy ? 'up' : 'down'}>
      <Icon aria-hidden className="size-3" />
      {buy ? (lang === 'ar' ? 'شراء' : 'Buy') : lang === 'ar' ? 'بيع' : 'Sell'}
    </Badge>
  );
}

export function LanguageSwitch({ lang, onChange }: { lang: UiLang; onChange: (lang: UiLang) => void }) {
  const ar = lang === 'ar';
  return (
    <button
      type="button"
      lang={ar ? 'en' : 'ar'}
      onClick={() => onChange(ar ? 'en' : 'ar')}
      className="inline-flex h-8 shrink-0 items-center rounded-md px-2 text-sm font-medium text-fg-2 hover:bg-hover hover:text-fg"
    >
      {ar ? 'English' : 'العربية'}
    </button>
  );
}

/** Shown instead of a "could not load" error when the server says the feature needs a subscription. */
export function SubscriptionNotice({ lang }: { lang: UiLang }) {
  const ar = lang === 'ar';
  return (
    <div role="status" className="flex flex-col items-center gap-2 px-4 py-8 text-center">
      <Lock aria-hidden className="size-5 text-warning" />
      <p className="text-sm font-medium text-fg">{ar ? 'هذا القسم للمشتركين' : 'For subscribers'}</p>
      <p className="max-w-sm text-sm text-fg-2">
        {ar ? 'تحتاج خطة تتضمن الإشارات. تجد الخطط في صفحات الخبراء.' : 'You need a plan that includes signals. Plans are on the experts’ pages.'}
      </p>
      <Link to="/community/experts" className="text-sm font-medium text-accent underline underline-offset-2">
        {ar ? 'عرض الخطط' : 'View plans'}
      </Link>
    </div>
  );
}
