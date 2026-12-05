import { DataExportView } from "@/components/settings/data-export/data-export-view";

export default async function SettingsDataExportPage({
  params,
}: {
  params: Promise<{ accountId: string }>;
}) {
  const { accountId } = await params;
  return <DataExportView accountId={accountId} />;
}
