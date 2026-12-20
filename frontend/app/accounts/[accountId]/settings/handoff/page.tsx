import { AllToAi } from "@/components/handoff/all-to-ai";
import { HandoffSettingsView } from "@/components/handoff/handoff-settings-view";

export default async function SettingsHandoffPage({
  params,
}: {
  params: Promise<{ accountId: string }>;
}) {
  const { accountId } = await params;
  return (
    <div className="space-y-6">
      <AllToAi accountId={accountId} />
      <HandoffSettingsView accountId={accountId} />
    </div>
  );
}
