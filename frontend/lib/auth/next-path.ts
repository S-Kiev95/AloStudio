const HERE = "http://here.invalid";

/**
 * ``value`` when it is a path inside this app, otherwise ``null``. A
 * ``next`` taken from the URL must never send someone to another site, so
 * it is read as a browser will: ``//other.example`` is one, and so are the
 * ways of writing it with a backslash or a tab in between.
 */
export function safeNextPath(value: string | null | undefined): string | null {
  if (!value?.startsWith("/")) return null;
  try {
    return new URL(value, HERE).origin === HERE ? value : null;
  } catch {
    return null;
  }
}
