/**
 * The path to continue to after signing in, taken from a `next` query value, or null.
 *
 * Only a path on this site is accepted. Checking the string by hand is not enough: browsers read
 * "/\\evil.com" and "/<tab>/evil.com" as another site, so the value is resolved the way the
 * browser would and its origin compared.
 */
export function safeNext(next: string | null | undefined): string | null {
  if (!next || typeof window === "undefined") return null;
  try {
    const url = new URL(next, window.location.origin);
    return url.origin === window.location.origin ? url.pathname + url.search + url.hash : null;
  } catch {
    return null;
  }
}
