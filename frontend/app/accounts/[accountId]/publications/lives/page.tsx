import { LivesView } from "@/components/publications/lives-view";

export default async function LivesPage({
  params,
}: {
  params: Promise<{ accountId: string }>;
}) {
  const { accountId } = await params;
  return <LivesView accountId={accountId} />;
}
