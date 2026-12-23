"use client";

import { motion, useReducedMotion } from "motion/react";
import { type ReactNode, useEffect, useRef, useState } from "react";

import { cn } from "@/lib/utils";

import styles from "./send-button.module.css";

// Adapted from React Bits' FoldSend: the plane folds, waits for the answer,
// takes off and leaves a check. Unlike the original it never locks: whoever
// answers a chat writes the next message while this one is still going out.
const FOLD_MS = 420;
const FLIGHT_MS = 520;
const RESULT_MS = 1100;

// Outline, crease and shadow of the plane: flat, half folded and as a dart.
const FOLDS = [
  [
    "M4 12 Q2 11 4 10.4 L26 3.8 Q29 3 28 6 L21 28 Q20.4 30 19.3 28 L14 18 Q13.8 17.5 13.2 17.2 Z",
    "M4 11 Q2 10 4 10 L28 9 Q30 9 28 11 L9 23 Q7 24 8 22 L12 16 Q12.5 15 11 14.5 Z",
    "M4 9 Q2 7 5 7.4 L29 11 Q31 11.4 29 13 L9 27 Q7 28 8 26 L11 16 Q11.2 15.4 10.5 15 Z",
  ],
  ["M14 18 L27.5 4.5", "M12 15 L28 10", "M11 15.5 L29 12"],
  ["M14 18 L14 18 L14 18", "M12 15 L9 22 L15 18", "M11 15.5 L16 22 L17 14.5"],
];

type Stage = "ready" | "fold" | "wait" | "fly" | "done" | "failed";
type SendResult = "pending" | "sent" | "failed";

/** How a `useSendMessage` is going. Some channels answer right away that the
 *  message did not go: that is no success either. */
export function sendResult(send: {
  isPending: boolean;
  isError: boolean;
  data?: { status?: string };
}): SendResult {
  if (send.isPending) return "pending";
  return send.isError || send.data?.status === "failed" ? "failed" : "sent";
}

/** The end of a toolbar, with the send button and what goes next to it. */
export function SendRoom({ children }: { children: ReactNode }) {
  return <div className={styles.room}>{children}</div>;
}

export function SendButton({
  launch,
  result,
  label,
  sentLabel,
  tone = "primary",
  disabled = false,
  type = "button",
  onClick,
}: {
  /** Changes with each message sent, by click or by keyboard: takes off. */
  launch: number;
  /** How the last one is going. */
  result: SendResult;
  label: string;
  sentLabel: string;
  tone?: "primary" | "warning";
  disabled?: boolean;
  type?: "button" | "submit";
  onClick?: () => void;
}) {
  const reduce = useReducedMotion();
  const [stage, setStage] = useState<Stage>("ready");
  const launched = useRef(launch);

  useEffect(() => {
    if (launched.current === launch) return;
    launched.current = launch;
    setStage("fold");
  }, [launch]);

  useEffect(() => {
    if (stage === "ready") return;
    if (stage === "wait") {
      if (result !== "pending") setStage(result === "sent" ? "fly" : "failed");
      return;
    }
    const [ms, next]: [number, Stage] =
      stage === "fold"
        ? [reduce ? 0 : FOLD_MS, "wait"]
        : stage === "fly"
          ? [reduce ? 0 : FLIGHT_MS, "done"]
          : [RESULT_MS, "ready"];
    const timer = setTimeout(() => setStage(next), ms);
    return () => clearTimeout(timer);
    // `launch`: a second message during the fold starts it over.
  }, [stage, result, reduce, launch]);

  const flying = stage === "fly" && !reduce;
  const folding = stage === "fold" && !reduce;
  const dart = stage === "fold" || stage === "wait" || stage === "fly";
  const settled = stage === "done" || stage === "failed";

  return (
    <button
      type={type}
      className={styles.button}
      data-stage={stage}
      data-tone={tone}
      disabled={disabled}
      aria-label={label}
      title={label}
      onClick={onClick}
    >
      <span
        aria-hidden
        className={cn(styles.surface, tone === "warning" ? "bg-warning" : "lit-tube-solid")}
      />
      <span className={styles.row} aria-hidden>
        <span className={styles.tile}>
          {settled ? (
            <svg className={cn(styles.paper, styles.status)} viewBox="0 0 32 32">
              <path pathLength={1} d={stage === "done" ? "M5.5 16 L12.5 23 L26.5 9" : "M16 5 V18 M16 26 V26.1"} />
            </svg>
          ) : (
            <>
              {flying ? (
                <svg className={cn(styles.paper, styles.trail)} viewBox="0 0 32 32">
                  <path pathLength={1} d="M10 30 Q16 0 24 -60" />
                  <path pathLength={1} d="M18 32 Q26 4 32 -44" />
                </svg>
              ) : null}
              <motion.span
                className={styles.plane}
                initial={false}
                animate={
                  flying
                    ? {
                        x: [0, -4, 2, 8, 12],
                        y: [0, 4, -10, -44, -96],
                        rotate: [0, 6, -30, -62, -70],
                        scale: [1, 0.94, 1.1, 0.94, 0.55],
                        opacity: [1, 1, 1, 0.9, 0],
                      }
                    : stage === "wait" && !reduce
                      ? { x: 0, y: [0, -2, 0], rotate: [0, -4, 0], scale: 1, opacity: 1 }
                      : { x: 0, y: 0, rotate: 0, scale: 1, opacity: 1 }
                }
                transition={
                  flying
                    ? { duration: FLIGHT_MS / 1000, times: [0, 0.18, 0.46, 0.74, 1], ease: "easeIn" }
                    : stage === "wait" && !reduce
                      ? { duration: 1.15, ease: "easeInOut", repeat: Infinity }
                      : { duration: 0 }
                }
              >
                <motion.svg
                  className={styles.paper}
                  viewBox="0 0 32 32"
                  initial={false}
                  animate={
                    folding
                      ? {
                          scale: [1, 0.86, 1],
                          rotate: [0, -16, 0],
                          rotateX: [0, 58, 0],
                          rotateY: [0, 20, 0],
                        }
                      : { scale: 1, rotate: 0, rotateX: 0, rotateY: 0 }
                  }
                  transition={{ duration: folding ? FOLD_MS / 1000 : 0, ease: "easeInOut" }}
                >
                  {FOLDS.map(([flat, half, folded], i) => (
                    <motion.path
                      key={flat}
                      initial={false}
                      fill={i === 2 ? "currentColor" : "none"}
                      fillOpacity={0.29}
                      strokeWidth={i === 2 ? 1.45 : 2.15}
                      animate={{
                        d: folding ? [flat, half, folded] : dart ? folded : flat,
                        opacity: i === 2 && !dart ? 0 : 1,
                      }}
                      transition={{ duration: folding ? FOLD_MS / 1000 : 0, ease: "easeInOut" }}
                    />
                  ))}
                </motion.svg>
              </motion.span>
            </>
          )}
        </span>
        <span className={styles.label}>{stage === "done" ? sentLabel : label}</span>
      </span>
    </button>
  );
}
