import { BadgeCheck } from 'lucide-react';
import { useAuth } from '@/app/contexts';
import { Page, PageHeader } from '@/components/ui/Panel';
import { EmptyState } from '@/components/ui/StateViews';
import { hasExpertStudio } from '@/domain/user';
import { usePageTitle } from '@/hooks/usePageTitle';
import { ExpertStudioSection } from '@/features/settings/ExpertStudioSection';

/**
 * The expert's own workspace (backend: /me/expert-profile, /me/plans, /me/earnings).
 * The server refuses these to every role but expert; this guard only keeps
 * other roles from seeing an empty studio when they open the URL directly.
 */
export function ExpertStudioPage() {
  usePageTitle('Expert studio');
  const { session } = useAuth();
  if (!hasExpertStudio(session?.user.role))
    return (
      <Page width="reading">
        <EmptyState
          icon={BadgeCheck}
          title="Experts only"
          description="The expert studio is where experts manage their public profile, subscription plans and earnings. Your account does not have the expert role."
        />
      </Page>
    );
  return (
    <Page width="reading">
      <PageHeader
        title="Expert studio"
        description="Your public expert profile, the subscription plans you offer and what they have earned. Subscribers see your profile and plans in Community → Experts."
      />
      <ExpertStudioSection />
    </Page>
  );
}
