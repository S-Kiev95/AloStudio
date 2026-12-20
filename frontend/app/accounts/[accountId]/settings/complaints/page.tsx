import { ComplaintSettingsView } from "@/components/complaints/complaint-settings-view";

export default async function SettingsComplaintsPage({
  params,
}: {
  params: Promise<{ accountId: string }>;
}) {
  const { accountId } = await params;
  return <ComplaintSettingsView accountId={accountId} />;
}
