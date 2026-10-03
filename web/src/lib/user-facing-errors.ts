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

export function friendlyError(value: unknown, fallback = "حدثت مشكلة أثناء تنفيذ الطلب."): UserFacingError {
  const technical = errorText(value);
  const normalized = technical.toLowerCase();
  let message = fallback;
  if (/\b404\b/.test(normalized) && (isTechnicalProviderError(technical) || /model[_ ]not[_ ]found/.test(normalized))) {
    message = "لم يتمكن المزوّد من العثور على النموذج أو المورد المحدد. تأكد من تفعيل Flex لهذه المحادثة، واختر نموذجاً متاحاً من قائمة المزوّد. هذا الخطأ وحده لا يثبت أن مفتاح API غير صالح.";
  } else if (/\b(?:401|403)\b/.test(normalized) && (isTechnicalProviderError(technical) || /unauthorized|invalid[_ ]api[_ ]key/.test(normalized))) {
    message = "لم يقبل المزوّد بيانات الاعتماد أو صلاحياتها. راجع إعداد مفتاح API في Flex ثم أعد المحاولة.";
  } else if (normalized.includes("youtube") || normalized.includes("transcript") || normalized.includes("subtitles")) {
    message = "تعذر الوصول إلى نص الفيديو من المصدر الحالي. يمكنك تجربة مصدر آخر أو لصق النص يدويًا.";
  } else if (normalized.includes("exa") || normalized.includes("search") || normalized.includes("api_key")) {
    message = "تعذر تنفيذ البحث الخارجي لأن خدمة البحث غير متاحة في بيئة التشغيل الحالية.";
  } else if (normalized.includes("timeout") || normalized.includes("timed out")) {
    message = "استغرق الطلب وقتًا أطول من المتوقع. تم إيقاف المحاولة ويمكنك إعادة الطلب لاحقًا.";
  } else if (normalized.includes("permission") || normalized.includes("denied") || normalized.includes("forbidden")) {
    message = "لا يملك الوكيل الإذن الكافي لتنفيذ هذه الخطوة. راجع الصلاحيات ثم أعد المحاولة.";
  } else if (normalized.includes("connect") || normalized.includes("websocket") || normalized.includes("gateway")) {
    message = "تعذر الاتصال بـ Ethos حاليًا. تحقق من تشغيل الخدمة ثم أعد المحاولة.";
  } else if (normalized.includes("attach") || normalized.includes("file")) {
    message = "تعذر قراءة الملف أو إرفاقه. تحقق من نوع الملف وحجمه ثم أعد المحاولة.";
  } else if (normalized.includes("copy")) {
    message = "تعذر نسخ النص إلى الحافظة. يمكنك تحديد النص ونسخه يدويًا.";
  } else if (normalized.includes("interrupt") || normalized.includes("stop")) {
    message = "تعذر إيقاف المهمة الآن. ستتوقف تلقائيًا عند انتهاء الخطوة الحالية.";
  }
  return { message, technical: technical && technical !== message ? technical : undefined };
}
