import { describe, expect, it } from "vitest";

import { notificationDetail, notificationLabelKey } from "./notifications";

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
