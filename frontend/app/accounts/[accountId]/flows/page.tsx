import { FlowsView } from "@/components/flows/flows-view";

export default async function FlowsPage({
  params,
}: {
  params: Promise<{ accountId: string }>;
}) {
  const { accountId } = await params;
  return <FlowsView accountId={accountId} />;
}
