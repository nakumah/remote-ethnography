import { useEffect, useState } from "react";
import { ArrowLeft, RefreshCw, Save } from "lucide-react";
import { api } from "../api";
import { useToast } from "../Toast";
import type { Session } from "../types";

type Settings = {
  provider: "deepl" | "openai";
  enabled: boolean;
  policy: "block" | "warn";
  credential_configured: boolean;
  model_configured: boolean;
  warning: string;
};

/** Manage provider availability and consent policies for the workspace. */
export default function ProviderSettings({ session, onError, onBack }: {
  session: Session;
  onError: (error: unknown, setter: (message: string) => void) => void;
  onBack: () => void;
}) {
  const [settings, setSettings] = useState<Settings[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);
  const notify = useToast();

  useEffect(() => {
    let active = true;
    setLoading(true);
    setLoadError("");
    Promise.all([api<Settings>("/provider-settings/deepl"), api<Settings>("/provider-settings/openai")])
      .then((items) => { if (active) setSettings(items); })
      .catch((err: unknown) => { if (active) onError(err, setLoadError); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [onError, retry]);

  /** Confirm enabling a provider, then persist its availability and policy. */
  async function save(setting: Settings, enabled: boolean, policy: Settings["policy"]) {
    if (enabled && !window.confirm(`Enable ${setting.provider} for explicit requests? Approval and consent must be verified separately.`)) return;
    setBusy(true);
    setError("");
    try {
      const saved = await api<Settings>(`/provider-settings/${setting.provider}`, {
        method: "PUT", body: JSON.stringify({ enabled, policy }),
      }, session.csrf_token);
      setSettings((current) => current.map((item) => item.provider === saved.provider ? saved : item));
      notify("Provider settings saved.");
    } catch (err) {
      onError(err, setError);
    } finally {
      setBusy(false);
    }
  }

  return <section className="panel" aria-labelledby="provider-settings-heading">
    <h2 id="provider-settings-heading">Provider settings</h2>
    <p>Providers are disabled by default. Configuration is workspace-wide; credentials are supplied through the server environment, not this page.</p>
    <p className="warning">Enabling a provider does not establish consent or institutional approval. Requests require separate confirmation.</p>
    {loading ? <p role="status">Loading provider settings…</p> : loadError ? (
      <><p className="error" role="alert">{loadError}</p><button type="button" onClick={() => setRetry((n) => n + 1)}><RefreshCw aria-hidden="true" />Retry</button></>
    ) : <>
      {error && <p className="error" role="alert">{error}</p>}
      {settings.map((setting) => <ProviderControl key={setting.provider} setting={setting} disabled={busy} onSave={(enabled, policy) => void save(setting, enabled, policy)} />)}
    </>}
    <button type="button" className="button-secondary" onClick={onBack}><ArrowLeft aria-hidden="true" />Back to workspace</button>
  </section>;
}

/** Edit one provider's enabled state and consent-handling policy. */
function ProviderControl({ setting, disabled, onSave }: {
  setting: Settings;
  disabled: boolean;
  onSave: (enabled: boolean, policy: Settings["policy"]) => void;
}) {
  const [enabled, setEnabled] = useState(setting.enabled);
  const [policy, setPolicy] = useState(setting.policy);
  return <div className="workflow-card">
    <h3>{setting.provider === "deepl" ? "DeepL" : "OpenAI"}</h3>
    <p>{setting.credential_configured ? "Credential configured" : "Credential not configured"}{setting.provider === "openai" ? (setting.model_configured ? " · Model configured" : " · Model not configured") : ""}.</p>
    <p className="warning">{setting.warning}</p>
    <label><input type="checkbox" checked={enabled} onChange={(event) => setEnabled(event.target.checked)} /> Enable provider</label>
    <label htmlFor={`policy-${setting.provider}`}>When consent is not obtained</label>
    <select id={`policy-${setting.provider}`} value={policy} onChange={(event) => setPolicy(event.target.value === "warn" ? "warn" : "block")}>
      <option value="block">Block requests</option><option value="warn">Allow explicit audited override</option>
    </select>
    <button type="button" disabled={disabled} onClick={() => onSave(enabled, policy)}><Save aria-hidden="true" />Save provider settings</button>
  </div>;
}
