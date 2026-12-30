import { LOCALES, type Locale } from "@/lib/i18n/config";
import { getPublicOrigin } from "@/lib/i18n/server";
import { WEB_CHAT } from "@/lib/i18n/web-chat";
import { type LoaderConfig, loaderSource } from "@/lib/web-chat/loader";
import { type ChatSettings, fetchChatSettings, inkOn, isNeon } from "@/lib/web-chat/settings";

const FRESH_MS = 15_000;
const recent = new Map<string, Promise<ChatSettings | null>>();

/** A busy site asks the backend once every few seconds. Not with Next's own
 *  cache: past its time, that one answers once more with what it had, and
 *  whoever changed the color and went to look would not see it. */
function recentSettings(token: string): Promise<ChatSettings | null> {
  const known = recent.get(token);
  if (known) return known;
  const settings = fetchChatSettings(token);
  recent.set(token, settings);
  const forget = () => recent.delete(token);
  setTimeout(forget, FRESH_MS);
  settings.catch(forget);
  return settings;
}

/**
 * The script a customer pastes in their website (F22). Each page of theirs
 * asks for it, so the browser keeps it for a minute, and it carries its
 * settings inside: a change in the panel takes about that long to show.
 */
export async function GET(
  _req: Request,
  { params }: { params: Promise<{ token: string }> },
): Promise<Response> {
  const { token } = await params;
  let settings: ChatSettings | null;
  try {
    settings = await recentSettings(token);
  } catch {
    return script("// AloStudio: the chat is not available right now.", 503, "no-store");
  }
  if (!settings) return script("// AloStudio: there is no such chat.", 404, "no-store");

  const config: LoaderConfig = {
    token,
    origin: (await getPublicOrigin()).origin,
    title: settings.title,
    color: settings.color,
    ink: inkOn(settings.color),
    neon: isNeon(settings.color),
    side: settings.position,
    text: settings.launcher_text,
    locale: settings.locale,
    theme: settings.theme,
    domains: settings.allowed_domains,
    labels: Object.fromEntries(
      LOCALES.map((locale) => {
        const { open, openUnread, close } = WEB_CHAT[locale];
        return [locale, { open, unread: openUnread, close }];
      }),
    ) as Record<Locale, { open: string; unread: string; close: string }>,
  };
  return script(loaderSource(config), 200, "public, max-age=60");
}

function script(body: string, status: number, cache: string): Response {
  return new Response(body, {
    status,
    headers: {
      "Content-Type": "text/javascript; charset=utf-8",
      "Cache-Control": cache,
      "X-Content-Type-Options": "nosniff",
    },
  });
}
