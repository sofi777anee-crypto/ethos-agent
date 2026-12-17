import { useEffect, useMemo, useState } from "react";
import { Check, KeyRound, Loader2, RotateCcw } from "lucide-react";
import { ConfirmDialog } from "@/components/ConfirmDialog";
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
  profile: string;
  flexActive: boolean;
  onClose(): void;
  onApplied(previous: PreviousRuntime): void;
  onResetFlex(): Promise<void>;
}

const BETA_UNAVAILABLE = "Flex Beta is not available for your account right now. Sign in again or contact support.";

function isApiKeyProvider(provider: FlexProvider): boolean {
  return provider.auth_type === "api_key" || Boolean(provider.key_env);
}

function betaMessage(raw: string, fallback: string): string {
  if (/beta_features|Flex Beta requires/i.test(raw)) return BETA_UNAVAILABLE;
  return hideInternalProviderName(raw || fallback);
}

export function FlexBetaDialog({ gw, sessionId, profile, flexActive, onClose, onApplied, onResetFlex }: Props) {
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
    void gw.request<ModelOptionsResponse>("model.options", { session_id: sessionId, profile, include_unconfigured: true })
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
        if (active) setError(betaMessage(reason instanceof Error ? reason.message : "", "Could not load Flex providers."));
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [gw, profile, sessionId]);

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
          profile,
          base_url: provider.api_url,
          api_key: secret,
        })
        : await gw.request<CustomProviderSaveResponse>("model.save_key", {
          session_id: sessionId,
          profile,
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
          profile,
          include_unconfigured: true,
          refresh: true,
        });
        setProviders(refreshed.providers ?? []);
      }
    } catch (reason: unknown) {
      const message = reason instanceof Error ? reason.message : "";
      setError(betaMessage(secret ? message.split(secret).join("[hidden]") : message, "Could not save the key."));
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
        profile,
        base_url: customBaseUrl.trim(),
        api_key: secret,
      });
      if (!response.provider) throw new Error("The server did not return provider details.");
      setProviders(response.providers ?? []);
      setProviderSlug(response.provider.slug);
      setSelectedModel(response.provider.models?.[0] ?? "");
      setAddingCustomProvider(false);
      setCustomBaseUrl("");
      setApiKey("");
      setStatusMessage(response.message ?? (response.verified ? "Provider connection verified." : "Provider saved; models could not be discovered automatically."));
    } catch (reason: unknown) {
      const message = reason instanceof Error ? reason.message : "";
      setError(betaMessage(secret ? message.split(secret).join("[hidden]") : message, "Could not add the custom provider."));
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
        profile,
        key: "model",
        value: `${targetModel} --provider ${targetProvider} --session`,
        confirm_expensive_model: confirmExpensiveModel,
      });
      if (response.confirm_required) {
        setPendingConfirm({
          provider: targetProvider,
          model: targetModel,
          message: response.confirm_message || response.warning || "This model may be high-cost. Continue?",
        });
        return;
      }
      setPendingConfirm(null);
      onApplied({ model: currentModel, provider: currentProvider });
      onClose();
    } catch (reason: unknown) {
      setError(hideInternalProviderName(reason instanceof Error && reason.message ? reason.message : "Could not enable Flex in this chat."));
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
      setError(reason instanceof Error && reason.message ? reason.message : "Could not return to the default model.");
    } finally {
      setResetBusy(false);
    }
  }

  const canApply = Boolean(provider?.authenticated && selectedModel
    && (models.includes(selectedModel) || (provider.api_url && models.length === 0)));

  return (
    <>
      <div className="ethos-mode-sheet-root" dir="ltr">
        <button type="button" className="ethos-mode-sheet-backdrop" aria-label="Close Flex" onClick={() => { if (!busy) onClose(); }} />
        <section className="ethos-mode-sheet ethos-flex-sheet" role="dialog" aria-modal="true" aria-labelledby="ethos-flex-title">
          <div className="ethos-mode-sheet-handle" aria-hidden="true" />
          <h2 id="ethos-flex-title" className="ethos-mode-sheet-title">
            Flex <span className="ethos-flex-beta">Beta</span>
          </h2>
          <p className="ethos-flex-subtitle">Use your own API key and provider for this chat. The model identity is not shown in the chat.</p>

          <div className="ethos-flex-body">
            <div className="ethos-flex-warning">
              Your key is stored in Ethos secrets for this profile and is never shown again. Your provider may charge you directly. Video generation is unavailable while Flex is active.
            </div>

            {loading ? (
              <div className="ethos-flex-loading"><Loader2 className="h-4 w-4 animate-spin" /> Loading options…</div>
            ) : (
              <>
                <label className="ethos-flex-field">
                  <span className="ethos-flex-label">1. Provider</span>
                  <select className="ethos-flex-input" value={addingCustomProvider ? "__add_custom__" : providerSlug} onChange={(event) => selectProvider(event.target.value)}>
                    {apiKeyProviders.map((item) => <option value={item.slug} key={item.slug}>{displayProviderName(item.name, item.slug)}</option>)}
                    <option value="__add_custom__">+ Add your own provider / model</option>
                  </select>
                </label>

                {apiKeyProviders.length === 0 && !addingCustomProvider && (
                  <p className="ethos-flex-hint">No API-key providers yet. Use the last option to add your provider.</p>
                )}

                {addingCustomProvider ? (
                  <div className="ethos-flex-panel">
                    <label className="ethos-flex-field">
                      <span className="ethos-flex-label">API URL</span>
                      <input className="ethos-flex-input ethos-flex-mono" type="url" autoComplete="url" spellCheck={false} value={customBaseUrl} onChange={(event) => setCustomBaseUrl(event.target.value)} placeholder="https://api.example.com/v1" aria-label="API URL for the custom provider" />
                    </label>
                    <label className="ethos-flex-field">
                      <span className="ethos-flex-label">API key</span>
                      <input className="ethos-flex-input ethos-flex-mono" type="password" autoComplete="new-password" spellCheck={false} value={apiKey} onChange={(event) => setApiKey(event.target.value)} placeholder="Paste the key here" aria-label="API key for the custom provider" />
                    </label>
                    <div className="ethos-flex-row">
                      <p className="ethos-flex-hint">The key is saved to the secrets file, then the endpoint is checked to discover models.</p>
                      <button type="button" className="ethos-flex-action" onClick={() => void addCustomProvider()} disabled={!customBaseUrl.trim() || !apiKey.trim() || busy}>
                        {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />} Add and verify
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    {provider && (!provider.authenticated || showKeyField) && (
                      <div className="ethos-flex-panel">
                        <label className="ethos-flex-field">
                          <span className="ethos-flex-label">2. API key</span>
                          <input className="ethos-flex-input ethos-flex-mono" type="password" autoComplete="new-password" spellCheck={false} value={apiKey} onChange={(event) => setApiKey(event.target.value)} placeholder="Paste the key here" aria-label="API key for the Flex provider" />
                        </label>
                        <div className="ethos-flex-row">
                          <p className="ethos-flex-hint">We won't show the key after saving.</p>
                          <button type="button" className="ethos-flex-action" onClick={() => void saveKey()} disabled={!apiKey.trim() || busy}>
                            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />} Save key
                          </button>
                        </div>
                      </div>
                    )}

                    {provider?.authenticated && !showKeyField && (
                      <div className="ethos-flex-ready">
                        <span className="ethos-flex-ready-text"><Check className="h-4 w-4" /> Provider is ready</span>
                        <button type="button" className="ethos-flex-link" onClick={() => setShowKeyField(true)}>Change key</button>
                      </div>
                    )}

                    {provider?.authenticated && !flexActive && (
                      <div className="ethos-flex-status" role="status">
                        The key was saved but won't be used in this chat until you pick a model and press «Enable Flex for this chat». Flex will appear next to agent mode after enabling.
                      </div>
                    )}

                    {provider?.api_url && provider.authenticated && models.length === 0 ? (
                      <label className="ethos-flex-field">
                        <span className="ethos-flex-label">3. Model ID in Flex</span>
                        <input className="ethos-flex-input ethos-flex-mono" value={selectedModel} onChange={(event) => setSelectedModel(event.target.value)} placeholder="e.g. my-model" aria-label="Model ID for the custom provider" />
                        <span className="ethos-flex-hint">No models were found via /models; the endpoint may require entering the model ID manually.</span>
                      </label>
                    ) : (
                      <label className="ethos-flex-field">
                        <span className="ethos-flex-label">3. Model in Flex</span>
                        <select className="ethos-flex-input" value={selectedModel} onChange={(event) => setSelectedModel(event.target.value)} disabled={!provider?.authenticated || models.length === 0}>
                          {models.length === 0 ? <option value="">No models loaded for this provider</option> : models.map((item) => <option value={item} key={item}>{item}</option>)}
                        </select>
                        {models.length === 0 && (
                          <span className="ethos-flex-hint">{provider?.authenticated ? "Check the API key and provider connection, then retry." : "Enter a valid API key for this provider and save it to load available models."}</span>
                        )}
                      </label>
                    )}
                  </>
                )}
              </>
            )}

            {statusMessage && <div className="ethos-flex-status" role="status">{statusMessage}</div>}
            {error && <div className="ethos-flex-error" role="alert">{error}</div>}
          </div>

          <div className="ethos-flex-footer">
            {flexActive ? (
              <button type="button" className="ethos-flex-secondary" onClick={() => void resetFlex()} disabled={resetBusy || busy}>
                {resetBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : <RotateCcw className="h-4 w-4" />} Return to default model
              </button>
            ) : (
              <p className="ethos-flex-hint ethos-flex-hint-footer">Changes apply to this chat only.</p>
            )}
            <div className="ethos-flex-footer-actions">
              <button type="button" className="ethos-flex-secondary" onClick={onClose} disabled={busy}>Cancel</button>
              <button type="button" className="ethos-mode-sheet-done ethos-flex-confirm" onClick={() => void applyModel()} disabled={!canApply || busy}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <KeyRound className="h-4 w-4" />} Enable Flex for this chat
              </button>
            </div>
          </div>
        </section>
      </div>

      <ConfirmDialog
        open={Boolean(pendingConfirm)}
        title="Confirm high-cost model"
        description={pendingConfirm?.message}
        confirmLabel="Continue"
        cancelLabel="Cancel"
        onCancel={() => setPendingConfirm(null)}
        onConfirm={() => pendingConfirm && void applyModel(true, pendingConfirm)}
        loading={busy}
      />
    </>
  );
}
