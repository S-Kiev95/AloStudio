import { ChatError } from "./api";

/**
 * A visitor proves their email with their Google account. Google doesn't let
 * itself be framed, so it opens in a window of its own, which comes back to
 * `/auth/google/callback` and says here what it got.
 */
const SOURCE = "alostudio-chat-google";

type Said = { source: typeof SOURCE; proof: string | null };

/** The chat's `state`, told apart from the panel's sign-in. Not a check:
 *  the server verifies it. */
export function isChatState(state: string | null): boolean {
  if (state === "web_chat") return true; // Ours, when Google was never reached.
  try {
    const body = (state ?? "").split(".")[0].replace(/-/g, "+").replace(/_/g, "/");
    return String(JSON.parse(atob(body)).flow).startsWith("web_chat:");
  } catch {
    return false;
  }
}

/** What Google's window tells the chat that opened it; false if there isn't
 *  one of ours. */
export function tellChat(proof: string | null): boolean {
  if (!window.opener) return false;
  const said: Said = { source: SOURCE, proof };
  // Only to our own origin: the proof is who they are.
  window.opener.postMessage(said, location.origin);
  return true;
}

/** Opens the window; the proof for the server, or null if they closed it.
 *  Call it straight from the click, or the browser blocks it. */
export function askGoogle(websiteToken: string): Promise<string | null> {
  const popup = window.open(
    `/api/auth/google/chat?website_token=${encodeURIComponent(websiteToken)}`,
    "alostudio-google",
    "popup,width=480,height=640",
  );
  if (!popup) return Promise.reject(new ChatError(0, "popup_blocked"));
  return new Promise((resolve, reject) => {
    const hear = (event: MessageEvent<Said | null>) => {
      if (event.origin !== location.origin || event.data?.source !== SOURCE) return;
      stop();
      if (event.data.proof) resolve(event.data.proof);
      else reject(new ChatError(0, "google_failed"));
    };
    const watch = setInterval(() => {
      if (!popup.closed) return;
      clearInterval(watch);
      // What it said just before closing may still be on its way.
      setTimeout(() => {
        stop();
        resolve(null);
      }, 300);
    }, 400);
    const stop = () => {
      clearInterval(watch);
      window.removeEventListener("message", hear);
    };
    window.addEventListener("message", hear);
  });
}
