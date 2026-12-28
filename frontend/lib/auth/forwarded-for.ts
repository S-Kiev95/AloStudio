/**
 * The visitor's own address, for the backend: it limits what one address
 * may ask for, and every request reaches it from this server.
 */
export function forwardedFor(req: Request): Record<string, string> {
  const xff = req.headers.get("x-forwarded-for");
  return xff ? { "X-Forwarded-For": xff } : {};
}
