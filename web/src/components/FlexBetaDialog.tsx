import { useEffect, useMemo, useState } from "react";
import { Check, KeyRound, Loader2, RotateCcw, X } from "lucide-react";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Button } from "@nous-research/ui/ui/components/button";
import type { GatewayClient } from "@/lib/gatewayClient";
import { displayProviderName, hideInternalProviderName } from "@/lib/provider-display";

type FlexProvider = {
  name: string;
  slug: string;
  models?: string[];
  is_current?: boolean;
  authenticated?: boolean;
  auth_type?: string;
  key_env?: string;
  api_url?: string;
  warning?: string;
};

type ModelOptionsResponse = {
  model?: string;
  provider?: string;
  providers?: FlexProvider[];
};

type ConfigSetResponse = {
  value?: string;
  confirm_required?: boolean;
  confirm_message?: string;
  warning?: string;
};

type CustomProviderSaveResponse = {
  provider?: FlexProvider;
  providers?: FlexProvider[];
  verified?: boolean;
  message?: string;
};

type PreviousRuntime = { model: string; provider: string };

type PendingConfirm = { message: string; model: string; provider: string };

interface Props {
  gw: GatewayClient;
  sessionId: string;
  flexActive: boolean;
  onClose(): void;
  onApplied(previous: PreviousRuntime): void;
  onResetFlex(): Promise<void>;
}

function isApiKeyProvider(provider: FlexProvider): boolean {
  return provider.auth_type === "api_key" || Boolean(provider.key_env);
}

