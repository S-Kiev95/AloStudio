import { FlowView } from "@/components/flows/flow-view";

export default async function FlowPage({
  params,
}: {
  params: Promise<{ accountId: string; flowId: string }>;
}) {
  const { accountId, flowId } = await params;
  return <FlowView accountId={accountId} flowId={Number(flowId)} />;
}
