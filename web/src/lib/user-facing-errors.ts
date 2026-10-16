export type UserFacingError = {
  message: string;
  technical?: string;
};

function errorText(value: unknown): string {
  if (value instanceof Error) return value.message;
  if (typeof value === "string") return value;
  if (value && typeof value === "object" && "message" in value) {
    const message = (value as { message?: unknown }).message;
    return typeof message === "string" ? message : String(message ?? "");
  }
  return String(value ?? "");
}

export function isTechnicalProviderError(value: string): boolean {
  return /api call failed after\s+\d+\s+retries/i.test(value)
    || /\b(?:gemini|google|anthropic|openai|provider)\b.{0,100}\bhttp\s*[45]\d{2}\b/i.test(value)
    || /\bhttp\s*[45]\d{2}\b.{0,100}\b(?:gemini|google|anthropic|openai|provider)\b/i.test(value);
}

export function friendlyError(value: unknown, fallback = "Something went wrong while processing the request."): UserFacingError {
  const technical = errorText(value);
  const normalized = technical.toLowerCase();
  let message = fallback;
  if (/\b404\b/.test(normalized) && (isTechnicalProviderError(technical) || /model[_ ]not[_ ]found/.test(normalized))) {
    message = "The provider could not find the requested model or resource. Enable Flex for this conversation and choose an available model. This error alone does not prove that the API key is invalid.";
  } else if (/\b(?:401|403)\b/.test(normalized) && (isTechnicalProviderError(technical) || /unauthorized|invalid[_ ]api[_ ]key/.test(normalized))) {
    message = "The provider rejected the credentials or permissions. Check the Flex API key and try again.";
  } else if (normalized.includes("youtube") || normalized.includes("transcript") || normalized.includes("subtitles")) {
    message = "Could not access the video transcript from the current source. Try another source or paste the text manually.";
  } else if (normalized.includes("exa") || normalized.includes("search") || normalized.includes("api_key")) {
    message = "Could not run external search because the search service is unavailable in the current environment.";
  } else if (normalized.includes("timeout") || normalized.includes("timed out")) {
    message = "The request took longer than expected. The attempt was stopped; you can try again later.";
  } else if (normalized.includes("permission") || normalized.includes("denied") || normalized.includes("forbidden")) {
    message = "The agent does not have enough permission to perform this step. Check permissions and try again.";
  } else if (normalized.includes("connect") || normalized.includes("websocket") || normalized.includes("gateway")) {
    message = "Could not connect to Ethos. Check that the service is running and try again.";
  } else if (normalized.includes("attach") || normalized.includes("file")) {
    message = "Could not read file أو إرفاقه. تحقق من نوع الملف وحجمه ثم أعد المحاولة.";
  } else if (normalized.includes("copy")) {
    message = "Could not copy the text to the clipboard. Select and copy it manually.";
  } else if (normalized.includes("interrupt") || normalized.includes("stop")) {
    message = "Could not stop the task now. It will stop when the current step finishes.";
  }
  return { message, technical: technical && technical !== message ? technical : undefined };
}
