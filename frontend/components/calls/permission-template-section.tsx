"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { type PermissionTemplate, useCreatePermissionTemplate } from "@/lib/api/calls";
import { useT } from "@/lib/i18n/provider";

/** In the calls card: the template WhatsApp needs for asking permission to
 *  call more than 24 hours after the customer's last message. */
export function PermissionTemplateSection({
  accountId,
  inboxId,
  template,
}: {
  accountId: string;
  inboxId: number;
  template: PermissionTemplate | null | undefined;
}) {
  const t = useT();
  const create = useCreatePermissionTemplate(accountId, inboxId);
  const [text, setText] = useState(t("calls.settings.permissionTemplate.defaultText"));
  const status = template?.status ?? null;

  return (
    <fieldset className="space-y-3 border-t border-glass pt-4">
      <legend className="text-sm font-medium text-fg">
        {t("calls.settings.permissionTemplate.title")}
      </legend>
      <p className="text-xs text-fg-muted">{t("calls.settings.permissionTemplate.hint")}</p>
      {template && status === "APPROVED" ? (
        <p role="status" className="text-sm text-success">
          {t("calls.settings.permissionTemplate.approved", { name: template.name })}
        </p>
      ) : template && status === "REJECTED" ? (
        <p role="status" className="text-sm text-warning">
          {t("calls.settings.permissionTemplate.rejected", { name: template.name })}
        </p>
      ) : template ? (
        <p role="status" className="text-sm text-fg-muted">
          {t("calls.settings.permissionTemplate.pending", { name: template.name })}
        </p>
      ) : (
        <>
          <p className="text-sm text-fg-muted">{t("calls.settings.permissionTemplate.none")}</p>
          <div className="space-y-1.5">
            <Label htmlFor={`call-permission-template-${inboxId}`}>
              {t("calls.settings.permissionTemplate.text")}
            </Label>
            <Textarea
              id={`call-permission-template-${inboxId}`}
              rows={2}
              maxLength={1024}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <Button
              size="sm"
              variant="secondary"
              onClick={() => create.mutate(text.trim())}
              loading={create.isPending}
              disabled={!text.trim()}
            >
              {t("calls.settings.permissionTemplate.create")}
            </Button>
            {create.error ? (
              <span role="alert" className="text-sm text-danger">
                {(create.error as { message?: string }).message ||
                  t("calls.settings.permissionTemplate.failed")}
              </span>
            ) : null}
          </div>
        </>
      )}
    </fieldset>
  );
}
