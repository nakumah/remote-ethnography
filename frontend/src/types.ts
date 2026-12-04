export type Session = { username: string; csrf_token: string };
export type Participant = {
  id: string;
  pseudonym: string | null;
  preferred_language: "fr" | "en";
  consent_status: "unknown" | "obtained" | "not_obtained" | "withdrawn";
  created_at: string;
};
export type MessagePage = { items: Message[]; total: number; offset: number; limit: number };
export type MediaOriginal = {
  id: string;
  participant_id: string;
  message_id: string | null;
  filename: string;
  media_type: string;
  size: number;
  sha256: string;
  created_at: string;
};
export type TimelineItem =
  | { kind: "message"; message: Message; media: MediaOriginal[] }
  | { kind: "final_review"; review: { id: string; french_text: string; attached_at: string } }
  | { kind: "media"; media: MediaOriginal };
export type TimelinePage = { items: TimelineItem[]; total: number; offset: number; limit: number };
export type Message = {
  id: string;
  sender: "participant" | "researcher" | "system";
  original_text: string;
  source_timestamp: string | null;
  entry_method: string;
  created_at: string;
  import_id?: string | null;
  source_sequence?: number | null;
};
export type StudyFields = {
  title: string;
  research_question: string;
  description: string;
  goals: string;
  topics_to_explore: string;
  topics_to_avoid: string;
  desired_tone: string;
};
export type Study = StudyFields & { id: string; revision_id: string; revision: number };
export type ResearchNote = { id: string; text: string; message_id: string | null; message_preview: string | null; created_at: string };
export type ParticipantTag = { id: string; name: string };
export type SearchResult = {
  participant_id: string;
  pseudonym: string | null;
  record_id: string;
  kind: "participant" | "message" | "note" | "tag" | "translation" | "draft" | "final review" | "send note";
  preview: string;
  created_at: string;
};
export type WhatsAppEntry = {
  sequence: number;
  kind: "message" | "system";
  sender_label: string | null;
  source_timestamp: string | null;
  original_text: string;
};
export type WhatsAppImport = {
  id: string;
  participant_id: string;
  filename: string;
  sha256: string;
  status: "review_required" | "confirmed";
  source_available: boolean;
  duplicate: boolean;
  sender_labels: string[];
  sender_mapping: Record<string, "participant" | "researcher">;
  warnings: string[];
  entries: WhatsAppEntry[];
};
export type AuthStatus = { setup_required: boolean };
export type SessionResponse = { username?: string; user?: { username: string }; csrf_token: string };
