import { BadgeCheck, ChartNoAxesCombined, Heart, ShieldCheck, type LucideIcon } from 'lucide-react';
import { useState } from 'react';
import { useServices, useToast } from '@/app/contexts';
import { Badge, type BadgeTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { Field, FormError, Input, Select, Textarea } from '@/components/ui/Form';
import type { Post } from '@/domain/community';
import type { PostDirection, PostVisibility, ReportTarget } from '@/domain/social';
import { canPostToSubscribers, ROLE_LABELS, type UserRole } from '@/domain/user';
import { tr } from '@/lib/i18n';
import { cn } from '@/lib/cn';
import { userMessage } from '@/services/errors';
import { POST_MAX } from './schemas';
import { DIRECTION_LABELS, VISIBILITY_LABELS, visibilityOptions } from './socialFormat';

/* Backend community controls (docs/news-posts.md). Rendered in API mode only. */

const DIRECTION_TONE: Record<PostDirection, BadgeTone> = { bullish: 'up', bearish: 'down', neutral: 'neutral' };

export function DirectionBadge({ direction }: { direction: PostDirection }) {
  return <Badge tone={DIRECTION_TONE[direction]}>{DIRECTION_LABELS[direction]}</Badge>;
}

/** Roles that get a badge next to their name. Traders, the default role, get none, so analysts and experts stand out. */
const ROLE_BADGE: Partial<Record<UserRole, { tone: BadgeTone; icon: LucideIcon; title: string }>> = {
  expert: { tone: 'accent', icon: BadgeCheck, title: 'Expert: publishes analysis and offers subscription plans' },
  analyst: { tone: 'info', icon: ChartNoAxesCombined, title: 'Analyst: publishes analysis and public strategies' },
  admin: { tone: 'warning', icon: ShieldCheck, title: 'Platform administrator' },
};

/** The author's role next to their name in the community. */
export function RoleBadge({ role }: { role: UserRole }) {
  const badge = ROLE_BADGE[role];
  if (!badge) return null;
  const Icon = badge.icon;
  return (
    <Badge tone={badge.tone} title={badge.title}>
      <Icon aria-hidden className="size-3" />
      {tr(ROLE_LABELS[role])}
    </Badge>
  );
}

/** Like toggle: optimistic, reverted on error; the server's answer is authoritative. */
export function LikeButton({ post, onChange }: { post: Post; onChange: (state: { liked: boolean; likes: number }) => void }) {
  const services = useServices();
  const { notify } = useToast();
  const [busy, setBusy] = useState(false);
  const liked = post.likedByMe === true;
  const likes = post.likes ?? 0;

  const toggle = async () => {
    if (busy) return;
    setBusy(true);
    const previous = { liked, likes };
    onChange({ liked: !liked, likes: Math.max(0, likes + (liked ? -1 : 1)) });
    try {
      onChange(liked ? await services.social.unlikePost(post.id) : await services.social.likePost(post.id));
    } catch (e) {
      onChange(previous);
      notify(userMessage(e), 'danger');
    } finally {
      setBusy(false);
    }
  };

  return (
    <button
      type="button"
      aria-pressed={liked}
      aria-label={liked ? tr('Unlike ({0} likes)', [likes]) : tr('Like ({0} likes)', [likes])}
      onClick={() => void toggle()}
      disabled={busy || post.status === 'hidden'}
      className={cn(
        'inline-flex h-8 items-center gap-1.5 rounded-md px-2.5 text-sm font-medium transition-colors hover:bg-hover disabled:cursor-not-allowed disabled:opacity-60',
        liked ? 'text-down' : 'text-fg-2',
      )}
    >
      <Heart aria-hidden className={cn('size-4', liked && 'fill-current')} />
      <span className="num">{likes}</span>
    </button>
  );
}

/** Report content to the moderators (POST /reports: 3–500 characters). */
export function ReportDialog({ target, targetId, open, onClose }: { target: ReportTarget; targetId: string | null; open: boolean; onClose: () => void }) {
  const services = useServices();
  const { notify } = useToast();
  const [reason, setReason] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const formId = `report-${target}-form`;

  const close = () => {
    setReason('');
    setError(null);
    onClose();
  };

  const submit = async () => {
    const text = reason.trim();
    if (text.length < 3 || text.length > 500) return setError(tr('Describe the problem in 3 to 500 characters.'));
    if (!targetId) return;
    setBusy(true);
    setError(null);
    try {
      await services.social.report(target, targetId, text);
      notify(tr('Report sent to the moderators. Thank you.'), 'success');
      close();
    } catch (e) {
      setError(userMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open={open}
      onClose={close}
      title={tr('Report {0}', [target])}
      description={tr('Moderators review every report. Reporting the same content twice keeps your first report.')}
      size="sm"
      footer={
        <>
          <Button onClick={close} disabled={busy}>{tr('Cancel')}</Button>
          <Button variant="primary" type="submit" form={formId} loading={busy}>{tr('Send report')}</Button>
        </>
      }
    >
      <form
        id={formId}
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
        className="flex flex-col gap-3"
      >
        <FormError message={error} />
        <Field label={tr('Reason')} hint={tr('For example: spam, pump and dump, abusive language.')}>
          {({ id, describedBy, invalid }) => (
            <Textarea id={id} aria-describedby={describedBy} invalid={invalid} rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
          )}
        </Field>
      </form>
    </Dialog>
  );
}

/** Edit a post (PATCH /posts/{id}): the author within 24 hours, or an admin — the server decides (`can_edit`). */
export function EditPostDialog({ post, onClose, onSaved }: { post: Post | null; onClose: () => void; onSaved: (post: Post) => void }) {
  const services = useServices();
  const { notify } = useToast();
  const [draft, setDraft] = useState({ title: '', body: '', direction: '' as PostDirection | '', visibility: 'public' as PostVisibility });
  const [loadedId, setLoadedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (post && post.id !== loadedId) {
    setLoadedId(post.id);
    setDraft({ title: post.title ?? '', body: post.body, direction: post.direction ?? '', visibility: post.visibility ?? 'public' });
    setError(null);
  }

  const submit = async () => {
    if (!post) return;
    const title = draft.title.trim();
    const body = draft.body.trim();
    if (!title || title.length > 140) return setError(tr('The title needs 1 to 140 characters.'));
    if (body.length < 10 || body.length > POST_MAX) return setError(tr('The post needs 10 to {0} characters.', [POST_MAX]));
    setBusy(true);
    setError(null);
    try {
      // Visibility is sent only when changed: the server re-checks it against the author's current role.
      const visibility = draft.visibility !== (post.visibility ?? 'public') ? { visibility: draft.visibility } : {};
      onSaved(await services.social.updatePost(post.id, { title, body, direction: draft.direction || null, ...visibility }));
      notify(tr('Post updated.'), 'success');
      onClose();
    } catch (e) {
      setError(userMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open={post !== null}
      onClose={onClose}
      title={tr('Edit post')}
      description={tr('Posts can be edited within 24 hours of publishing.')}
      footer={
        <>
          <Button onClick={onClose} disabled={busy}>{tr('Cancel')}</Button>
          <Button variant="primary" type="submit" form="edit-post-form" loading={busy}>{tr('Save changes')}</Button>
        </>
      }
    >
      <form
        id="edit-post-form"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
        className="flex flex-col gap-4"
      >
        <FormError message={error} />
        <Field label={tr('Title')}>
          {({ id, describedBy }) => <Input id={id} aria-describedby={describedBy} maxLength={140} value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} />}
        </Field>
        <Field label={tr('Post')}>
          {({ id, describedBy }) => <Textarea id={id} aria-describedby={describedBy} rows={5} value={draft.body} onChange={(e) => setDraft({ ...draft, body: e.target.value })} />}
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={tr('Direction')} optional>
            {({ id, describedBy }) => (
              <Select id={id} aria-describedby={describedBy} value={draft.direction} onChange={(e) => setDraft({ ...draft, direction: e.target.value as PostDirection | '' })}>
                <option value="">{tr('None')}</option>
                {(Object.keys(DIRECTION_LABELS) as PostDirection[]).map((d) => (
                  <option key={d} value={d}>
                    {tr(DIRECTION_LABELS[d])}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label={tr('Visibility')} {...(post && canPostToSubscribers(post.author.role) ? { hint: tr('Subscribers only: people subscribed to one of the author’s plans.') } : {})}>
            {({ id, describedBy }) => (
              <Select id={id} aria-describedby={describedBy} value={draft.visibility} onChange={(e) => setDraft({ ...draft, visibility: e.target.value as PostVisibility })}>
                {visibilityOptions(post?.author.role, post?.visibility).map((v) => (
                  <option key={v} value={v}>
                    {tr(VISIBILITY_LABELS[v])}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        </div>
      </form>
    </Dialog>
  );
}
