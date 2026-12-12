import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { WebForm, type PublicForm } from "@/components/instagram/web-form";

const BACKEND = process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "AloStudio",
  robots: { index: false, follow: false },
};

/**
 * Public (F21): the middleware only guards /accounts/*. The link comes in
 * an Instagram message and opens in Instagram's own browser; the token in
 * it is signed for one conversation and one form.
 */
export default async function PublicFormPage({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  const { token } = await params;
  let form: PublicForm | null = null;
  try {
    const res = await fetch(`${BACKEND}/public/forms/${encodeURIComponent(token)}`, {
      cache: "no-store",
    });
    if (res.ok) form = (await res.json()) as PublicForm;
  } catch {
    form = null;
  }
  if (!form) notFound();
  return (
    <main className="mx-auto min-h-dvh w-full max-w-lg px-4 py-8">
      <WebForm token={token} form={form} />
    </main>
  );
}
