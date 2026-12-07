import { QuotesView } from "@/components/crm/quotes-view";

export default async function QuotesPage({
  params,
}: {
  params: Promise<{ accountId: string }>;
}) {
  const { accountId } = await params;
  return <QuotesView accountId={accountId} />;
}
