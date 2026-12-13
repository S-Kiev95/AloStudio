import { FormsView } from "@/components/whatsapp-forms/forms-view";

export default async function FormsPage({
  params,
}: {
  params: Promise<{ accountId: string }>;
}) {
  const { accountId } = await params;
  return <FormsView accountId={accountId} />;
}
