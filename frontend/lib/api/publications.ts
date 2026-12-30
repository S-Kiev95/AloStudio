import { clientT } from "@/lib/i18n/client-t";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError } from "./errors";
import { apiFetch } from "./fetcher";

export type Network = "instagram" | "facebook_page" | string;

export type Channel = {
  id: number;
  network: Network;
  name: string | null;
  username: string | null;
  avatar_url: string | null;
  inbox_id: number | null;
  status: "active" | "reconnect";
  status_message: string | null;
};

export type MediaIn =
  | { media_id: number }
  | { type: "image" | "video"; url: string };

export type InstagramPostType = "feed" | "reels" | "story";

export type TikTokPrivacyLevel =
  | "PUBLIC_TO_EVERYONE"
  | "MUTUAL_FOLLOW_FRIENDS"
  | "FOLLOWER_OF_CREATOR"
  | "SELF_ONLY";

/** What the creator chose for a TikTok target (TikTok asks for every
 * choice to be made by hand: nothing comes preselected). */
export type TikTokSettings = {
  privacy_level: TikTokPrivacyLevel | null;
  allow_comment: boolean;
  allow_duet: boolean;
  allow_stitch: boolean;
  disclose: boolean;
  brand_organic: boolean;
  brand_content: boolean;
};

export type YouTubePrivacy = "public" | "unlisted" | "private";

/** A YouTube video's title, who can see it and whether it is made for kids
 * (the post's text is its description). */
export type YouTubeSettings = {
  title: string;
  privacy_status: YouTubePrivacy;
  made_for_kids: boolean;
  tags?: string[];
  /** YouTube's category id ("22" People & Blogs by default). */
  category_id?: string;
  /** One of the channel's playlists, or none. */
  playlist_id?: string | null;
  /** An image of the media library, set as the thumbnail after the upload. */
  thumbnail_media_id?: number | null;
};

export type TargetSettings = { post_type?: string } & Partial<TikTokSettings> &
  Partial<YouTubeSettings>;

/** `GET /channels/{id}/compose_info`: empty for networks that need nothing. */
export type ComposeInfo = {
  can_post?: boolean;
  message?: string | null;
  nickname?: string | null;
  username?: string | null;
  avatar_url?: string | null;
  privacy_level_options?: TikTokPrivacyLevel[];
  comment_disabled?: boolean;
  duet_disabled?: boolean;
  stitch_disabled?: boolean;
  max_video_post_duration_sec?: number | null;
  /** YouTube: the channel's playlists and the categories it can pick. */
  playlists?: { id: string; title: string | null }[];
  categories?: { id: string; title: string | null }[];
};

export type TargetIn = {
  channel_id: number;
  settings?: TargetSettings;
  content_override?: string | null;
};

export type PublicationIn = {
  content?: string | null;
  media?: MediaIn[];
  scheduled_for?: string | null;
  draft?: boolean;
  targets: TargetIn[];
};

export type PublicationPatchIn = Partial<PublicationIn>;

export type PublicationState =
  | "draft"
  | "scheduled"
  | "publishing"
  | "published"
  | "partially_published"
  | "failed";

export type TargetState = "pending" | "publishing" | "published" | "failed";

export type MetricName =
  | "views"
  | "reach"
  | "likes"
  | "comments"
  | "shares"
  | "saves"
  | "interactions"
  | "reposts"
  | "profile_visits"
  | "profile_activity"
  | "follows"
  | "replies"
  | "navigation"
  | "link_clicks"
  | "avg_watch_time_ms"
  | "watch_time_ms";

export type Metrics = Partial<Record<MetricName, number>>;

export type PublicationMedia = {
  type: "image" | "video";
  url: string;
  media_id?: number;
};

export type PublicationTarget = {
  id: number;
  channel: Channel;
  settings: TargetSettings;
  content_override: string | null;
  state: TargetState;
  external_id: string | null;
  permalink: string | null;
  error_code: string | null;
  error_message: string | null;
  attempts: number;
  published_at: string | null;
  metrics: Metrics;
  metrics_updated_at: string | null;
  metrics_error: string | null;
  /** Its comments can be read and answered from AloStudio (YouTube). */
  supports_comments?: boolean;
  /** Deleting the publication takes it down from this network too
   * (Instagram, Facebook); elsewhere the post stays up there. */
  supports_delete?: boolean;
  /** Problems after it went out (a YouTube thumbnail or playlist). */
  warnings?: string[];
};

