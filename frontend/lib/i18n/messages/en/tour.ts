import type { tour as es } from "../es/tour";
import type { Strings } from "../types";

export const tour: Strings<typeof es> = {
  open: "Take the tour",
  step: "{at} of {total}",
  welcome: {
    title: "Welcome to AloStudio",
    titleNamed: "Welcome to AloStudio, {name}",
    text: "In a minute we'll show you where the main things are. If you'd rather see it later, it's in your user menu, at the top right.",
    start: "Show me",
    later: "Not now",
  },
  menu: "This button opens the menu, with every section.",
  calendar: "Schedule posts for your social networks and see which ones have gone out.",
  agent: "Ask for something in your own words, like finding a conversation or drafting a post. Before changing anything it shows you, so you can confirm.",
  conversations: "Messages from WhatsApp, Instagram, Messenger and any other channel you connect arrive here. You answer them all from one place.",
  crm: "Your contacts, ongoing sales, tasks and the appointment calendar.",
  settings: "Connect your channels, add your team and set up the AI that answers your customers.",
  settingsAgent: "Your profile, your language and which alerts you get.",
  help: "Can't find something? Ask here and it guides you around the screen.",
  ready: {
    title: "That's it, you know the essentials",
    connect: "The first step is connecting a channel: that's when messages start arriving.",
    again: "You can repeat this tour whenever you like from your user menu.",
    connectButton: "Connect a channel",
    explore: "Look around on my own",
  },
  back: "Back",
  next: "Next",
  close: "Leave the tour",
};
