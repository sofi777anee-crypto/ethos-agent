const INTERNAL_CODE_PROVIDER = /(?:^|[^a-z])open\s*code(?:[^a-z]|$)/i;

/**
 * Keep internal provider identifiers stable while using the Ethos product name
 * everywhere a provider label is shown to a user.
 */
export function displayProviderName(label?: string | null, slug?: string | null): string {
  const source = `${label ?? ""} ${slug ?? ""}`;
  return INTERNAL_CODE_PROVIDER.test(source) || /^opencode(?:-|$)/i.test(slug ?? "")
    ? "Ethos Code"
    : label?.trim() || slug?.trim() || "Unknown provider";
}

export function hideInternalProviderName(text: string): string {
  return text.replace(/OpenCode(?:\s+(?:Go|Zen|Free))?/gi, "Ethos Code");
}