/** A comment on a published video, read live from the network. */
export type PublicationComment = {
  id: string;
  author: string | null;
  author_avatar?: string | null;
  text: string;
  published_at: string | null;
  like_count: number;
  replies: PublicationComment[];
};

export type Publication = {
  id: number;
  account_id: number;
  content: string | null;
  media: PublicationMedia[];
  scheduled_for: string | null;
  state: PublicationState;
  created_by_id: number | null;
  published_at: string | null;
  created_at: string | null;
  updated_at: string | null;
  targets: PublicationTarget[];
};

export type ConnectionField = {
  name: string;
  label: string;
  help: string;
  secret: boolean;
};

export type NetworkOption = {
  network: string;
  label: string;
  configured: boolean;
  kind: "authorize" | "form";
  fields: ConnectionField[];
};

/** The account's own figures per day (not only what was published here). */
export type ActivityName =
  | "views"
  | "interactions"
  | "accounts_engaged"
  | "follows"
  | "unfollows"
  | "likes"
  | "comments"
  | "shares"
  | "saves"
  | "reposts"
  | "replies"
  | "profile_links_taps"
  /** YouTube: minutes watched, in milliseconds. */
  | "watch_time_ms";

export type AnalyticsSeriesPoint = {
  date: string;
  followers?: number;
  reach?: number;
} & Partial<Record<ActivityName, number>>;

/** ``{dimension value: n}``, e.g. ``{reels: 500, stories: 120}``. */
export type MetricSplit = Record<string, number>;

export type AudienceDimension = "country" | "city" | "age" | "gender";

export type Audience = Partial<
  Record<"followers" | "engaged", Partial<Record<AudienceDimension, MetricSplit>>>
>;

export type AnalyticsChannel = {
  channel: Channel;
  posts: number;
  metrics: Metrics;
  followers: number | null;
  followers_change: number | null;
  series: AnalyticsSeriesPoint[];
  /** Summed over the period; networks that don't report them leave them out. */
  activity?: Partial<Record<ActivityName, number>>;
  breakdowns?: Partial<
    Record<"views_by_surface" | "profile_taps_by_button" | "views_by_traffic_source", MetricSplit>
  >;
  audience?: Audience | null;
};

export type AnalyticsTopPost = {
  publication_id: number;
  target_id: number;
  channel: Channel | null;
  content: string;
  permalink: string | null;
  published_at: string | null;
  metrics: Metrics;
};

export type Analytics = {
  from: string;
  to: string;
  totals: { posts: number } & Metrics;
  /** Networks whose rules don't let their figures be added to another's. */
  not_in_totals?: string[];
  channels: AnalyticsChannel[];
  top_posts: AnalyticsTopPost[];
};

export type Signature = {
  id: number;
  content: string;
  auto_add: boolean;
  created_at: string | null;
  updated_at: string | null;
};

export type SignatureIn = {
  content: string;
  auto_add?: boolean;
};

export type SignaturePatchIn = {
  content?: string;
  auto_add?: boolean;
};

export type PublicationSetMedia =
  | { media_id: number; type: "image" | "video"; url: string }
  | { type: "image" | "video"; url: string };

export type PublicationSetTarget = {
  channel_id: number;
  channel: Channel | null;
  settings: TargetSettings;
  content_override: string | null;
};

export type PublicationSet = {
  id: number;
  name: string;
  content: string | null;
  media: PublicationSetMedia[];
  targets: PublicationSetTarget[];
  created_at: string | null;
  updated_at: string | null;
};

export type PublicationSetIn = {
  name: string;
  content?: string | null;
  media?: MediaIn[];
  targets: TargetIn[];
};

export type PublicationSetPatchIn = {
  name?: string;
  content?: string | null;
  media?: MediaIn[];
  targets?: TargetIn[];
};

export type AutopostMode = "publish" | "draft";

export type Autopost = {
  id: number;
  name: string;
  feed_url: string;
  mode: AutopostMode;
  active: boolean;
  start_with_latest: boolean;
  channel_ids: number[]; // vacío = todos los canales
  last_checked_at: string | null;
  last_error: string | null;
  created_at: string | null;
  updated_at: string | null;
};

export type AutopostIn = {
  name: string;
  feed_url: string;
  mode?: AutopostMode;
  active?: boolean;
  start_with_latest?: boolean;
  channel_ids?: number[];
};

export type AutopostPatchIn = Partial<AutopostIn>;

