import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { createPortal } from "react-dom";
import { AlertCircle, AlertTriangle, CheckCircle2, X } from "lucide-react";

type ToastKind = "success" | "warning" | "error";
type Toast = { id: number; message: string; kind: ToastKind };
const ToastContext = createContext<((message: string, kind?: ToastKind) => void) | null>(null);

/** Provide notifications and render them above the active dialog when present. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [, setDialogVersion] = useState(0);
  const nextId = useRef(0);
  useEffect(() => {
    /** Re-evaluate the portal target when a dialog closes. */
    const update = () => setDialogVersion((version) => version + 1);
    document.addEventListener("close", update, true);
    return () => document.removeEventListener("close", update, true);
  }, []);
  /** Queue a notification with a unique ID. */
  const notify = useCallback((message: string, kind: ToastKind = "success") => {
    const id = ++nextId.current;
    setToasts((current) => [...current, { id, message, kind }]);
  }, []);
  /** Remove the notification identified by its ID. */
  const dismiss = useCallback((id: number) => setToasts((current) => current.filter((item) => item.id !== id)), []);
  return (
    <ToastContext.Provider value={notify}>
      {children}
      {createPortal(<div className="toast-region" aria-label="Notifications">
        {toasts.map((toast) => <ToastMessage key={toast.id} toast={toast} dismiss={dismiss} />)}
      </div>, document.querySelector("dialog[open]") ?? document.body)}
    </ToastContext.Provider>
  );
}

/** Render a dismissible notification, automatically removing successful ones. */
function ToastMessage({ toast, dismiss }: { toast: Toast; dismiss: (id: number) => void }) {
  const Icon = toast.kind === "error" ? AlertCircle : toast.kind === "warning" ? AlertTriangle : CheckCircle2;
  useEffect(() => {
    if (toast.kind !== "success") return;
    const timer = window.setTimeout(() => dismiss(toast.id), 10000);
    return () => window.clearTimeout(timer);
  }, [toast.id, toast.kind, dismiss]);
  return <div className={`toast toast-${toast.kind}`}><Icon aria-hidden="true" /><span role={toast.kind === "success" ? "status" : "alert"}>{toast.message}</span><button type="button" className="toast-close" aria-label="Dismiss notification" onClick={() => dismiss(toast.id)}><X aria-hidden="true" /></button></div>;
}

/** Access the notification function within a ToastProvider. */
export function useToast() {
  const notify = useContext(ToastContext);
  if (!notify) throw new Error("ToastProvider is required");
  return notify;
}
