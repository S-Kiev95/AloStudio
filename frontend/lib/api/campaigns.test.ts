import { describe, expect, it } from "vitest";

import { createTranslate } from "@/lib/i18n/translate";

import { campaignProgressText, dailyLimitNote, sendInFlight } from "./campaigns";

const t = createTranslate("es");

describe("a big send paced by the WhatsApp daily limit (F5)", () => {
  const sending = {
    total: 300,
    sent: 120,
    state: "sending" as const,
    limit: 250,
    resumes_at: null,
    updated_at: "2026-12-09T12:00:00Z",
  };

  it("says nothing before the send starts or once it is over", () => {
    expect(campaignProgressText({ enabled: true, campaign_status: "active", progress: null }, t, "es-UY")).toBeNull();
    expect(
      campaignProgressText(
        { enabled: true, campaign_status: "active", progress: { ...sending, sent: 300, state: "done" } },
        t,
        "es-UY",
      ),
    ).toBeNull();
    expect(
      campaignProgressText({ enabled: true, campaign_status: "completed", progress: sending }, t, "es-UY"),
    ).toBeNull();
  });

  it("counts what went out and says when the daily limit lets it go on", () => {
    expect(campaignProgressText({ enabled: true, campaign_status: "active", progress: sending }, t, "es-UY")).toBe(
      "Enviando: 120 de 300",
    );
    const resumes = "2026-12-09T15:30:00Z";
    const when = new Date(resumes).toLocaleString("es-UY", {
      dateStyle: "short",
      timeStyle: "short",
    });
    expect(
      campaignProgressText(
        {
          enabled: true,
          campaign_status: "active",
          progress: { ...sending, sent: 250, state: "waiting_limit", resumes_at: resumes },
        },
        t,
        "es-UY",
      ),
    ).toBe(`En pausa: 250 de 300. Se llenó el límite diario de WhatsApp (250); sigue el ${when}.`);
  });

  it("says the send waits while Meta blocks the number", () => {
    expect(
      campaignProgressText(
        { enabled: true, campaign_status: "active", progress: { ...sending, state: "blocked" } },
        t,
        "es-UY",
      ),
    ).toBe("En pausa: 120 de 300. Meta bloqueó los envíos de este número; sigue cuando los libere.");
  });

  it("says a send switched off half way is paused", () => {
    expect(
      campaignProgressText(
        { enabled: false, campaign_status: "active", progress: sending },
        t,
        "es-UY",
      ),
    ).toBe("En pausa: 120 de 300. Está inactiva; sigue cuando la actives.");
  });

  it("asks again only while a one-off send is due and not over", () => {
    const now = Date.parse("2026-12-09T12:00:00Z");
    const due = {
      enabled: true,
      campaign_type: "one_off" as const,
      campaign_status: "active" as const,
      scheduled_at: "2026-12-09T11:00:00Z",
    };
    expect(sendInFlight(due, now)).toBe(true);
    expect(sendInFlight({ ...due, scheduled_at: "2026-12-10T11:00:00Z" }, now)).toBe(false);
    expect(sendInFlight({ ...due, campaign_status: "completed" }, now)).toBe(false);
    expect(sendInFlight({ ...due, campaign_type: "ongoing" }, now)).toBe(false);
    expect(sendInFlight({ ...due, scheduled_at: null }, now)).toBe(false);
    expect(sendInFlight({ ...due, enabled: false }, now)).toBe(false);
  });

  it("tells how many days the send takes only when it doesn't fit in one", () => {
    expect(dailyLimitNote({ daily_limit: null }, t, "es-UY")).toBeNull();
    expect(dailyLimitNote({ daily_limit: { limit: 250, available: 250, days: 1 } }, t, "es-UY")).toBeNull();
    expect(
      dailyLimitNote({ daily_limit: { limit: 10_000, available: 0, days: 3 } }, t, "es-UY"),
    ).toBe(
      "Tu límite diario de WhatsApp es de 10.000 contactos nuevos: va a salir de a poco, en unos 3 días.",
    );
  });
});
