import type { Participant } from "./types";

/** Display a pseudonym when available, otherwise identify the participant by ID. */
export function participantName(participant: Participant): string {
  return participant.pseudonym || `Participant ${participant.id}`;
}

/** Convert a consent status into its readable label. */
export function consentLabel(status: Participant["consent_status"]): string {
  return {
    unknown: "Unknown",
    obtained: "Obtained",
    not_obtained: "Not obtained",
    withdrawn: "Withdrawn",
  }[status] ?? status;
}

/** Format a valid date locally, retaining the original value if it cannot be parsed. */
export function displayDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

/** Format a byte count as bytes, KB, or MB. */
export function formatFileSize(size: number): string {
  if (size < 1024) return `${size} bytes`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}