export type FeedPreviewItem = {
  title: string;
  link: string;
  image_url: string | null;
  published_at: string | null;
};

export type FeedPreviewResponse = {
  items: FeedPreviewItem[];
};

export type PlugKind = {
  kind: string;
  label: string;
  description: string;
  message_max: number | null;
};

export type PlugCatalogEntry = {
  network: string;
  kinds: PlugKind[];
};

export type PlugRun = {
  target_id: number;
  ok: boolean;
  error_message: string | null;
  ran_at: string | null;
};

export type Plug = {
  id: number;
  channel_id: number;
  kind: string;
  likes_threshold: number;
  message: string | null;
  active: boolean;
  runs: PlugRun[];
  created_at: string | null;
  updated_at: string | null;
};

export type PlugIn = {
  channel_id: number;
  kind: string;
  likes_threshold: number;
  message?: string | null;
  active?: boolean;
};

export type PlugPatchIn = {
  likes_threshold?: number;
  message?: string | null;
  active?: boolean;
};

export type ParsedPublicationError = {
  message: string;
  errors: string[];
};

/**
 * Extract both ``message`` and ``errors[]`` from backend 422 responses
 * (``{"message": string, "errors"?: string[]}``) verbatim.
 */
export function parsePublicationError(
  err: unknown,
  fallback = clientT()("apiErrors.requestFailed"),
): ParsedPublicationError {
  if (err instanceof ApiError) {
    const body =
      err.body && typeof err.body === "object"
        ? (err.body as Record<string, unknown>)
        : null;
    const rawErrors = Array.isArray(body?.errors)
      ? body.errors.filter((e): e is string => typeof e === "string")
      : [];
    const msg =
      typeof body?.message === "string" ? body.message : err.message || fallback;
    return { message: msg, errors: rawErrors };
  }
  if (err && typeof err === "object" && "message" in err) {
    const m = (err as { message?: unknown }).message;
    if (typeof m === "string" && m.trim()) {
      return { message: m, errors: [] };
    }
  }
  return { message: fallback, errors: [] };
}

export function canEditPublication(state: PublicationState): boolean {
  return state === "draft" || state === "scheduled";
}

/** Anything but what is going out right now: what already went out is
 * taken down from the networks that allow it when deleted. */
export function canDeletePublication(state: PublicationState): boolean {
  return state !== "publishing";
}

export function canRetryPublication(state: PublicationState): boolean {
  return state === "failed" || state === "partially_published";
}

export function canRefreshMetrics(state: PublicationState): boolean {
  return state === "published" || state === "partially_published";
}

export const PUBLICATIONS_PAGE_SIZE = 50;

function base(accountId: string): string {
  return `/api/v1/accounts/${accountId}/publications`;
}

export function invalidatePublications(
  qc: ReturnType<typeof useQueryClient>,
  accountId: string,
  publicationId?: number,
) {
  qc.invalidateQueries({ queryKey: ["publications", accountId] });
  if (publicationId !== undefined) {
    qc.invalidateQueries({
      queryKey: ["publication", accountId, publicationId],
    });
  }
  qc.invalidateQueries({ queryKey: ["publication-analytics", accountId] });
}

export function usePublicationChannels(accountId: string) {
  return useQuery({
    queryKey: ["publication-channels", accountId],
    queryFn: () => apiFetch<Channel[]>(`${base(accountId)}/channels`),
  });
}

export function useChannelComposeInfo(
  accountId: string,
  channelId: number,
  enabled = true,
) {
  return useQuery({
    queryKey: ["publication-compose-info", accountId, channelId],
    queryFn: () =>
      apiFetch<ComposeInfo>(
        `${base(accountId)}/channels/${channelId}/compose_info`,
      ),
    enabled,
    // TikTok asks for the creator's current info each time the post is
    // composed: never reuse an old answer.
    staleTime: 0,
    gcTime: 0,
  });
}

export type ExpectedKind = "image" | "carousel" | "reel" | "video";
export type ExpectedFigure = { low: number; mid: number; high: number };
export type ExpectedSlotKey = "madrugada" | "manana" | "mediodia" | "tarde" | "noche";
/** A day part `[from, to)` in the account's zone; `lift` is how much more
 *  (or less, negative) its posts usually reach than the channel's usual, in %. */
