import { useState } from "react";
import { Save, Trash2 } from "lucide-react";
import type { FormEvent } from "react";
import { api } from "../api";
import { participantName } from "../format";
import type { Participant, Session } from "../types";
import { useToast } from "../Toast";
import DeleteParticipant from "./DeleteParticipant";

type Props = {
  participant: Participant;
  session: Session;
  onError: (error: unknown, setter: (message: string) => void) => void;
  onSaved: (participant: Participant) => void;
  canDelete: () => boolean;
  onDeleted: () => void;
};

/** Edits the participant profile without changing their source records. */
export default function ParticipantDetails({ participant, session, onError, onSaved, canDelete, onDeleted }: Props) {
  const [pseudonym, setPseudonym] = useState(participant.pseudonym ?? "");
  const [language, setLanguage] = useState(participant.preferred_language);
  const [consent, setConsent] = useState(participant.consent_status);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const notify = useToast();
  const [deleting, setDeleting] = useState(false);

  /** Save the edited profile and notify the parent of the updated participant. */
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const updated = await api<Participant>(`/participants/${encodeURIComponent(participant.id)}`, {
        method: "PATCH",
        body: JSON.stringify({
          pseudonym: pseudonym.trim() || null,
          preferred_language: language,
          consent_status: consent,
        }),
      }, session.csrf_token);
      setPseudonym(updated.pseudonym ?? "");
      onSaved(updated);
      notify("Participant details saved.");
    } catch (err) {
      onError(err, setError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="participant-details">
      <section className="panel" aria-labelledby="participant-details-heading">
        <h2 id="participant-details-heading">Participant details</h2>
        <p className="metadata">{participantName(participant)} · ID: {participant.id}</p>
        {participant.consent_status === "withdrawn" && <p className="warning">Consent is withdrawn. Existing records are retained; withdrawal is not deletion.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <form className="form-stack" onSubmit={save}>
          <label htmlFor="edit-pseudonym">Pseudonym <span className="optional">(optional)</span></label>
          <input id="edit-pseudonym" maxLength={120} value={pseudonym} onChange={(event) => setPseudonym(event.target.value)} />
          <label htmlFor="edit-language">Preferred language</label>
          <select id="edit-language" value={language} onChange={(event) => {
            if (event.target.value === "fr" || event.target.value === "en") setLanguage(event.target.value);
          }}>
            <option value="fr">French (fr)</option><option value="en">English (en)</option>
          </select>
          <label htmlFor="edit-consent">Consent status</label>
          <select id="edit-consent" value={consent} onChange={(event) => {
            const value = event.target.value;
            if (value === "unknown" || value === "obtained" || value === "not_obtained" || value === "withdrawn") setConsent(value);
          }}>
            <option value="unknown">Unknown</option><option value="obtained">Obtained</option>
            <option value="not_obtained">Not obtained</option><option value="withdrawn">Withdrawn</option>
          </select>
          <button type="submit" disabled={busy}><Save aria-hidden="true" />{busy ? "Saving…" : "Save participant details"}</button>
        </form>
      </section>
      <section className="panel" aria-labelledby="delete-heading">
        <h2 id="delete-heading">Delete participant</h2>
        <p>Save a complete archive before permanently removing this participant and their workspace records.</p>
        <button type="button" className="button-danger" onClick={() => { if (canDelete()) setDeleting(true); }}><Trash2 aria-hidden="true" />Delete participant</button>
      </section>
      {deleting && <DeleteParticipant participant={participant} session={session} onError={onError} onClose={() => setDeleting(false)} onDeleted={onDeleted} />}
    </div>
  );
}
