import { notFound } from "next/navigation";

import { LiveDetailView } from "@/components/publications/live-detail-view";

export default async function LivePage({
  params,
}: {
  params: Promise<{ accountId: string; liveId: string }>;
}) {
  const { accountId, liveId } = await params;
  if (!/^\d+$/.test(liveId)) notFound();
  return <LiveDetailView accountId={accountId} liveId={Number(liveId)} />;
}
