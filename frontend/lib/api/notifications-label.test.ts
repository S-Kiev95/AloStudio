import { describe, expect, it } from "vitest";

import { notificationDetail, notificationHref, notificationLabelKey } from "./notifications";

describe("notificationLabelKey", () => {
  it("names a cap the forecast says the month will reach apart from one reached", () => {
    expect(notificationLabelKey({ notification_type: "usage_limit", meta: {} })).toBe(
      "notifications.types.usage_limit",
    );
    expect(
      notificationLabelKey({ notification_type: "usage_limit", meta: { source: "forecast" } }),
    ).toBe("notifications.types.usage_limit_forecast");
    expect(
      notificationLabelKey({ notification_type: "nuevo_tipo" as never, meta: {} }),
    ).toBe("notifications.fallback");
  });
});

describe("notificationDetail", () => {
  it("shows a spend cap's figures and a task's title, not a conversation's meta", () => {
    const title = "IA / AI: ~41.00 / 40.00 → 2026-12-29";
    expect(notificationDetail({ primary_actor_type: "UsageLimit", meta: { title } })).toBe(title);
    expect(
      notificationDetail({ primary_actor_type: "CrmActivity", meta: { title: "Llamar" } }),
    ).toBe("Llamar");
    expect(notificationDetail({ primary_actor_type: "Conversation", meta: { title } })).toBeNull();
  });
});

describe("an unusual day (F18)", () => {
  const spike = {
    notification_type: "conversation_volume" as const,
    primary_actor_type: "Account",
    meta: { direction: "spike", actual: 70, low: 15, high: 45, until: "15:00" },
  };

  it("says which way it went, with the figures, and leads to Reportes", () => {
    expect(notificationLabelKey(spike)).toBe("notifications.types.conversation_volume_spike");
    expect(
      notificationLabelKey({ ...spike, meta: { ...spike.meta, direction: "drop" } }),
    ).toBe("notifications.types.conversation_volume_drop");
    const t = (key: string, vars?: Record<string, string | number>) =>
      `${key}:${JSON.stringify(vars)}`;
    expect(notificationDetail(spike, t)).toBe(
      'notifications.volumeDetail:{"actual":70,"until":"15:00","low":15,"high":45}',
    );
    expect(notificationHref(spike, "7")).toBe("/accounts/7/reports");
  });
});

describe("the account's data export (F19)", () => {
  const ready = {
    notification_type: "data_export" as const,
    primary_actor_type: "DataExport",
    meta: { title: "alostudio-ctc-2026-12-05.zip", status: "ready" },
  };

  it("says whether it is ready or failed, names the ZIP and leads to Exportar datos", () => {
    expect(notificationLabelKey(ready)).toBe("notifications.types.data_export");
    expect(notificationDetail(ready)).toBe("alostudio-ctc-2026-12-05.zip");
    expect(notificationHref(ready, "7")).toBe("/accounts/7/settings/data_export");

    const failed = { ...ready, meta: { title: "", status: "failed" } };
    expect(notificationLabelKey(failed)).toBe("notifications.types.data_export_failed");
    expect(notificationDetail(failed)).toBeNull();
  });
});

describe("a post waiting for approval", () => {
  it("names the post and opens it in Calendario", () => {
    const waiting = {
      notification_type: "publication_approval" as const,
      primary_actor_type: "Publication",
      primary_actor_id: 41,
      meta: { title: "El taller" },
    };
    expect(notificationLabelKey(waiting)).toBe("notifications.types.publication_approval");
    expect(notificationDetail(waiting)).toBe("El taller");
    expect(notificationHref(waiting, "7")).toBe("/accounts/7/publications?publication=41");
  });
});

describe("a webhook that fails", () => {
  it("names it and leads to Ajustes → Webhooks", () => {
    const failed = {
      notification_type: "webhook_failed" as const,
      primary_actor_type: "Webhook",
      primary_actor_id: 3,
      meta: { title: "n8n (HTTP 503)" },
    };
    expect(notificationLabelKey(failed)).toBe("notifications.types.webhook_failed");
    expect(notificationDetail(failed)).toBe("n8n (HTTP 503)");
    expect(notificationHref(failed, "7")).toBe("/accounts/7/settings/webhooks");
  });
});

describe("the WhatsApp number's health (F5)", () => {
  const blocked = {
    notification_type: "whatsapp_number_health" as const,
    primary_actor_type: "Inbox",
    primary_actor_id: 7,
    meta: { title: "WA CTC", kind: "send_blocked", before: "AVAILABLE", after: "BLOCKED" },
  };

  it("says what changed, names the number and leads to its Número tab", () => {
    expect(notificationLabelKey(blocked)).toBe(
      "notifications.types.whatsapp_number_health_send_blocked",
    );
    expect(
      notificationLabelKey({ ...blocked, meta: { ...blocked.meta, kind: "limit_up" } }),
    ).toBe("notifications.types.whatsapp_number_health_limit_up");
    // A kind this screen doesn't know yet still gets the type's own name.
    expect(
      notificationLabelKey({ ...blocked, meta: { ...blocked.meta, kind: "otra_cosa" } }),
    ).toBe("notifications.types.whatsapp_number_health");
    expect(notificationDetail(blocked)).toBe("WA CTC");
    expect(notificationHref(blocked, "2")).toBe("/accounts/2/whatsapp?inbox=7&tab=numero");
  });
});
