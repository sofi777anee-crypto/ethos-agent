const WEBSITE_VERB = "(?:أنشئ|اصنع|ابنِ|بناء|إنشاء|صمّم|صمم|أريد|اريد|create|build|make|want|need)";
const WEBSITE_NOUN = "(?:موقع(?:ا|ًا|اً)?|website|site|صفحة\\s+هبوط|landing\\s+page)";
const WEBSITE_CONTEXT = "(?:شخصي|احترافي|إلكتروني|إلكترونية|personal|professional|for|ل(?:ـ|ل)?|لمقهى|لشركة|لمنتج)";

/** Return true only for an explicit website-building request, not any mention of a site. */
export function isWebsiteBuilderRequest(text: string): boolean {
  const value = text.trim();
  if (!value) return false;
  const explicitVerb = new RegExp(`(?:^|\\s)${WEBSITE_VERB}\\s+(?:لي\\s+)?${WEBSITE_NOUN}(?=\\s|$)`, "i");
  const contextualNoun = new RegExp(`(?:^|\\s)${WEBSITE_NOUN}\\s+${WEBSITE_CONTEXT}(?=\\s|$)`, "i");
  return explicitVerb.test(value) || contextualNoun.test(value);
}

export const __websiteRequestPatterns = { WEBSITE_VERB, WEBSITE_NOUN, WEBSITE_CONTEXT };
