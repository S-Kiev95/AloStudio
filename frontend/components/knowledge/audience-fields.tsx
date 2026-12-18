"use client";

import { ContactPicker, type PickedContact } from "@/components/crm/contact-picker";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { useAgents } from "@/lib/api/account";
import type { KnowledgeBase, KnowledgeCustomers, KnowledgeDocument, KnowledgeTeam } from "@/lib/api/knowledge";
import { useTeams } from "@/lib/api/teams";
import { useT } from "@/lib/i18n/provider";

/** Who sees a document, as the form holds it. */
export type AudienceValue = {
  customers: KnowledgeCustomers;
  contact: PickedContact | null;
  team: KnowledgeTeam;
  userIds: number[];
  teamIds: number[];
};

export const EMPTY_AUDIENCE: AudienceValue = {
  customers: "none",
  contact: null,
  team: "all",
  userIds: [],
  teamIds: [],
};

/** A base's audience, as the form holds it: what its documents take. */
export function audienceOf(base: KnowledgeBase): AudienceValue {
  return { customers: base.customers, contact: null, team: base.team, userIds: base.user_ids, teamIds: base.team_ids };
}

function sameIds(a: number[], b: number[]): boolean {
  return a.length === b.length && a.every((id) => b.includes(id));
}

/** Whether a document has its base's audience (one customer's document
 *  counts by its team part: its customer is its own). */
export function hasBaseAudience(doc: KnowledgeDocument, base: KnowledgeBase): boolean {
  if (doc.customers !== "contact" && doc.customers !== base.customers) return false;
  if (doc.team !== base.team) return false;
  return doc.team !== "some" || (sameIds(doc.user_ids, base.user_ids) && sameIds(doc.team_ids, base.team_ids));
}

/** The key of the first thing missing, or null when the choice is complete. */
export function audienceProblem(value: AudienceValue): string | null {
  if (value.customers === "contact" && value.contact === null) return "knowledge.needContact";
  if (value.team === "some" && value.userIds.length === 0 && value.teamIds.length === 0) {
    return "knowledge.needUsersOrTeams";
  }
  return null;
}

export function audiencePayload(value: AudienceValue) {
  return {
    customers: value.customers,
    contact_id: value.customers === "contact" ? (value.contact?.id ?? null) : null,
    team: value.team,
    user_ids: value.team === "some" ? value.userIds : [],
    team_ids: value.team === "some" ? value.teamIds : [],
  };
}

function toggle(list: number[], id: number): number[] {
  return list.includes(id) ? list.filter((x) => x !== id) : [...list, id];
}

/** The two choices of a document: which customers' agents may use it, and
 *  which part of the team. */
export function AudienceFields({
  accountId,
  idPrefix,
  value,
  onChange,
  lockCustomer = false,
  allowContact = true,
}: {
  accountId: string;
  idPrefix: string;
  value: AudienceValue;
  onChange: (next: AudienceValue) => void;
  /** On a contact's card: the document is that customer's, not a choice. */
  lockCustomer?: boolean;
  /** A base is for every customer or none; one customer's is a document's choice. */
  allowContact?: boolean;
}) {
  const t = useT();
  const agents = useAgents(accountId);
  const teams = useTeams(accountId);

  return (
    <div className="grid gap-4 md:grid-cols-2">
      {lockCustomer ? (
        <div className="space-y-1.5">
          <p className="text-sm font-medium text-fg">{t("knowledge.forCustomers")}</p>
          <p className="text-sm text-fg">
            {t("knowledge.summaryCustomersContact", { name: value.contact?.name ?? "" })}
          </p>
          <p className="text-xs text-fg-muted">{t("knowledge.contactOnlyHint")}</p>
        </div>
      ) : (
        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-customers`}>{t("knowledge.forCustomers")}</Label>
          <Select
            id={`${idPrefix}-customers`}
            value={value.customers}
            onChange={(e) =>
              onChange({ ...value, customers: e.target.value as KnowledgeCustomers })
            }
          >
            <option value="none">{t("knowledge.customersNone")}</option>
            <option value="all">{t("knowledge.customersAll")}</option>
            {allowContact ? <option value="contact">{t("knowledge.customersContact")}</option> : null}
          </Select>
          <p className="text-xs text-fg-muted">{t("knowledge.customersHint")}</p>
          {value.customers === "contact" ? (
            <ContactPicker
              accountId={accountId}
              inputId={`${idPrefix}-contact`}
              value={value.contact}
              onChange={(contact) => onChange({ ...value, contact })}
              pickLabel={t("knowledge.pickContact")}
            />
          ) : null}
        </div>
      )}

      <div className="space-y-1.5">
        <Label htmlFor={`${idPrefix}-team`}>{t("knowledge.forTeam")}</Label>
        <Select
          id={`${idPrefix}-team`}
          value={value.team}
          onChange={(e) => onChange({ ...value, team: e.target.value as KnowledgeTeam })}
        >
          <option value="all">{t("knowledge.teamAll")}</option>
          <option value="some">{t("knowledge.teamSome")}</option>
          <option value="admins">{t("knowledge.teamAdmins")}</option>
        </Select>
        <p className="text-xs text-fg-muted">{t("knowledge.teamHint")}</p>
        {value.team === "some" ? (
          <div className="grid gap-3 rounded-md border border-glass bg-surface-2/40 p-3 sm:grid-cols-2">
            <fieldset className="space-y-1.5">
              <legend className="text-xs font-medium uppercase tracking-wide text-fg-muted">
                {t("knowledge.users")}
              </legend>
              {(agents.data ?? []).map((agent) => (
                <label key={agent.id} className="flex items-center gap-2 text-sm text-fg">
                  <input
                    type="checkbox"
                    className="h-4 w-4 accent-neon"
                    checked={value.userIds.includes(agent.id)}
                    onChange={() => onChange({ ...value, userIds: toggle(value.userIds, agent.id) })}
                  />
                  <span className="truncate">{agent.available_name || agent.name}</span>
                </label>
              ))}
            </fieldset>
            <fieldset className="space-y-1.5">
              <legend className="text-xs font-medium uppercase tracking-wide text-fg-muted">
                {t("knowledge.teams")}
              </legend>
              {(teams.data ?? []).length === 0 ? (
                <p className="text-xs text-fg-muted">{t("knowledge.noTeams")}</p>
              ) : (
                (teams.data ?? []).map((team) => (
                  <label key={team.id} className="flex items-center gap-2 text-sm text-fg">
                    <input
                      type="checkbox"
                      className="h-4 w-4 accent-neon"
                      checked={value.teamIds.includes(team.id)}
                      onChange={() =>
                        onChange({ ...value, teamIds: toggle(value.teamIds, team.id) })
                      }
                    />
                    <span className="truncate">{team.name}</span>
                  </label>
                ))
              )}
            </fieldset>
          </div>
        ) : null}
      </div>
    </div>
  );
}
