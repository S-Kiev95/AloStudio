import type { settingsHours as es } from "../es/settingsHours";
import type { Strings } from "../types";

export const settingsHours: Strings<typeof es> = {
  saveFailed: "Couldn't save the schedule.",
  loading: "Loading schedule…",
  loadFailed: "Couldn't load the schedule.",
  weekly: "Weekly schedule",
  useHours: "Use these hours in the inbox",
  useHoursHint: "The AI only offers appointments within these hours, the voice AI uses them for “out of hours” and to pass calls on live, and your website chat says when nobody is there.",
  timezone: "Time zone",
  closed: "Closed",
  allDay: "24 hours",
  opens: "Opens",
  closes: "Closes",
  inboxesLoadFailed: "Couldn't load the inboxes.",
  noInboxes: "No inboxes connected yet.",
};
