export const canonicalSiteUrl = new URL("https://www.qvet.ai");

function asHttpsUrl(value?: string) {
  if (!value) return undefined;

  try {
    const normalized = value.startsWith("http") ? value : `https://${value}`;
    return new URL(normalized);
  } catch {
    return undefined;
  }
}

export function getRuntimeSiteUrl() {
  return (
    asHttpsUrl(process.env.NEXT_PUBLIC_SITE_URL) ??
    asHttpsUrl(process.env.SITE_URL) ??
    canonicalSiteUrl
  );
}

export function isSearchIndexableDeployment() {
  return process.env.NODE_ENV === "production";
}
