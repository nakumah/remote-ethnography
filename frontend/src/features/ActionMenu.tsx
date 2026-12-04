import { useEffect, useId, useRef, useState } from "react";
import type { ReactNode } from "react";
import { EllipsisVertical } from "lucide-react";

/** Render an anchored action popover that dismisses on outside navigation. */
export default function ActionMenu({ label, children }: { label: string; children: ReactNode }) {
  const id = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const popover = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    /** Dismiss the popover when scrolling outside it or resizing the window. */
    function dismiss(event: Event) {
      if (event.target instanceof Node && popover.current?.contains(event.target)) return;
      if (popover.current?.matches(":popover-open")) popover.current.hidePopover();
    }
    /** Close the popover on Escape and restore focus to its trigger. */
    function dismissOnEscape(event: KeyboardEvent) {
      if (event.key !== "Escape" || !popover.current?.matches(":popover-open")) return;
      event.preventDefault();
      event.stopPropagation();
      popover.current.hidePopover();
      trigger.current?.focus();
    }
    window.addEventListener("resize", dismiss);
    document.addEventListener("scroll", dismiss, true);
    document.addEventListener("keydown", dismissOnEscape, true);
    return () => {
      window.removeEventListener("resize", dismiss);
      document.removeEventListener("scroll", dismiss, true);
      document.removeEventListener("keydown", dismissOnEscape, true);
    };
  }, [open]);

  /** Position the menu within the viewport, above the trigger if necessary. */
  function positionMenu(menu: HTMLDivElement) {
    const anchor = trigger.current?.getBoundingClientRect();
    if (!anchor) return;
    const { width, height } = menu.getBoundingClientRect();
    const margin = 8;
    const left = Math.max(margin, Math.min(anchor.right - width, window.innerWidth - width - margin));
    const below = anchor.bottom + 4;
    const top = below + height <= window.innerHeight - margin
      ? below
      : Math.max(margin, anchor.top - height - 4);
    menu.style.left = `${left}px`;
    menu.style.top = `${top}px`;
  }

  return <>
    <button ref={trigger} type="button" className="button-secondary icon-button"
      aria-label={label} aria-expanded={open} aria-controls={id} popoverTarget={id}>
      <EllipsisVertical aria-hidden="true" />
    </button>
    <div ref={popover} id={id} popover="auto" className="action-menu"
      onToggle={(event) => {
        const isOpen = event.nativeEvent.newState === "open";
        setOpen(isOpen);
        if (isOpen) positionMenu(event.currentTarget);
      }}
      onClick={(event) => {
        if (event.target instanceof Element && event.target.closest("button")) event.currentTarget.hidePopover();
      }}>
      {children}
    </div>
  </>;
}
