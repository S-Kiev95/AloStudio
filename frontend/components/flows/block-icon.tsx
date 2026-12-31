import {
  Bot,
  Clock,
  Flag,
  HandCoins,
  type LucideIcon,
  MessageSquareText,
  Play,
  Split,
  StickyNote,
  Tag,
  UserRound,
  UsersRound,
} from "lucide-react";

import { type GlassColor, GlassIcon } from "@/components/ui/glass-icon";
import type { FlowAction, FlowBlock, FlowKind } from "@/lib/api/flows";

const KIND_LOOK: Record<FlowKind, [LucideIcon, GlassColor]> = {
  start: [Play, "green"],
  message: [MessageSquareText, "blue"],
  condition: [Split, "purple"],
  wait: [Clock, "graphite"],
  action: [Tag, "teal"],
};

const ACTION_ICONS: Record<FlowAction["do"], LucideIcon> = {
  add_label: Tag,
  remove_label: Tag,
  set_stage: Flag,
  assign_agent: UserRound,
  assign_team: UsersRound,
  private_note: StickyNote,
  opportunity: HandCoins,
  hand_to_ai: Bot,
};

/** The tile of a kind of block. Orange is the AI's (DESIGN-SYSTEM.md). */
export function KindIcon({ kind, does }: { kind: FlowKind; does?: FlowAction["do"] }) {
  const [KindGlyph, color] = KIND_LOOK[kind];
  const Glyph = does ? ACTION_ICONS[does] : KindGlyph;
  return (
    <GlassIcon color={does === "hand_to_ai" ? "orange" : color} size={26}>
      <Glyph />
    </GlassIcon>
  );
}

export function BlockIcon({ block }: { block: FlowBlock }) {
  return <KindIcon kind={block.kind} does={block.kind === "action" ? block.data.do : undefined} />;
}
