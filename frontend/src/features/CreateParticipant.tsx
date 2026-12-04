import { useState } from "react";
import { UserPlus, X } from "lucide-react";
import type { FormEvent } from "react";
import { api } from "../api";
import type { Participant, Session } from "../types";

/** Collect the optional pseudonym, language, and consent for a new participant. */
export default function CreateParticipant({ session, onError, onCancel, onCreated }: {
  session: Session;
  onError: (error: unknown, setter: (message: string) => void) => void;
  onCancel: () => void;
  onCreated: (participant: Participant) => void;
}) {
  const [pseudonym, setPseudonym] = useState("");
  const [language, setLanguage] = useState("fr");
  const [consent, setConsent] = useState("unknown");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  /** Create the participant and pass the saved record to the parent. */
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const participant = await api<Participant>("/participants", {
        method: "POST",
        body: JSON.stringify({ pseudonym: pseudonym.trim() || null, preferred_language: language, consent_status: consent }),
      }, session.csrf_token);
      onCreated(participant);
    } catch (err) {
      onError(err, setError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel" aria-labelledby="create-heading">
      <p className="eyebrow">New record</p>
      <h2 id="create-heading">Add a participant</h2>
      <p>A pseudonym is optional. The workspace assigns a participant ID.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <form className="form-stack" onSubmit={submit}>
        <label htmlFor="pseudonym">Pseudonym <span className="optional">(optional)</span></label>
        <input id="pseudonym" maxLength={120} value={pseudonym} onChange={(e) => setPseudonym(e.target.value)} />
        <label htmlFor="language">Preferred language</label>
        <select id="language" value={language} onChange={(e) => setLanguage(e.target.value)}>
          <option value="fr">French (fr)</option>
          <option value="en">English (en)</option>
        </select>
        <label htmlFor="consent">Consent status</label>
        <select id="consent" value={consent} onChange={(e) => setConsent(e.target.value)}>
          <option value="unknown">Unknown</option>
          <option value="obtained">Obtained</option>
          <option value="not_obtained">Not obtained</option>
          <option value="withdrawn">Withdrawn</option>
        </select>
        <div className="form-actions">
          <button type="submit" disabled={busy}><UserPlus aria-hidden="true" />{busy ? "Creating…" : "Create participant"}</button>
          <button type="button" className="button-secondary" disabled={busy} onClick={onCancel}><X aria-hidden="true" />Cancel</button>
        </div>
      </form>
    </section>
  );
}
