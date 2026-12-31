"use client";

import { ImageIcon } from "lucide-react";

import { ErrorState } from "@/components/ui/error-state";
import { useRaffleMedia } from "@/lib/api/raffles";
import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

/** The account's latest posts, to pick one. */
export function PostGrid({
  accountId,
  inboxId,
  value,
  onChange,
  className,
}: {
  accountId: string;
  inboxId: number | null;
  value: string | null;
  onChange: (mediaId: string) => void;
  className?: string;
}) {
  const t = useT();
  const media = useRaffleMedia(accountId, inboxId);

  if (media.isError) {
    return (
      <ErrorState
        bare
        className="items-start"
        message={(media.error as Error).message || t("raffles.postsFailed")}
      />
    );
  }
  if (!media.isSuccess) return <p className="text-sm text-fg-muted">{t("common.loading")}</p>;
  if (media.data.length === 0) {
    return <p className="text-sm text-fg-muted">{t("raffles.postsEmpty")}</p>;
  }
  return (
    <>
      <div className={cn("grid max-h-72 grid-cols-3 gap-2 overflow-y-auto p-1", className)}>
        {media.data.map((post) => (
          <button
            key={post.id}
            type="button"
            aria-pressed={value === post.id}
            aria-label={post.caption?.slice(0, 80) || t("raffles.postNoText")}
            title={post.caption ?? undefined}
            onClick={() => onChange(post.id)}
            className={cn(
              "relative flex aspect-square items-center justify-center overflow-hidden rounded-md border border-glass bg-field",
              value === post.id && "ring-2 ring-primary",
            )}
          >
            {post.image_url ? (
              // eslint-disable-next-line @next/next/no-img-element -- Instagram's CDN, short-lived URLs
              <img src={post.image_url} alt="" className="h-full w-full object-cover" />
            ) : (
              <ImageIcon className="h-6 w-6 text-fg-muted" aria-hidden />
            )}
          </button>
        ))}
      </div>
      {value && !media.data.some((post) => post.id === value) ? (
        <p className="text-xs text-fg-muted">{t("flows.start.postChosen")}</p>
      ) : null}
    </>
  );
}
