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

const AGENT_VERB = "(?:أنشئ|اصنع|ابنِ|بناء|إنشاء|طوّر|طور|create|build|develop)";
const AGENT_NOUN = "(?:وكيل|وكيلاً|مساعد(?:ًا|ا)?|بوت|agent|assistant|bot)";

/** Detect an explicit request to create an AI agent, not a question about agents. */
export function isAgentBuilderRequest(text: string): boolean {
  const value = text.trim();
  if (!value) return false;
  return new RegExp(`(?:^|\\s)${AGENT_VERB}\\s+(?:لي\\s+)?(?:وكيل\\s+|مساعد\\s+|${AGENT_NOUN})(?:لل|ل|for|that|which|with|من|يقوم|يستطيع|يعمل|AI|ai)?`, "i").test(value)
    || /(?:^|\s)(?:create|build|develop)\s+(?:an?\s+)?(?:advanced|smart|custom)?\s*(?:AI\s+)?(?:agent|assistant|bot)\b/i.test(value)
    || new RegExp(`(?:^|\\s)${AGENT_NOUN}\\s+(?:متطور|ذكي|متخصص|advanced|smart|custom)`, "i").test(value);
}

export const __websiteRequestPatterns = { WEBSITE_VERB, WEBSITE_NOUN, WEBSITE_CONTEXT };
