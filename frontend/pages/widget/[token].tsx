import type { GetServerSideProps } from "next";
import Head from "next/head";

import { VisitorChat, type VisitorChatProps } from "@/components/web-chat/visitor-chat";
import styles from "@/components/web-chat/web-chat.module.css";
import { resolveLocale } from "@/lib/i18n/config";
import { WEB_CHAT } from "@/lib/i18n/web-chat";
import { fetchChatSettings, frameAncestors } from "@/lib/web-chat/settings";

/**
 * The window of a website chat (F22), inside the frame that `chat.js` puts in
 * the customer's site.
 *
 * The one page that isn't in `app/`, where the root layout brings the panel's
 * fonts, styles, backdrop and providers: this one uses none of that, and
 * every visitor of every customer would download it.
 */
export const getServerSideProps: GetServerSideProps<VisitorChatProps> = async ({
  params,
  req,
  res,
}) => {
  const token = String(params?.token);
  const settings = await fetchChatSettings(token);
  if (!settings) return { notFound: true };

  const ancestors = frameAncestors(settings.allowed_domains);
  if (ancestors) res.setHeader("Content-Security-Policy", ancestors);
  const locale =
    settings.locale === "auto"
      ? resolveLocale(null, req.headers["accept-language"])
      : settings.locale;
  return { props: { token, settings, locale, text: WEB_CHAT[locale] } };
};

export default function WebChatPage(props: VisitorChatProps) {
  return (
    <main className={styles.page}>
      <Head>
        <title>{props.settings.title}</title>
      </Head>
      {/* Another chat in the same tab starts from scratch. */}
      <VisitorChat key={props.token} {...props} />
    </main>
  );
}
