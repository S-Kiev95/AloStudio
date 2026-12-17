/**
 * The visitor's texts in the seven languages. For the server only: importing
 * it from the browser's code would bring every language with it. The window
 * gets its own as a prop.
 */
import type { Locale } from "../config";
import { de } from "./de";
import { en } from "./en";
import { es, type WebChatText } from "./es";
import { fr } from "./fr";
import { ja } from "./ja";
import { ko } from "./ko";
import { pt } from "./pt";

export type { WebChatText };

export const WEB_CHAT: Record<Locale, WebChatText> = { es, en, pt, fr, de, ja, ko };
