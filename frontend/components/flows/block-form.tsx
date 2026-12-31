"use client";

import { ImagePlus, Plus, X } from "lucide-react";
import Link from "next/link";
import { type ReactNode, useRef, useState } from "react";

import { PostGrid } from "@/components/instagram/post-grid";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useAgents } from "@/lib/api/account";
import type {
  Flow,
  FlowAction,
  FlowAnswer,
  FlowBlock,
  FlowCondition,
  FlowMessage,
  FlowStart,
  FlowWait,
} from "@/lib/api/flows";
import { useLabels } from "@/lib/api/labels";
import { useLifecycleSettings } from "@/lib/api/lifecycle";
import { useTeams } from "@/lib/api/teams";
import { uploadAttachment, uploadedFileUrl } from "@/lib/api/uploads";
import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

import { CheckField, type Choice, Field, PickField, WordsField } from "./fields";
import { freeId, TEXT_MAX, textRoom } from "./graph";

type FormProps<Data> = {
  accountId: string;
  flow: Pick<Flow, "inbox_id" | "network" | "limits">;
  /** The flow says that nobody writes it: that takes room in the text. */
  notice: boolean;
  data: Data;
  /** `about` names the field, so writing in it is undone at once. */
  onChange: (to: (data: Data) => Data, about?: string) => void;
  /** Just added: straight to its first field. */
  fresh: boolean;
};

export type BlockFormProps = Omit<FormProps<unknown>, "data" | "onChange"> & {
  block: FlowBlock;
  onChange: (to: (data: never) => FlowBlock["data"], about?: string) => void;
};

/** The form of a block, by its kind. */
export function BlockForm({ block, ...props }: BlockFormProps) {
  switch (block.kind) {
    case "start":
      return <StartForm {...props} data={block.data} />;
    case "message":
      return <MessageForm {...props} data={block.data} />;
    case "condition":
      return <ConditionForm {...props} data={block.data} />;
    case "wait":
      return <WaitForm {...props} data={block.data} />;
    case "action":
      return <ActionForm {...props} data={block.data} />;
  }
}

// ---------------------------------------------------------------------------
// The start
// ---------------------------------------------------------------------------
const STARTS: FlowStart["on"][] = ["keyword", "first_message", "any_message", "comment"];
const PUBLIC_REPLIES_MAX = 10;

function StartForm({ accountId, flow, data, onChange }: FormProps<FlowStart>) {
  const t = useT();
  const starts = STARTS.filter(
    (on) => on !== "comment" || flow.network !== "whatsapp" || data.on === "comment",
  );
  const post = data.post === "any" || data.post === "next" ? data.post : "one";

  return (
    <>
      <fieldset className="space-y-1.5">
        <legend className="mb-1.5 text-xs font-medium text-fg">{t("flows.start.on")}</legend>
        {starts.map((on) => (
          <label
            key={on}
            className={cn(
              "flex cursor-pointer items-start gap-2.5 rounded-md border px-3 py-2",
              data.on === on ? "border-neon bg-focused" : "border-glass hover:bg-hover-glass",
            )}
          >
            <input
              type="radio"
              name="flow-start"
              className="mt-0.5 h-4 w-4 shrink-0 accent-neon"
              checked={data.on === on}
              onChange={() => onChange((d) => ({ ...d, on }))}
            />
            <span>
              <span className="block text-sm text-fg">{t(`flows.start.${on}`)}</span>
              <span className="block text-xs text-fg-muted">{t(`flows.start.${on}Hint`)}</span>
            </span>
          </label>
        ))}
      </fieldset>

      {data.on === "comment" ? (
        <>
          <Field label={t("flows.start.post")}>
            {(ids) => (
              <Select
                {...ids}
                value={post}
                onChange={(e) =>
                  onChange((d) => ({ ...d, post: e.target.value === "one" ? "" : e.target.value }))
                }
              >
                <option value="any">{t("flows.start.postAny")}</option>
                <option value="next">{t("flows.start.postNext")}</option>
                <option value="one">{t("flows.start.postOne")}</option>
              </Select>
            )}
          </Field>
          {post === "one" && flow.network === "instagram" ? (
            <PostGrid
              accountId={accountId}
              inboxId={flow.inbox_id}
              value={data.post || null}
              onChange={(id) => onChange((d) => ({ ...d, post: id }))}
            />
          ) : null}
        </>
      ) : null}

      {data.on === "keyword" || data.on === "comment" ? (
        <WordsField
          label={t(data.on === "comment" ? "flows.start.commentWords" : "flows.start.words")}
          hint={t(data.on === "comment" ? "flows.start.commentWordsHint" : "flows.start.wordsHint")}
          words={data.words}
          onChange={(words) => onChange((d) => ({ ...d, words }))}
        />
      ) : null}

      {data.on === "comment" ? (
        <PublicReplies
          replies={data.public_replies}
          onChange={(public_replies, about) => onChange((d) => ({ ...d, public_replies }), about)}
        />
      ) : null}
    </>
  );
}

