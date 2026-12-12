"use client";

import { ListChecks } from "lucide-react";

import type { Message } from "@/lib/api/conversations";
import type { PollAnswerAttrs, WhatsappPollAttrs } from "@/lib/api/polls";
import { useT } from "@/lib/i18n/provider";

/** A poll sent in the chat, or a contact's answer to one, as the bubble's
 *  body (instead of the plain-text summary in `content`). */
export function PollMessage({ message }: { message: Message }) {
  const t = useT();
  const attrs = message.content_attributes ?? {};
  const poll = attrs.whatsapp_poll as WhatsappPollAttrs | undefined;
  const answer = attrs.poll_answer as PollAnswerAttrs | undefined;

  if (poll?.options?.length) {
    return (
      <div className="space-y-2" data-testid="whatsapp-poll-message">
        <p className="flex items-center gap-1.5 text-xs font-semibold opacity-85">
          <ListChecks className="h-3.5 w-3.5" aria-hidden />
          {t("polls.bubbleLabel")}
        </p>
        <p className="whitespace-pre-wrap break-words">{poll.question}</p>
        <ul className="space-y-1">
          {poll.options.map((option) => (
            <li key={option} className="rounded-lg bg-black/10 px-3 py-1.5 text-center">
              {option}
            </li>
          ))}
        </ul>
      </div>
    );
  }
  if (answer) {
    return (
      <div className="space-y-1" data-testid="poll-answer-message">
        <p className="flex items-center gap-1.5 text-xs font-semibold opacity-85">
          <ListChecks className="h-3.5 w-3.5" aria-hidden />
          {t("polls.answerLabel")}
        </p>
        <p className="whitespace-pre-wrap break-words">{answer.option || message.content}</p>
      </div>
    );
  }
  return null;
}

/** Whether the message is a poll or an answer to one. */
export function isPollMessage(message: Message): boolean {
  const attrs = message.content_attributes ?? {};
  return Boolean(attrs.whatsapp_poll || attrs.poll_answer);
}
