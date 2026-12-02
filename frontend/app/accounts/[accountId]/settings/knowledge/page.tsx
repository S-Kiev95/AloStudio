import { KnowledgeSettingsView } from "@/components/knowledge/knowledge-settings-view";

export default async function SettingsKnowledgePage({
  params,
}: {
  params: Promise<{ accountId: string }>;
}) {
  const { accountId } = await params;
  return <KnowledgeSettingsView accountId={accountId} />;
}
