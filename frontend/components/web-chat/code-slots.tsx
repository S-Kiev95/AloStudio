import { Check } from "lucide-react";
import { type CSSProperties, useState } from "react";

import styles from "./web-chat.module.css";

export const CODE_LENGTH = 6;
/** How long a rejected code takes to leave, and an accepted one to show it. */
export const REJECT_MS = 620;
export const ACCEPT_MS = 700;

export type CodeState = "idle" | "error" | "success";

/**
 * The code, a slot per number (React Bits' CodeSlots, in plain CSS: its
 * animation library would be the heaviest thing in the window). Over the
 * slots there is one real field, so pasting, the phone's suggestion from the
 * mail and screen readers work as in any other.
 */
export function CodeSlots({
  value,
  state,
  label,
  onChange,
}: {
  value: string;
  state: CodeState;
  label: string;
  onChange: (code: string) => void;
}) {
  const [focused, setFocused] = useState(false);
  /** Where the last numbers began: pasted, they land one after another. */
  const [from, setFrom] = useState(0);
  const active = focused && state === "idle" ? value.length : -1;

  return (
    <div className={styles.code} data-state={state}>
      <input
        name="answer"
        aria-label={label}
        aria-invalid={state === "error"}
        title={label}
        autoFocus
        required
        readOnly={state !== "idle"}
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern={`\\d{${CODE_LENGTH}}`}
        value={value}
        onChange={(event) => {
          const next = event.target.value.replace(/\D/g, "").slice(0, CODE_LENGTH);
          if (next === value) return;
          setFrom(Math.min(value.length, next.length));
          onChange(next);
        }}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        // They see one caret, at the end: that is where they write.
        onSelect={(event) => {
          const field = event.currentTarget;
          const end = field.value.length;
          if (field.selectionStart === field.selectionEnd && field.selectionEnd !== end) {
            field.setSelectionRange(end, end);
          }
        }}
      />
      {Array.from({ length: CODE_LENGTH }, (_, i) => (
        <span
          key={i}
          aria-hidden
          className={styles.codeSlot}
          data-active={i === active || undefined}
          data-filled={i < value.length || undefined}
        >
          {value[i] ? (
            <span
              key={value[i]}
              style={
                {
                  "--land": `${Math.max(0, i - from) * 30}ms`,
                  "--leave": `${180 + (value.length - 1 - i) * 25}ms`,
                } as CSSProperties
              }
            >
              {value[i]}
            </span>
          ) : null}
        </span>
      ))}
      <span aria-hidden className={styles.codeDone}>
        <Check size={30} strokeWidth={2.4} />
      </span>
    </div>
  );
}