export type ExpectedSlot = {
  key: ExpectedSlotKey;
  from: number;
  to: number;
  posts: number;
  lift: number;
};
export type ExpectedHours = {
  ready: boolean;
  posts: number;
  needed?: number;
  timezone?: string;
  slots?: ExpectedSlot[];
  best?: ExpectedSlotKey | null;
};

/** `GET /channels/{id}/expected`: what a new post of that kind usually gets
 *  (the middle half of the channel's recent posts), or how many measured
 *  posts there are while they're too few. */
export type ChannelExpected = {
  ready: boolean;
  posts: number;
  needed?: number;
  same_kind?: boolean;
  since?: string;
  figures?: Partial<Record<"reach" | "views" | "interactions", ExpectedFigure>>;
  /** The time of day the channel's posts do best. */
  hours?: ExpectedHours | null;
};

export function useChannelExpected(
  accountId: string,
  channelId: number,
  kind: ExpectedKind,
) {
  return useQuery({
    queryKey: ["publication-expected", accountId, channelId, kind],
    queryFn: () =>
      apiFetch<ChannelExpected>(
        `${base(accountId)}/channels/${channelId}/expected?kind=${kind}`,
      ),
    // The history changes once a day.
    staleTime: 60 * 60 * 1000,
  });
}

export function usePublicationNetworks(accountId: string, enabled = true) {
  return useQuery({
    queryKey: ["publication-networks", accountId],
    queryFn: () => apiFetch<NetworkOption[]>(`${base(accountId)}/networks`),
    enabled,
  });
}

export function useAuthorizeChannel(accountId: string) {
  return useMutation({
    mutationFn: (network: string) =>
      apiFetch<{ authorize_url: string }>(
        `${base(accountId)}/channels/connect/${encodeURIComponent(network)}`,
        { method: "POST" },
      ),
  });
}

export function useConnectFormChannel(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { network: string; fields: Record<string, string> }) =>
      apiFetch<{ channel: Channel }>(
        `${base(accountId)}/channels/connect/${encodeURIComponent(input.network)}`,
        {
          method: "POST",
          body: JSON.stringify({ fields: input.fields }),
        },
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["publication-channels", accountId] });
      qc.invalidateQueries({ queryKey: ["publication-analytics", accountId] });
    },
  });
}

export function useDeleteChannel(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (channelId: number) =>
      apiFetch<Record<string, never>>(
        `${base(accountId)}/channels/${channelId}`,
        { method: "DELETE" },
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["publication-channels", accountId] });
      invalidatePublications(qc, accountId);
    },
  });
}

export type PublicationsRangeFilters = {
  from?: string;
  to?: string;
  state?: PublicationState;
  channel_id?: number;
};

/**
 * ``GET /publications`` returns a fixed 50 items per page; to cover a calendar
 * range, fetch sequential pages until a batch returns fewer than 50 items.
 */
export async function fetchAllPublications(
  accountId: string,
  filters: PublicationsRangeFilters = {},
): Promise<Publication[]> {
  const all: Publication[] = [];
  const maxPages = 100;

  for (let page = 1; page <= maxPages; page++) {
    const sp = new URLSearchParams();
    if (filters.from) sp.set("from", filters.from);
    if (filters.to) sp.set("to", filters.to);
    if (filters.state) sp.set("state", filters.state);
    if (filters.channel_id !== undefined) {
      sp.set("channel_id", String(filters.channel_id));
    }
    if (page > 1) sp.set("page", String(page));
    const qs = sp.toString();
    const batch = await apiFetch<Publication[]>(
      `${base(accountId)}${qs ? `?${qs}` : ""}`,
    );
    all.push(...batch);
    if (batch.length < PUBLICATIONS_PAGE_SIZE) break;
  }

  return all;
}

export function usePublicationsRange(
  accountId: string,
  filters: PublicationsRangeFilters = {},
) {
  const { from, to, state, channel_id } = filters;
  return useQuery({
    queryKey: [
      "publications",
      accountId,
      from ?? null,
      to ?? null,
      state ?? null,
      channel_id ?? null,
    ],
    queryFn: () =>
      fetchAllPublications(accountId, { from, to, state, channel_id }),
    // What is going out right now settles on its own: read until it does.
    refetchInterval: (q) =>
      q.state.data?.some((p) => p.state === "publishing") ? 5_000 : false,
  });
}

