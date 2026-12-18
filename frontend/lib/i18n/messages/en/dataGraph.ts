import type { dataGraph as es } from "../es/dataGraph";
import type { Strings } from "../types";

export const dataGraph: Strings<typeof es> = {
  title: "Relations",
  intro: "What it is linked to in the account: conversations, opportunities, appointments, products, campaigns, ads and agents. Tap a contact or a conversation to open it.",
  depthLabel: "Reach",
  depth1: "Direct",
  depth2: "Two steps",
  loadFailed: "The relations couldn't be loaded.",
  empty: "No relations yet.",
  truncated: "There are more relations than fit: showing the first ones.",
  graphLabel: "Drawing of the relations",
  kinds: {
    contact: "Contact",
    conversation: "Conversation",
    product: "Product",
    campaign: "Campaign",
    ad: "Ad",
    agent: "Agent",
    opportunity: "Opportunity",
    appointment: "Appointment",
    company: "Company",
    label: "Label",
    post: "Post",
  },
};
