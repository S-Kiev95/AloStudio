import { RafflesView } from "@/components/raffles/raffles-view";

export default async function RafflesPage({
  params,
}: {
  params: Promise<{ accountId: string }>;
}) {
  const { accountId } = await params;
  return <RafflesView accountId={accountId} />;
}
