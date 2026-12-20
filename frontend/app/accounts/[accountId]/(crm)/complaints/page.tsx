import { ComplaintsView } from "@/components/complaints/complaints-view";

export default async function ComplaintsPage({
  params,
}: {
  params: Promise<{ accountId: string }>;
}) {
  const { accountId } = await params;
  return <ComplaintsView accountId={accountId} />;
}
