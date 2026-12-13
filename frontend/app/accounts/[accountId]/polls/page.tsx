import { PollsView } from "@/components/polls/polls-view";

export default async function PollsPage({
  params,
}: {
  params: Promise<{ accountId: string }>;
}) {
  const { accountId } = await params;
  return <PollsView accountId={accountId} />;
}