export function usePublication(
  accountId: string,
  publicationId: number | null,
  initialData?: Publication,
) {
  return useQuery({
    queryKey: ["publication", accountId, publicationId],
    queryFn: () =>
      apiFetch<Publication>(`${base(accountId)}/${publicationId}`),
    enabled: publicationId !== null,
    initialData,
    // The list it comes from may be minutes old (a scheduled post that has
    // since gone out): read it again when the detail opens.
    initialDataUpdatedAt: 0,
    refetchInterval: (q) => (q.state.data?.state === "publishing" ? 5_000 : false),
  });
}

function commentsKey(accountId: string, publicationId: number, targetId: number) {
  return ["publicationComments", accountId, publicationId, targetId] as const;
}

export function useTargetComments(
  accountId: string,
  publicationId: number,
  targetId: number,
  enabled: boolean,
) {
  return useQuery({
    queryKey: commentsKey(accountId, publicationId, targetId),
    queryFn: () =>
      apiFetch<{ comments: PublicationComment[] }>(
        `${base(accountId)}/${publicationId}/targets/${targetId}/comments`,
      ),
    enabled,
    staleTime: 30_000,
    retry: false,
  });
}

/** Answer a comment as the channel; the list is read again afterwards. */
export function useReplyTargetComment(
  accountId: string,
  publicationId: number,
  targetId: number,
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { commentId: string; text: string }) =>
      apiFetch<{ comments: PublicationComment[] }>(
        `${base(accountId)}/${publicationId}/targets/${targetId}/comments/${encodeURIComponent(input.commentId)}/replies`,
        { method: "POST", body: JSON.stringify({ text: input.text }) },
      ),
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: commentsKey(accountId, publicationId, targetId) }),
  });
}

export function useCreatePublication(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: PublicationIn) =>
      apiFetch<Publication>(base(accountId), {
        method: "POST",
        body: JSON.stringify(input),
      }),
    onSuccess: () => invalidatePublications(qc, accountId),
  });
}

export function useUpdatePublication(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { id: number; patch: PublicationPatchIn }) =>
      apiFetch<Publication>(`${base(accountId)}/${input.id}`, {
        method: "PATCH",
        body: JSON.stringify(input.patch),
      }),
    onSuccess: (_data, vars) => invalidatePublications(qc, accountId, vars.id),
  });
}

export function useDeletePublication(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      apiFetch<Record<string, never>>(`${base(accountId)}/${id}`, {
        method: "DELETE",
      }),
    onSuccess: (_data, id) => invalidatePublications(qc, accountId, id),
  });
}

export function useRetryPublication(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      apiFetch<Publication>(`${base(accountId)}/${id}/retry`, {
        method: "POST",
      }),
    onSuccess: (_data, id) => invalidatePublications(qc, accountId, id),
  });
}

export function useRefreshPublicationMetrics(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      apiFetch<Publication>(`${base(accountId)}/${id}/refresh_metrics`, {
        method: "POST",
      }),
    onSuccess: (_data, id) => invalidatePublications(qc, accountId, id),
  });
}

export type AnalyticsFilters = {
  from?: string;
  to?: string;
  channel_id?: number;
  enabled?: boolean;
};

export function usePublicationAnalytics(
  accountId: string,
  filters: AnalyticsFilters = {},
) {
  const { from, to, channel_id, enabled = true } = filters;
  return useQuery({
    queryKey: [
      "publication-analytics",
      accountId,
      from ?? null,
      to ?? null,
      channel_id ?? null,
    ],
    queryFn: () => {
      const sp = new URLSearchParams();
      if (from) sp.set("from", from);
      if (to) sp.set("to", to);
      if (channel_id !== undefined) sp.set("channel_id", String(channel_id));
      const qs = sp.toString();
      return apiFetch<Analytics>(
        `${base(accountId)}/analytics${qs ? `?${qs}` : ""}`,
      );
    },
    enabled,
  });
}

// ---------------------------------------------------------------------------
// Signatures
// ---------------------------------------------------------------------------
export function usePublicationSignatures(accountId: string, enabled = true) {
  return useQuery({
    queryKey: ["publication-signatures", accountId],
    queryFn: () => apiFetch<Signature[]>(`${base(accountId)}/signatures`),
    enabled,
  });
}

export function useCreatePublicationSignature(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: SignatureIn) =>
      apiFetch<Signature>(`${base(accountId)}/signatures`, {
        method: "POST",
        body: JSON.stringify(input),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["publication-signatures", accountId] });
    },
  });
}

