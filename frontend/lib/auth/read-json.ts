/** Longer than anything these forms send. */
const MAX_LENGTH = 64 * 1024;

/**
 * `req.json()` for the routes anyone can call, without a session: a long
 * body is dropped, not kept whole in memory.
 */
export async function readJson(req: Request): Promise<unknown> {
  const reader = req.body?.getReader();
  const decoder = new TextDecoder();
  let text = "";
  for (;;) {
    const part = await reader?.read();
    if (!part || part.done) return JSON.parse(text);
    text += decoder.decode(part.value, { stream: true });
    if (text.length > MAX_LENGTH) {
      await reader?.cancel();
      throw new Error("The body is too long.");
    }
  }
}
