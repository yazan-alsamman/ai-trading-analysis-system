import { UserMinus } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { usePreferences, useServices, useToast } from '@/app/contexts';
import { Button } from '@/components/ui/Button';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, Loading, SkeletonRows } from '@/components/ui/StateViews';
import type { FollowEntry } from '@/domain/social';
import { tr, trx } from '@/lib/i18n';
import { useResource, type Resource } from '@/hooks/useResource';
import { formatDate } from '@/lib/format';
import { userMessage } from '@/services/errors';
import { RoleBadge } from './socialUi';

function FollowList({
  title,
  res,
  empty,
  sinceLabel,
  onUnfollow,
}: {
  title: string;
  res: Resource<FollowEntry[]>;
  empty: { title: string; description: string };
  sinceLabel: string;
  onUnfollow?: (entry: FollowEntry) => Promise<void>;
}) {
  const { timeZone } = usePreferences();
  const [busyId, setBusyId] = useState<string | null>(null);

  return (
    <Panel title={title} meta={res.data && <span>{res.data.length}</span>} flush>
      {res.status === 'loading' ? (
        <Loading label={tr('Loading {0}', [title.toLowerCase()])}>
          <SkeletonRows rows={3} className="p-4" />
        </Loading>
      ) : res.status === 'error' && !res.data ? (
        <ErrorState error={res.error} onRetry={res.reload} compact />
      ) : !res.data?.length ? (
        <EmptyState title={empty.title} description={empty.description} compact />
      ) : (
        <ul className="divide-y divide-line">
          {res.data.map((entry) => (
            <li key={entry.user.id} className="flex flex-wrap items-center gap-3 px-4 py-2.5">
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-2 text-sm">
                  <Link to={`/community/people/${entry.user.id}`} className="font-medium text-fg underline-offset-2 hover:underline">
                    {entry.user.name}
                  </Link>
                  <RoleBadge role={entry.user.role} />
                </p>
                <p className="text-xs text-fg-3">
                  {tr(sinceLabel)} {formatDate(entry.since, timeZone)}
                </p>
              </div>
              {onUnfollow && (
                <Button
                  size="sm"
                  variant="ghost"
                  icon={UserMinus}
                  loading={busyId === entry.user.id}
                  onClick={() => {
                    setBusyId(entry.user.id);
                    void onUnfollow(entry).finally(() => setBusyId(null));
                  }}
                >{tr('Unfollow')}</Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

/** Who you follow and who follows you (backend: /me/following, /me/followers). */
export function PeoplePage() {
  const services = useServices();
  const { notify } = useToast();
  const following = useResource('following', (signal) => services.social.following({ signal }));
  const followers = useResource('followers', (signal) => services.social.followers({ signal }));

  const unfollow = async (entry: FollowEntry) => {
    try {
      await services.social.unfollow(entry.user.id);
      following.setData((list) => (list ?? []).filter((x) => x.user.id !== entry.user.id));
      notify(tr('You no longer follow {0}.', [entry.user.name]), 'info');
    } catch (e) {
      notify(userMessage(e), 'danger');
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-fg-2">{trx('Follow analysts and experts from their profile to see their posts under {0} and be notified when they publish.', [<span className="text-fg">{tr('Posts → Following')}</span>])}</p>
      <div className="grid gap-4 lg:grid-cols-2">
        <FollowList
          title={tr('Following')}
          res={following}
          sinceLabel="Following since"
          empty={{ title: tr('You do not follow anyone yet'), description: tr('Open an author’s name on a post to see their profile and follow them.') }}
          onUnfollow={unfollow}
        />
        <FollowList
          title={tr('Followers')}
          res={followers}
          sinceLabel="Follows you since"
          empty={{ title: tr('No followers yet'), description: tr('Analysts and experts can be followed by other members.') }}
        />
      </div>
    </div>
  );
}
