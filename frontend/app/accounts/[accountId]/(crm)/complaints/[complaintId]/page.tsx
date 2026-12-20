import { ComplaintDetail } from "@/components/complaints/complaint-detail";

export default async function ComplaintPage({
  params,
}: {
  params: Promise<{ accountId: string; complaintId: string }>;
}) {
  const { accountId, complaintId } = await params;
  return <ComplaintDetail accountId={accountId} complaintId={Number(complaintId)} />;
}
