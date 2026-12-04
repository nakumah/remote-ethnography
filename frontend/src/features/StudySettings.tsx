import { useEffect, useState } from "react";
import { RefreshCw, Save, Trash2 } from "lucide-react";
import type { FormEvent } from "react";
import { api } from "../api";
import type { Study, StudyFields, Session } from "../types";
import { useToast } from "../Toast";

const EMPTY_STUDY: StudyFields = {
  title: "",
  research_question: "",
  description: "",
  goals: "",
  topics_to_explore: "",
  topics_to_avoid: "",
  desired_tone: "",
};

const STUDY_FIELDS: { name: keyof StudyFields; label: string }[] = [
  { name: "title", label: "Study title" },
  { name: "research_question", label: "Research question" },
  { name: "description", label: "Study description" },
  { name: "goals", label: "Research goals" },
  { name: "topics_to_explore", label: "Topics to explore" },
  { name: "topics_to_avoid", label: "Topics to avoid" },
  { name: "desired_tone", label: "Desired tone" },
];

/** Edit the current study context, saving changes as a new revision. */
export default function StudySettings({ session, onError, onDelete }: {
  session: Session;
  onError: (error: unknown, setter: (message: string) => void) => void;
  onDelete: (title: string) => void;
}) {
  const [fields, setFields] = useState<StudyFields>(EMPTY_STUDY);
  const [revision, setRevision] = useState<number | null>(null);
  const [savedTitle, setSavedTitle] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [error, setError] = useState("");
  const notify = useToast();
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setLoadError("");
    api<Study | null>("/study").then((study) => {
      if (!active || !study) return;
      setFields({
        title: study.title,
        research_question: study.research_question,
        description: study.description,
        goals: study.goals,
        topics_to_explore: study.topics_to_explore,
        topics_to_avoid: study.topics_to_avoid,
        desired_tone: study.desired_tone,
      });
      setRevision(study.revision);
      setSavedTitle(study.title);
    }).catch((err: unknown) => {
      if (active) onError(err, setLoadError);
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [onError, retry]);

  /** Persist the form and show its newly created revision. */
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const saved = await api<Study>("/study", {
        method: "PUT",
        body: JSON.stringify(fields),
      }, session.csrf_token);
      setRevision(saved.revision);
      setSavedTitle(saved.title);
      notify("Study settings saved as a new revision.");
    } catch (err) {
      onError(err, setError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel" aria-labelledby="study-heading">
      <h2 id="study-heading">Study settings</h2>
      <p>Changes create a new study-context revision{revision !== null ? `; current revision: ${revision}` : ""}.</p>
      {loading ? <p role="status">Loading study settings…</p> : loadError ? (
        <><p className="error" role="alert">{loadError}</p><button type="button" onClick={() => setRetry((n) => n + 1)}><RefreshCw aria-hidden="true" />Retry</button></>
      ) : (
        <>
          {error && <p className="error" role="alert">{error}</p>}
          <form className="form-stack" onSubmit={save}>
            {STUDY_FIELDS.map(({ name, label }) => (
              <div className="study-field" key={name}>
                <label htmlFor={`study-${name}`}>{label}</label>
                {name === "title" ? (
                  <input id={`study-${name}`} required value={fields[name]} onChange={(event) => setFields((current) => ({ ...current, [name]: event.target.value }))} />
                ) : (
                  <textarea id={`study-${name}`} rows={3} value={fields[name]} onChange={(event) => setFields((current) => ({ ...current, [name]: event.target.value }))} />
                )}
              </div>
            ))}
            <button type="submit" disabled={busy}><Save aria-hidden="true" />{busy ? "Saving…" : "Save study settings"}</button>
          </form>
          <div>
            {revision !== null && <button type="button" className="button-danger" disabled={busy} onClick={() => onDelete(savedTitle)}><Trash2 aria-hidden="true" />Delete study</button>}
          </div>
        </>
      )}
    </section>
  );
}