function PublicReplies({
  replies,
  onChange,
}: {
  replies: string[];
  onChange: (replies: string[], about?: string) => void;
}) {
  const t = useT();
  const [added, setAdded] = useState(false);
  return (
    <div className="space-y-1.5">
      <p className="text-xs font-medium text-fg">{t("flows.start.publicReplies")}</p>
      <p className="text-xs text-fg-muted">{t("flows.start.publicRepliesHint")}</p>
      {replies.map((reply, i) => (
        <div key={i} className="flex items-start gap-1">
          <Textarea
            rows={2}
            maxLength={1000}
            autoFocus={added}
            aria-label={t("flows.start.publicReply", { n: i + 1 })}
            value={reply}
            onChange={(e) =>
              onChange(
                replies.map((r, at) => (at === i ? e.target.value : r)),
                `reply-${i}`,
              )
            }
          />
          <RemoveButton
            label={t("flows.message.removeAnswer", {
              title: t("flows.start.publicReply", { n: i + 1 }),
            })}
            onClick={() => onChange(replies.filter((_, at) => at !== i))}
          />
        </div>
      ))}
      {replies.length < PUBLIC_REPLIES_MAX ? (
        <AddButton
          onClick={() => {
            onChange([...replies, ""]);
            setAdded(true);
          }}
        >
          {t("flows.start.addPublicReply")}
        </AddButton>
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------------------
// A message
// ---------------------------------------------------------------------------
const IMAGE_MAX_BYTES = 5 * 1024 * 1024;
type Answers = "none" | "buttons" | "options";

function MessageForm({ accountId, flow, notice, data, onChange, fresh }: FormProps<FlowMessage>) {
  const t = useT();
  const { network, limits } = flow;
  const room = textRoom(data, network, limits, notice);
  const answers: Answers =
    data.options.length > 0 ? "options" : data.buttons.length > 0 ? "buttons" : "none";
  const items = answers === "options" ? data.options : data.buttons;
  const optionsName = network === "instagram" ? "quickReplies" : "options";
  const most = answers === "options" ? (limits.options ?? 10) : (limits.buttons ?? 3);
  const longest = answers === "options" ? limits.option_title : limits.button_title;
  const [added, setAdded] = useState<string | null>(null);

  function setAnswers(next: Answers) {
    if (next === answers) return;
    onChange((d) => {
      const had = [...d.buttons, ...d.options].map(({ id, title }) => ({ id, title }));
      const kept = had.length > 0 ? had : [{ id: "a1", title: "" }];
      return {
        ...d,
        buttons: next === "buttons" ? kept : [],
        options: next === "options" ? kept : [],
      };
    });
  }

  function setItems(to: (items: FlowAnswer[]) => FlowAnswer[], about?: string) {
    onChange(
      (d) => (d.options.length > 0 ? { ...d, options: to(d.options) } : { ...d, buttons: to(d.buttons) }),
      about,
    );
  }

  return (
    <>
      <Field label={t("flows.message.text")}>
        {(ids) => (
          <div>
            <Textarea
              {...ids}
              rows={5}
              autoFocus={fresh}
              maxLength={TEXT_MAX}
              value={data.text}
              placeholder={t("flows.message.textPlaceholder")}
              onChange={(e) => onChange((d) => ({ ...d, text: e.target.value }), "text")}
            />
            {room ? (
              <p
                className={cn(
                  "text-right text-xs tabular-nums",
                  room.used > room.max ? "font-medium text-danger" : "text-fg-muted",
                )}
              >
                {t("flows.message.used", room)}
              </p>
            ) : null}
          </div>
        )}
      </Field>

      <ImageField
        accountId={accountId}
        image={data.image}
        onChange={(image) => onChange((d) => ({ ...d, image }))}
      />

      <div className="space-y-2">
        <p className="text-xs font-medium text-fg">{t("flows.message.answers")}</p>
        <SegmentedControl<Answers>
          size="sm"
          ariaLabel={t("flows.message.answers")}
          value={answers}
          onValueChange={setAnswers}
          options={[
            { value: "none", label: t("flows.message.none") },
            { value: "buttons", label: t("flows.message.buttons") },
            { value: "options", label: t(`flows.message.${optionsName}`) },
          ]}
        />
        {answers !== "none" ? (
          <p className="text-xs text-fg-muted">
            {t(`flows.message.${answers === "options" ? optionsName : "buttons"}Hint`, { max: most })}
            {answers === "buttons" && limits.links_mix === false
              ? ` ${t("flows.message.linkAlone")}`
              : null}
          </p>
        ) : null}
        {items.map((item, i) => (
          <AnswerRow
            key={item.id}
            n={i + 1}
            item={item}
            longest={longest}
            canLink={answers === "buttons"}
            fresh={item.id === added}
            onChange={(to, about) =>
              setItems((all) => all.map((a) => (a.id === item.id ? to(a) : a)), about)
            }
            onRemove={() => setItems((all) => all.filter((a) => a.id !== item.id))}
          />
        ))}
        {answers !== "none" && items.length < most ? (
          <AddButton
            onClick={() => {
              const id = freeId(items.map((a) => a.id), "a");
              setItems((all) => [...all, { id, title: "" }]);
              setAdded(id);
            }}
          >
            {t(answers === "options" ? "flows.message.addOption" : "flows.message.addButton")}
          </AddButton>
        ) : null}
      </div>
    </>
  );
}

function AnswerRow({
  n,
  item,
  longest,
  canLink,
  fresh,
  onChange,
  onRemove,
}: {
  n: number;
  item: FlowAnswer;
  longest: number | undefined;
  canLink: boolean;
  fresh: boolean;
  onChange: (to: (item: FlowAnswer) => FlowAnswer, about?: string) => void;
  onRemove: () => void;
}) {
  const t = useT();
  const name = item.title || t("flows.message.title", { n });
  return (
    <div className="space-y-2 rounded-md border border-glass bg-surface-2/40 p-2">
      <div className="flex items-center gap-1">
        <Input
          className="h-9"
          autoFocus={fresh}
          aria-label={t("flows.message.title", { n })}
          placeholder={t("flows.message.title", { n })}
          value={item.title}
          maxLength={longest}
          onChange={(e) => onChange((a) => ({ ...a, title: e.target.value }), `title-${item.id}`)}
        />
        <RemoveButton label={t("flows.message.removeAnswer", { title: name })} onClick={onRemove} />
      </div>
      {canLink ? (
        <SegmentedControl
          size="sm"
          ariaLabel={t("flows.message.does", { title: name })}
          value={item.url === undefined ? "on" : "link"}
          onValueChange={(does) =>
            onChange(({ id, title, url = "" }) => (does === "link" ? { id, title, url } : { id, title }))
          }
          options={[
            { value: "on", label: t("flows.message.goesOn") },
            { value: "link", label: t("flows.message.opensLink") },
          ]}
        />
      ) : null}
      {item.url !== undefined ? (
        <Input
          className="h-9"
          type="url"
          inputMode="url"
          aria-label={t("flows.message.link")}
          placeholder="https://"
          value={item.url}
          onChange={(e) => onChange((a) => ({ ...a, url: e.target.value }), `url-${item.id}`)}
        />
      ) : null}
    </div>
  );
}

function ImageField({
  accountId,
  image,
  onChange,
}: {
  accountId: string;
  image: string;
  onChange: (image: string) => void;
}) {
  const t = useT();
  const input = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function upload(file: File) {
    if (!["image/jpeg", "image/png"].includes(file.type) || file.size > IMAGE_MAX_BYTES) {
      setError(t("flows.message.imageRules"));
      return;
    }
    setError(null);
    setUploading(true);
    try {
      onChange((await uploadAttachment(accountId, file)).external_url);
    } catch {
      setError(t("flows.message.imageFailed"));
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="space-y-1.5">
      <input
        ref={input}
        type="file"
        accept="image/jpeg,image/png"
        className="hidden"
        aria-label={t("flows.message.addImage")}
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) void upload(file);
        }}
      />
      {image ? (
        <div className="relative w-fit">
          {/* eslint-disable-next-line @next/next/no-img-element -- our own storage */}
          <img
            src={uploadedFileUrl(accountId, image)}
            alt={t("flows.block.image")}
            className="max-h-40 rounded-md border border-glass object-contain"
          />
          <span className="absolute right-1 top-1 rounded-md bg-surface">
            <RemoveButton label={t("flows.message.removeImage")} onClick={() => onChange("")} />
          </span>
        </div>
      ) : (
        <Button
          type="button"
          size="sm"
          variant="secondary"
          loading={uploading}
          onClick={() => input.current?.click()}
        >
          <ImagePlus className="h-4 w-4" aria-hidden />
          {t("flows.message.addImage")}
        </Button>
      )}
      {error ? (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------------------
// A condition
// ---------------------------------------------------------------------------
const TESTS: FlowCondition["test"][] = ["label", "stage", "words", "open", "follows"];

function ConditionForm({ accountId, flow, data, onChange, fresh }: FormProps<FlowCondition>) {
  const t = useT();
  const tests = TESTS.filter(
    (test) => test !== "follows" || flow.network !== "whatsapp" || data.test === "follows",
  );
  const setValue = (value: string) => onChange((d) => ({ ...d, value }));

  return (
    <>
      <Field label={t("flows.condition.test")}>
        {(ids) => (
          <Select
            {...ids}
            autoFocus={fresh}
            value={data.test}
            onChange={(e) =>
              onChange((d) => ({ ...d, test: e.target.value as FlowCondition["test"], value: "" }))
            }
          >
            {tests.map((test) => (
              <option key={test} value={test}>
                {t(`flows.condition.${test}`)}
              </option>
            ))}
          </Select>
        )}
      </Field>
      {data.test === "label" ? (
        <LabelField accountId={accountId} value={data.value} onChange={setValue} />
      ) : data.test === "stage" ? (
        <StageField accountId={accountId} value={data.value} onChange={setValue} />
      ) : data.test === "words" ? (
        <WordsField
          label={t("flows.start.words")}
          hint={t("flows.start.wordsHint")}
          words={data.words}
          onChange={(words) => onChange((d) => ({ ...d, words }))}
        />
      ) : data.test === "open" ? (
        <p className="text-xs text-fg-muted">
          {t("flows.condition.openHint")}{" "}
          <SettingsLink accountId={accountId} page="working_hours">
            {t("flows.condition.openLink")}
          </SettingsLink>
        </p>
      ) : (
        <p className="text-xs text-fg-muted">{t("flows.condition.followsHint")}</p>
      )}
    </>
  );
}

// ---------------------------------------------------------------------------
// A wait
// ---------------------------------------------------------------------------
function WaitForm({ flow, data, onChange, fresh }: FormProps<FlowWait>) {
  const t = useT();
  const [unit, setUnit] = useState(data.minutes > 0 && data.minutes % 60 === 0 ? 60 : 1);
  const [typed, setTyped] = useState("");
  const minutesOf = (text: string, each: number) => Math.round(Number(text) * each) || 0;
  // As it was typed («», «1.»), while it is what the block has.
  const amount =
    minutesOf(typed, unit) === data.minutes ? typed : String(data.minutes / unit);

  function set(nextAmount: string, nextUnit: number) {
    setTyped(nextAmount);
    setUnit(nextUnit);
    const minutes = minutesOf(nextAmount, nextUnit);
    onChange((d) => ({ ...d, minutes }), "minutes");
  }

  return (
    <>
      <Field label={t("flows.wait.length")} hint={t("flows.wait.hint")}>
        {(ids) => (
          <div className="flex gap-2">
            <Input
              {...ids}
              type="number"
              inputMode="numeric"
              min={1}
              max={Math.floor(flow.limits.wait / unit)}
              autoFocus={fresh}
              value={amount}
              onChange={(e) => set(e.target.value, unit)}
            />
            <Select
              aria-label={t("flows.wait.unit")}
              value={unit}
              onChange={(e) => set(amount, Number(e.target.value))}
            >
              <option value={1}>{t("flows.wait.minutes")}</option>
              <option value={60}>{t("flows.wait.hours")}</option>
            </Select>
          </div>
        )}
      </Field>
      <CheckField
        label={t("flows.wait.stop")}
        checked={data.stop_if_writes}
        onChange={(stop_if_writes) => onChange((d) => ({ ...d, stop_if_writes }))}
      />
    </>
  );
}

// ---------------------------------------------------------------------------
// An action
// ---------------------------------------------------------------------------
const DOES: FlowAction["do"][] = [
  "add_label",
  "remove_label",
  "set_stage",
  "assign_agent",
  "assign_team",
  "private_note",
  "opportunity",
  "hand_to_ai",
];

function ActionForm({ accountId, data, onChange, fresh }: FormProps<FlowAction>) {
  const t = useT();
  const value = data.value === null ? "" : String(data.value);
  const setText = (text: string) => onChange((d) => ({ ...d, value: text }), "value");
  const setId = (id: string) => onChange((d) => ({ ...d, value: Number(id) || null }));

  return (
    <>
      <Field label={t("flows.action.do")}>
        {(ids) => (
          <Select
            {...ids}
            autoFocus={fresh}
            value={data.do}
            onChange={(e) => onChange(() => ({ do: e.target.value as FlowAction["do"], value: "" }))}
          >
            {DOES.map((does) => (
              <option key={does} value={does}>
                {t(`flows.action.${does}`)}
              </option>
            ))}
          </Select>
        )}
      </Field>
      {data.do === "add_label" || data.do === "remove_label" ? (
        <LabelField accountId={accountId} value={value} onChange={setText} />
      ) : data.do === "set_stage" ? (
        <StageField accountId={accountId} value={value} onChange={setText} />
      ) : data.do === "assign_agent" ? (
        <PersonField accountId={accountId} value={value} onChange={setId} />
      ) : data.do === "assign_team" ? (
        <TeamField accountId={accountId} value={value} onChange={setId} />
      ) : data.do === "private_note" ? (
        <Field label={t("flows.action.note")}>
          {(ids) => (
            <Textarea
              {...ids}
              rows={4}
              maxLength={TEXT_MAX}
              value={value}
              placeholder={t("flows.action.notePlaceholder")}
              onChange={(e) => setText(e.target.value)}
            />
          )}
        </Field>
      ) : data.do === "opportunity" ? (
        <Field label={t("flows.action.opportunityName")} hint={t("flows.action.opportunityHint")}>
          {(ids) => (
            <Input {...ids} value={value} maxLength={255} onChange={(e) => setText(e.target.value)} />
          )}
        </Field>
      ) : (
        <p className="text-xs text-fg-muted">{t("flows.action.aiHint")}</p>
      )}
    </>
  );
}

// ---------------------------------------------------------------------------
// The account's own things
// ---------------------------------------------------------------------------
type OwnFieldProps = { accountId: string; value: string; onChange: (value: string) => void };

/** With none to pick, where they are made. */
function OwnField({
  accountId,
  value,
  onChange,
  label,
  choices,
  none,
  page,
}: OwnFieldProps & { label: string; choices: Choice[] | undefined; none?: string; page?: string }) {
  const t = useT();
  const hint =
    choices?.length === 0 && none && page ? (
      <>
        {none}{" "}
        <SettingsLink accountId={accountId} page={page}>
          {t("flows.action.settings")}
        </SettingsLink>
      </>
    ) : undefined;
  return <PickField label={label} hint={hint} value={value} choices={choices ?? []} onChange={onChange} />;
}

function LabelField(props: OwnFieldProps) {
  const t = useT();
  const labels = useLabels(props.accountId).data;
  return (
    <OwnField
      {...props}
      label={t("flows.action.label")}
      choices={labels?.map(({ title }) => ({ value: title, label: title }))}
      none={t("flows.action.noLabels")}
      page="labels"
    />
  );
}

function StageField(props: OwnFieldProps) {
  const t = useT();
  const settings = useLifecycleSettings(props.accountId).data;
  return (
    <OwnField
      {...props}
      label={t("flows.action.stage")}
      choices={
        settings &&
        (settings.enabled ? settings.stages : []).map(({ key, name, emoji }) => ({
          value: key,
          label: `${emoji} ${name}`.trim(),
        }))
      }
      none={t("flows.action.noStages")}
      page="lifecycle"
    />
  );
}

function PersonField(props: OwnFieldProps) {
  const t = useT();
  const people = useAgents(props.accountId).data;
  return (
    <OwnField
      {...props}
      label={t("flows.action.person")}
      choices={people?.map(({ id, name }) => ({ value: String(id), label: name }))}
    />
  );
}

function TeamField(props: OwnFieldProps) {
  const t = useT();
  const teams = useTeams(props.accountId).data;
  return (
    <OwnField
      {...props}
      label={t("flows.action.team")}
      choices={teams?.map(({ id, name }) => ({ value: String(id), label: name }))}
      none={t("flows.action.noTeams")}
      page="teams"
    />
  );
}

/** In another tab: the flow stays open. */
function SettingsLink({
  accountId,
  page,
  children,
}: {
  accountId: string;
  page: string;
  children: ReactNode;
}) {
  return (
    <Link
      href={`/accounts/${accountId}/settings/${page}`}
      target="_blank"
      className="font-medium text-info underline-offset-2 hover:underline"
    >
      {children}
    </Link>
  );
}

function RemoveButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      className="shrink-0 rounded-md p-2 text-fg-muted hover:bg-hover-glass hover:text-danger"
    >
      <X className="h-4 w-4" aria-hidden />
    </button>
  );
}

function AddButton({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <Button type="button" size="sm" variant="ghost" onClick={onClick}>
      <Plus className="h-4 w-4" aria-hidden />
      {children}
    </Button>
  );
}