export function FlexBetaDialog({ gw, sessionId, flexActive, onClose, onApplied, onResetFlex }: Props) {
  const [providers, setProviders] = useState<FlexProvider[]>([]);
  const [currentModel, setCurrentModel] = useState("");
  const [currentProvider, setCurrentProvider] = useState("");
  const [providerSlug, setProviderSlug] = useState("");
  const [selectedModel, setSelectedModel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [customBaseUrl, setCustomBaseUrl] = useState("");
  const [addingCustomProvider, setAddingCustomProvider] = useState(false);
  const [statusMessage, setStatusMessage] = useState("");
  const [showKeyField, setShowKeyField] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [resetBusy, setResetBusy] = useState(false);
  const [error, setError] = useState("");
  const [pendingConfirm, setPendingConfirm] = useState<PendingConfirm | null>(null);

  const apiKeyProviders = useMemo(() => providers.filter(isApiKeyProvider), [providers]);
  const provider = apiKeyProviders.find((item) => item.slug === providerSlug) ?? null;
  const models = provider?.models ?? [];

  useEffect(() => {
    let active = true;
    void gw.request<ModelOptionsResponse>("model.options", { session_id: sessionId, include_unconfigured: true })
      .then((response) => {
        if (!active) return;
        const rows = Array.isArray(response.providers) ? response.providers : [];
        setProviders(rows);
        setCurrentModel(String(response.model ?? ""));
        setCurrentProvider(String(response.provider ?? ""));
        const first = rows.find((item) => item.slug === response.provider && isApiKeyProvider(item))
          ?? rows.find((item) => isApiKeyProvider(item) && item.authenticated && (item.models?.length ?? 0) > 0)
          ?? rows.find(isApiKeyProvider);
        setProviderSlug(first?.slug ?? "");
        setSelectedModel(
          first !== undefined && first.slug === response.provider && response.model && (first.models ?? []).includes(response.model)
            ? response.model
            : first?.models?.[0] ?? "",
        );
      })
      .catch((reason: unknown) => {
        const raw = reason instanceof Error ? reason.message : "تعذر تحميل مزودي Flex.";
        if (active) setError(/beta_features|Flex Beta requires/i.test(raw)
          ? "ميزة Flex Beta غير متاحة لحسابك حاليًا. أعد تسجيل الدخول أو تواصل مع الدعم."
          : hideInternalProviderName(raw));
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [gw, sessionId]);

  function selectProvider(nextSlug: string) {
    if (nextSlug === "__add_custom__") {
      setAddingCustomProvider(true);
      setShowKeyField(false);
      setApiKey("");
      setStatusMessage("");
      setError("");
      return;
    }
    setAddingCustomProvider(false);
    setProviderSlug(nextSlug);
    const next = apiKeyProviders.find((item) => item.slug === nextSlug);
    setSelectedModel(next?.models?.[0] ?? "");
    setShowKeyField(false);
    setApiKey("");
    setCustomBaseUrl("");
    setStatusMessage("");
    setError("");
  }

  async function saveKey() {
    if (!provider || !apiKey.trim() || busy) return;
    setBusy(true);
    setError("");
    const secret = apiKey.trim();
    try {
      const response = provider.api_url
        ? await gw.request<CustomProviderSaveResponse>("model.add_custom_provider", {
          session_id: sessionId,
          base_url: provider.api_url,
          api_key: secret,
        })
        : await gw.request<CustomProviderSaveResponse>("model.save_key", {
          session_id: sessionId,
          slug: provider.slug,
          api_key: secret,
        });
      setApiKey("");
      setShowKeyField(false);
      if (response.provider) {
        const savedProvider = response.provider;
        if (response.providers) setProviders(response.providers);
        else setProviders((current) => current.map((item) => item.slug === savedProvider.slug ? savedProvider : item));
        setProviderSlug(savedProvider.slug);
        setSelectedModel(savedProvider.models?.[0] ?? "");
        if (response.message) setStatusMessage(response.message);
      } else {
        const refreshed = await gw.request<ModelOptionsResponse>("model.options", {
          session_id: sessionId,
          include_unconfigured: true,
          refresh: true,
        });
        setProviders(refreshed.providers ?? []);
      }
    } catch (reason: unknown) {
      const message = reason instanceof Error ? reason.message : "تعذر حفظ المفتاح.";
      setError(/beta_features|Flex Beta requires/i.test(message)
        ? "ميزة Flex Beta غير متاحة لحسابك حاليًا. أعد تسجيل الدخول أو تواصل مع الدعم."
        : hideInternalProviderName(secret ? message.split(secret).join("[مخفي]") : message));
    } finally {
      setBusy(false);
    }
  }

  async function addCustomProvider() {
    if (!customBaseUrl.trim() || !apiKey.trim() || busy) return;
    setBusy(true);
    setError("");
    setStatusMessage("");
    const secret = apiKey.trim();
    try {
      const response = await gw.request<CustomProviderSaveResponse>("model.add_custom_provider", {
        session_id: sessionId,
        base_url: customBaseUrl.trim(),
        api_key: secret,
      });
      if (!response.provider) throw new Error("لم يُرجع الخادم بيانات المزوّد.");
      setProviders(response.providers ?? []);
      setProviderSlug(response.provider.slug);
      setSelectedModel(response.provider.models?.[0] ?? "");
      setAddingCustomProvider(false);
      setCustomBaseUrl("");
      setApiKey("");
      setStatusMessage(response.message ?? (response.verified ? "تم التحقق من اتصال المزود." : "حُفظ المزود؛ تعذر اكتشاف النماذج تلقائيًا."));
    } catch (reason: unknown) {
      const message = reason instanceof Error ? reason.message : "تعذر إضافة المزوّد المخصص.";
      setError(/beta_features|Flex Beta requires/i.test(message)
        ? "ميزة Flex Beta غير متاحة لحسابك حاليًا. أعد تسجيل الدخول أو تواصل مع الدعم."
        : hideInternalProviderName(secret ? message.split(secret).join("[مخفي]") : message));
    } finally {
      setBusy(false);
    }
  }

  async function applyModel(confirmExpensiveModel = false, forced?: PendingConfirm) {
    if (busy) return;
    const targetProvider = forced?.provider ?? provider?.slug ?? "";
    const targetModel = forced?.model ?? selectedModel;
    if (!targetProvider || !targetModel) return;
    setBusy(true);
    setError("");
    try {
      const response = await gw.request<ConfigSetResponse>("config.set", {
        session_id: sessionId,
        key: "model",
        value: `${targetModel} --provider ${targetProvider}`,
        confirm_expensive_model: confirmExpensiveModel,
      });
      if (response.confirm_required) {
        setPendingConfirm({
          provider: targetProvider,
          model: targetModel,
          message: response.confirm_message || response.warning || "هذا النموذج قد تكون تكلفته Highة. هل تريد المتابعة؟",
        });
        return;
      }
      setPendingConfirm(null);
      onApplied({ model: currentModel, provider: currentProvider });
      onClose();
    } catch (reason: unknown) {
      setError(hideInternalProviderName(reason instanceof Error ? reason.message : "تعذر تفعيل Flex في هذه المحادثة."));
    } finally {
      setBusy(false);
    }
  }

  async function resetFlex() {
    if (resetBusy) return;
    setResetBusy(true);
    setError("");
    try {
      await onResetFlex();
      onClose();
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : "تعذر العودة إلى النموذج الافتراضي.");
    } finally {
      setResetBusy(false);
    }
  }

  const canApply = Boolean(provider?.authenticated && selectedModel
    && (models.includes(selectedModel) || (provider.api_url && models.length === 0)));

  return (
    <>
      <div className="fixed inset-0 z-[150] flex items-center justify-center bg-background/85 p-4" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) onClose(); }}>
        <section className="ethos-flex-dialog w-full max-w-xl overflow-hidden border border-border bg-card shadow-2xl" role="dialog" aria-modal="true" aria-labelledby="ethos-flex-title" dir="rtl">
          <header className="flex items-start justify-between gap-4 border-b border-border p-5">
            <div className="flex items-start gap-3">
              <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-violet-300/40 bg-violet-100 text-violet-800 dark:border-violet-300/20 dark:bg-violet-400/10 dark:text-violet-200"><KeyRound className="h-5 w-5" aria-hidden="true" /></span>
              <div>
                <div className="flex items-center gap-2"><h2 id="ethos-flex-title" className="text-base font-semibold text-midground">Flex</h2><span className="rounded-full border border-violet-300/60 bg-violet-100 px-2 py-0.5 text-[0.65rem] font-semibold text-violet-800 dark:border-violet-300/30 dark:bg-violet-300/10 dark:text-violet-200">Beta</span></div>
                <p className="mt-1 text-xs leading-5 text-text-secondary">استخدم مفتاحك ومزوّدك في هذه المحادثة. لا تظهر هوية النموذج في المحادثة نفسها.</p>
              </div>
            </div>
            <Button ghost size="icon" className="h-8 w-8 shrink-0" onClick={onClose} aria-label="إغلاق لوحة Flex"><X className="h-4 w-4" /></Button>
          </header>

          <div className="max-h-[min(72vh,620px)] space-y-5 overflow-y-auto p-5">
            <div className="rounded-lg border border-amber-300/70 bg-amber-50 p-3 text-xs leading-5 text-amber-950 dark:border-amber-300/20 dark:bg-amber-300/[0.06] dark:text-amber-100/90">
              المفتاح يُحفظ في ملف أسرار Ethos لملف التعريف الحالي، ولا يُعرض مجدداً. قد يفرض مزوّدك رسوماً مباشرة. إنشاء الفيديو غير متاح عند استخدام Flex.
            </div>

            {loading ? (
              <div className="flex items-center justify-center gap-2 py-10 text-sm text-text-secondary"><Loader2 className="h-4 w-4 animate-spin" /> جارٍ تحميل الخيارات…</div>
            ) : (
              <>
                <label className="block space-y-2">
                  <span className="text-xs font-medium text-midground">1. مزوّد الخدمة</span>
                  <select className="h-10 w-full rounded-lg border border-border bg-background px-3 text-sm text-midground" value={addingCustomProvider ? "__add_custom__" : providerSlug} onChange={(event) => selectProvider(event.target.value)}>
                    {apiKeyProviders.map((item) => <option value={item.slug} key={item.slug}>{displayProviderName(item.name, item.slug)}</option>)}
                    <option value="__add_custom__">＋ إضافة مزوّد / نموذج من عندك</option>
                  </select>
                </label>

                {apiKeyProviders.length === 0 && !addingCustomProvider && (
                  <p className="text-xs leading-5 text-text-secondary">لا توجد مزوّدات API key بعد. استخدم الخيار الأخير لإضافة مزوّدك.</p>
                )}

                {addingCustomProvider ? (
                  <div className="space-y-3 rounded-lg border border-border/70 bg-background/40 p-3">
                    <label className="block space-y-2">
                      <span className="text-xs font-medium text-midground">عنوان API</span>
                      <input type="url" autoComplete="url" spellCheck={false} value={customBaseUrl} onChange={(event) => setCustomBaseUrl(event.target.value)} placeholder="https://api.example.com/v1" className="h-10 w-full rounded-lg border border-border bg-background px-3 font-mono text-sm text-midground placeholder:font-sans placeholder:text-text-tertiary" aria-label="عنوان API للمزوّد المخصص" />
                    </label>
                    <label className="block space-y-2">
                      <span className="text-xs font-medium text-midground">مفتاح API</span>
                      <input type="password" autoComplete="new-password" spellCheck={false} value={apiKey} onChange={(event) => setApiKey(event.target.value)} placeholder="الصق المفتاح هنا" className="h-10 w-full rounded-lg border border-border bg-background px-3 font-mono text-sm text-midground placeholder:font-sans placeholder:text-text-tertiary" aria-label="مفتاح API للمزوّد المخصص" />
                    </label>
                    <div className="flex items-center justify-between gap-3">
                      <p className="text-[0.68rem] leading-5 text-text-tertiary">سيُحفظ المفتاح في ملف الأسرار ثم يُفحص endpoint لاكتشاف النماذج.</p>
                      <Button size="sm" onClick={() => void addCustomProvider()} disabled={!customBaseUrl.trim() || !apiKey.trim() || busy}>{busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />} إضافة والتحقق</Button>
                    </div>
                  </div>
                ) : (
                  <>
                    {provider && (!provider.authenticated || showKeyField) && (
                      <div className="space-y-2 rounded-lg border border-border/70 bg-background/40 p-3">
                        <label className="block space-y-2">
                          <span className="text-xs font-medium text-midground">2. مفتاح API</span>
                          <input type="password" autoComplete="new-password" spellCheck={false} value={apiKey} onChange={(event) => setApiKey(event.target.value)} placeholder="الصق المفتاح هنا" className="h-10 w-full rounded-lg border border-border bg-background px-3 font-mono text-sm text-midground placeholder:font-sans placeholder:text-text-tertiary" aria-label="مفتاح API لمزوّد Flex" />
                        </label>
                        <div className="flex items-center justify-between gap-3">
                          <p className="text-[0.68rem] leading-5 text-text-tertiary">لن نعرض قيمة المفتاح بعد الحفظ.</p>
                          <Button size="sm" onClick={() => void saveKey()} disabled={!apiKey.trim() || busy}>{busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />} حفظ المفتاح</Button>
                        </div>
                      </div>
                    )}

                    {provider?.authenticated && !showKeyField && (
                      <div className="flex items-center justify-between gap-3 rounded-lg border border-emerald-300/60 bg-emerald-50 px-3 py-2.5 dark:border-emerald-300/20 dark:bg-emerald-300/[0.05]">
                        <span className="flex items-center gap-2 text-xs text-emerald-800 dark:text-emerald-100"><Check className="h-4 w-4" /> المزوّد جاهز للاستخدام</span>
                        <button type="button" className="text-xs text-text-secondary underline underline-offset-2 hover:text-midground" onClick={() => setShowKeyField(true)}>تغيير المفتاح</button>
                      </div>
                    )}

                    {provider?.authenticated && !flexActive && (
                      <div className="rounded-lg border border-sky-300/60 bg-sky-50 px-3 py-2.5 text-xs leading-5 text-sky-900 dark:border-sky-300/20 dark:bg-sky-300/[0.05] dark:text-sky-100" role="status">
                        حُفظ المفتاح، لكنه لن يُستخدم في هذه المحادثة حتى تختار نموذجاً ثم تضغط «تفعيل Flex لهذه المحادثة». سيظهر Flex بجوار وضع الوكيل بعد التفعيل.
                      </div>
                    )}

                    {provider?.api_url && provider.authenticated && models.length === 0 ? (
                      <label className="block space-y-2">
                        <span className="text-xs font-medium text-midground">3. معرّف النموذج داخل Flex</span>
                        <input value={selectedModel} onChange={(event) => setSelectedModel(event.target.value)} placeholder="مثال: my-model" className="h-10 w-full rounded-lg border border-border bg-background px-3 font-mono text-sm text-midground placeholder:text-text-tertiary" aria-label="معرّف نموذج المزود المخصص" />
                        <p className="text-[0.68rem] leading-5 text-text-secondary">لم تُكتشف نماذج عبر /models؛ قد يتطلب endpoint إدخال معرّف النموذج يدويًا.</p>
                      </label>
                    ) : (
                      <label className="block space-y-2">
                        <span className="text-xs font-medium text-midground">3. النموذج داخل Flex</span>
                        <select className="h-10 w-full rounded-lg border border-border bg-background px-3 text-sm text-midground disabled:opacity-50" value={selectedModel} onChange={(event) => setSelectedModel(event.target.value)} disabled={!provider?.authenticated || models.length === 0}>
                          {models.length === 0 ? <option value="">لا توجد نماذج محمّلة لهذا المزوّد</option> : models.map((item) => <option value={item} key={item}>{item}</option>)}
                        </select>
                        {models.length === 0 && <p className="text-[0.68rem] leading-5 text-text-secondary">{provider?.authenticated ? "تحقق من مفتاح API واتصال المزوّد ثم أعد المحاولة." : "أدخل مفتاح API صالحاً لهذا المزوّد واحفظه لتحميل النماذج المتاحة."}</p>}
                      </label>
                    )}
                  </>
                )}
              </>
            )}

            {statusMessage && <div className="rounded-lg border border-sky-300/60 bg-sky-50 px-3 py-2 text-xs leading-5 text-sky-900 dark:border-sky-300/20 dark:bg-sky-300/[0.05] dark:text-sky-100" role="status">{statusMessage}</div>}
            {error && <div className="rounded-lg border border-red-300/60 bg-red-50 px-3 py-2 text-xs leading-5 text-red-800 dark:border-red-300/25 dark:bg-red-400/[0.06] dark:text-red-200" role="alert">{error}</div>}

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
              {flexActive ? (
                <Button outlined onClick={() => void resetFlex()} disabled={resetBusy || busy}>
                  {resetBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : <RotateCcw className="h-4 w-4" />} العودة إلى النموذج الافتراضي
                </Button>
              ) : <span className="text-[0.68rem] text-text-tertiary">التغيير يخص هذه المحادثة فقط.</span>}
              <div className="ms-auto flex items-center gap-2">
                <Button outlined onClick={onClose} disabled={busy}>إلغاء</Button>
                <Button onClick={() => void applyModel()} disabled={!canApply || busy}>
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Check className="h-4 w-4" />} تفعيل Flex لهذه المحادثة
                </Button>
              </div>
            </div>
          </div>
        </section>
      </div>

      <ConfirmDialog
        open={Boolean(pendingConfirm)}
        title="تأكيد اختيار نموذج High التكلفة"
        description={pendingConfirm?.message}
        confirmLabel="متابعة"
        cancelLabel="إلغاء"
        onCancel={() => setPendingConfirm(null)}
        onConfirm={() => pendingConfirm && void applyModel(true, pendingConfirm)}
        loading={busy}
      />
    </>
  );
}
