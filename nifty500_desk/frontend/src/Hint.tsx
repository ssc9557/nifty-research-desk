import { useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { METRIC_TIPS, type MetricKey } from "./metricTips";

type Box = { top: number; left: number; place: "above" | "below" };

export function Hint({
  term,
  children,
}: {
  term: MetricKey;
  children?: ReactNode;
}) {
  const tip = METRIC_TIPS[term];
  const id = useId();
  const trigger = useRef<HTMLSpanElement | null>(null);
  const popup = useRef<HTMLDivElement | null>(null);
  const [open, setOpen] = useState(false);
  const [ready, setReady] = useState(false);
  const [box, setBox] = useState<Box>({ top: 0, left: 0, place: "below" });

  useLayoutEffect(() => {
    if (!open || !trigger.current || !popup.current) return;
    const anchor = trigger.current.getBoundingClientRect();
    const tipBox = popup.current.getBoundingClientRect();
    const gap = 8;
    const below = anchor.bottom + gap;
    const fitsBelow = below + tipBox.height <= window.innerHeight - 8;
    const top = fitsBelow ? below : Math.max(8, anchor.top - gap - tipBox.height);
    const left = Math.min(
      Math.max(8, anchor.left + anchor.width / 2 - tipBox.width / 2),
      window.innerWidth - tipBox.width - 8,
    );
    setBox({ top, left, place: fitsBelow ? "below" : "above" });
    setReady(true);
  }, [open, tip.body]);

  function show() {
    setReady(false);
    setOpen(true);
  }

  function hide() {
    setOpen(false);
    setReady(false);
  }

  return (
    <>
      <span
        ref={trigger}
        className="hint"
        tabIndex={0}
        aria-describedby={open ? id : undefined}
        onMouseEnter={show}
        onMouseLeave={hide}
        onFocus={show}
        onBlur={hide}
      >
        {children ?? tip.title}
      </span>
      {open &&
        createPortal(
          <div
            ref={popup}
            id={id}
            role="tooltip"
            className={`hint-pop hint-pop-${box.place}`}
            style={{ top: box.top, left: box.left, visibility: ready ? "visible" : "hidden" }}
          >
            <strong>{tip.title}</strong>
            <p>{tip.body}</p>
          </div>,
          document.body,
        )}
    </>
  );
}