export function useUpdatePublicationSignature(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { id: number; patch: SignaturePatchIn }) =>
      apiFetch<Signature>(`${base(accountId)}/signatures/${input.id}`, {
        method: "PATCH",
        body: JSON.stringify(input.patch),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["publication-signatures", accountId] });
    },
  });
}

export function useDeletePublicationSignature(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      apiFetch<Record<string, never>>(`${base(accountId)}/signatures/${id}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["publication-signatures", accountId] });
    },
  });
}

// ---------------------------------------------------------------------------
// Sets
// ---------------------------------------------------------------------------
export function usePublicationSets(accountId: string, enabled = true) {
  return useQuery({
    queryKey: ["publication-sets", accountId],
    queryFn: () => apiFetch<PublicationSet[]>(`${base(accountId)}/sets`),
    enabled,
  });
}

export function useCreatePublicationSet(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: PublicationSetIn) =>
      apiFetch<PublicationSet>(`${base(accountId)}/sets`, {
        method: "POST",
        body: JSON.stringify(input),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["publication-sets", accountId] });
    },
  });
}

export function useUpdatePublicationSet(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { id: number; patch: PublicationSetPatchIn }) =>
      apiFetch<PublicationSet>(`${base(accountId)}/sets/${input.id}`, {
        method: "PATCH",
        body: JSON.stringify(input.patch),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["publication-sets", accountId] });
    },
  });
}

export function useDeletePublicationSet(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      apiFetch<Record<string, never>>(`${base(accountId)}/sets/${id}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["publication-sets", accountId] });
    },
  });
}

// ---------------------------------------------------------------------------
// Auto post (RSS / Atom feeds)
// ---------------------------------------------------------------------------
export function usePublicationAutoposts(accountId: string, enabled = true) {
  return useQuery({
    queryKey: ["publication-autoposts", accountId],
    queryFn: () => apiFetch<Autopost[]>(`${base(accountId)}/autoposts`),
    enabled,
  });
}

export function useCreatePublicationAutopost(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: AutopostIn) =>
      apiFetch<Autopost>(`${base(accountId)}/autoposts`, {
        method: "POST",
        body: JSON.stringify(input),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["publication-autoposts", accountId] });
    },
  });
}

export function useUpdatePublicationAutopost(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { id: number; patch: AutopostPatchIn }) =>
      apiFetch<Autopost>(`${base(accountId)}/autoposts/${input.id}`, {
        method: "PATCH",
        body: JSON.stringify(input.patch),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["publication-autoposts", accountId] });
    },
  });
}

export function useDeletePublicationAutopost(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      apiFetch<Record<string, never>>(`${base(accountId)}/autoposts/${id}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["publication-autoposts", accountId] });
    },
  });
}

export function usePreviewPublicationAutopost(accountId: string) {
  return useMutation({
    mutationFn: (feed_url: string) =>
      apiFetch<FeedPreviewResponse>(`${base(accountId)}/autoposts/preview`, {
        method: "POST",
        body: JSON.stringify({ feed_url }),
      }),
  });
}

// ---------------------------------------------------------------------------
// Plugs (automatic actions at N likes)
// ---------------------------------------------------------------------------
export function usePublicationPlugsCatalog(accountId: string, enabled = true) {
  return useQuery({
    queryKey: ["publication-plugs-catalog", accountId],
    queryFn: () =>
      apiFetch<PlugCatalogEntry[]>(`${base(accountId)}/plugs/catalog`),
    enabled,
    staleTime: 5 * 60_000,
  });
}

export function usePublicationPlugs(accountId: string, enabled = true) {
  return useQuery({
    queryKey: ["publication-plugs", accountId],
    queryFn: () => apiFetch<Plug[]>(`${base(accountId)}/plugs`),
    enabled,
  });
}

export function useCreatePublicationPlug(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: PlugIn) =>
      apiFetch<Plug>(`${base(accountId)}/plugs`, {
        method: "POST",
        body: JSON.stringify(input),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["publication-plugs", accountId] });
    },
  });
}

export function useUpdatePublicationPlug(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { id: number; patch: PlugPatchIn }) =>
      apiFetch<Plug>(`${base(accountId)}/plugs/${input.id}`, {
        method: "PATCH",
        body: JSON.stringify(input.patch),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["publication-plugs", accountId] });
    },
  });
}

export function useDeletePublicationPlug(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      apiFetch<Record<string, never>>(`${base(accountId)}/plugs/${id}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["publication-plugs", accountId] });
    },
  });
}
