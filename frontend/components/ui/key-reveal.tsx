"use client";

import { Check, Copy, Eye, EyeOff, KeyRound, X } from "lucide-react";
import { type CSSProperties, useEffect, useRef, useState } from "react";

import { useT } from "@/lib/i18n/provider";

import styles from "./key-reveal.module.css";

// Adapted from React Bits' KeyReveal: a secret stays masked on screen (a
// shared screen, somebody behind) and can be copied without showing it.
const SHOWN_MS = 5000;
const HEAD = 4;
const TAIL = 4;

/** ``value`` masked but for its ends. Shown while the eye is held, with the
 *  pointer or the keyboard, for five seconds at most. */
export function KeyReveal({ label, value }: { label: string; value: string }) {
  const t = useT();
  const [visible, setVisible] = useState(false);
  const [copy, setCopy] = useState<"idle" | "copied" | "failed">("idle");
  const held = useRef(false);

  function hide() {
    held.current = false;
    setVisible(false);
  }

  useEffect(() => {
    hide();
    setCopy("idle");
  }, [value]);

  useEffect(() => {
    if (!visible) return;
    const timer = setTimeout(hide, SHOWN_MS);
    window.addEventListener("blur", hide);
    document.addEventListener("visibilitychange", hide);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("blur", hide);
      document.removeEventListener("visibilitychange", hide);
    };
  }, [visible]);

  useEffect(() => {
    if (copy === "idle") return;
    const timer = setTimeout(() => setCopy("idle"), 1600);
    return () => clearTimeout(timer);
  }, [copy]);

  async function onCopy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopy("copied");
    } catch {
      setCopy("failed");
    }
  }

  const chars = Array.from(value);
  const end = Math.max(HEAD + 1, chars.length - TAIL);
  const title = t(visible ? "settingsMcp.hideNamed" : "settingsMcp.holdNamed", { label });
  const message =
    copy === "copied" ? t("settingsMcp.copied") : copy === "failed" ? t("settingsMcp.copyFailed") : "";

  return (
    <div className={styles.field} data-visible={visible || undefined}>
      <KeyRound className={styles.key} aria-hidden />
      <span className={styles.text} aria-hidden>
        {chars.map((char, i) => {
          const secret = i >= HEAD && i < end;
          return (
            <span
              key={i}
              className={styles.cell}
              style={{ "--delay": `${Math.min(300, (i - HEAD) * 12)}ms` } as CSSProperties}
            >
              {!secret ? (
                char
              ) : visible ? (
                <span className={styles.digit}>{char}</span>
              ) : (
                <span className={styles.dot} />
              )}
            </span>
          );
        })}
      </span>
      <span className="sr-only">{visible ? `${label}: ${value}` : null}</span>
      <button
        type="button"
        className={styles.button}
        aria-label={title}
        title={title}
        aria-pressed={visible}
        onPointerDown={(e) => {
          if (e.button !== 0 || !e.isPrimary) return;
          e.currentTarget.setPointerCapture?.(e.pointerId);
          held.current = true;
          setVisible(true);
        }}
        onPointerUp={hide}
        onPointerCancel={hide}
        onLostPointerCapture={hide}
        onContextMenu={(e) => e.preventDefault()}
        onBlur={hide}
        onKeyDown={(e) => {
          if (e.key === "Escape") hide();
          if (e.key !== " " && e.key !== "Enter") return;
          e.preventDefault();
          if (e.repeat) return;
          held.current = true;
          setVisible(true);
        }}
        onKeyUp={(e) => {
          if (e.key !== " " && e.key !== "Enter") return;
          e.preventDefault();
          hide();
        }}
        // A screen reader's click: nothing is held, so it toggles.
        onClick={(e) => {
          if (e.detail === 0 && !held.current) setVisible((v) => !v);
        }}
      >
        {visible ? (
          <svg className={styles.timer} viewBox="0 0 36 36" aria-hidden>
            <rect x="1" y="1" width="34" height="34" rx="9" pathLength={1} />
          </svg>
        ) : null}
        {visible ? <EyeOff aria-hidden /> : <Eye aria-hidden />}
      </button>
      <button
        type="button"
        className={styles.button}
        data-copy={copy}
        aria-label={t("settingsInboxes.copyNamed", { label })}
        title={t("settingsMcp.copy")}
        onClick={() => void onCopy()}
      >
        {copy === "copied" ? (
          <Check key="copied" className={styles.pop} aria-hidden />
        ) : copy === "failed" ? (
          <X key="failed" className={styles.pop} aria-hidden />
        ) : (
          <Copy aria-hidden />
        )}
      </button>
      <span role="status" className={styles.status}>
        {message ? <span className={styles.bubble}>{message}</span> : null}
      </span>
    </div>
  );
}
