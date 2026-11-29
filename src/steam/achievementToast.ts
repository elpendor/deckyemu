/**
 * Steam's own achievement notification, for an achievement Steam knows
 * nothing about.
 *
 * Steam draws a notification by type, from a protobuf message that carries
 * everything shown: the name, description and app are not looked up. So a
 * RetroAchievements unlock appears exactly as a Steam one does, over the game,
 * with Steam's sound, queue and Do Not Disturb.
 *
 * Two things are found in Steam's build: the message class, by the class name
 * it reports, and the type's number, read from the table of notification types
 * by its "Achievement" test label. Either missing and nothing is shown; the
 * lookup is reported like every other.
 *
 * Not re-exported from the package: it reads Steam's webpack registry, which
 * does not exist under Node. See index.ts.
 */

import { findExport, findModule, findSource, noteLookup, once } from "../steamui/webpack";
import { notificationStore } from "./client";

interface Message {
  serializeBinary(): Uint8Array;
}
interface MessageClass {
  new (): { getClassName(): string };
  fromObject(fields: Record<string, unknown>): Message;
}

const CLASS = "CClientNotificationAchievement";

const messageClass = once(() =>
  findExport<MessageClass>(
    "achievement notification message",
    findModule("achievement notification message", [`"${CLASS}"`]),
    (value) => {
      const candidate = value as MessageClass;
      return typeof candidate === "function" && "fromObject" in candidate && new candidate().getClassName() === CLASS;
    },
  ),
);

/**
 * The type's number. The table of types names it only by a minified key, as
 * `[x.y.KEY]:{proto:...,strTest:"Achievement"}`; the enum holding that key,
 * with the numbers, is exported from the message module.
 */
const achievementType = once((): number | null => {
  const table = findSource("notification types", ['strTest:"Achievement"']);
  // Vite's build (beta) writes the number itself: `5:{proto:...}`.
  const literal = table?.match(/[,{](\d+):\{[^{}]*strTest:[`"]Achievement[`"]/)?.[1];
  if (literal) {
    noteLookup("achievement notification type", true);
    return Number(literal);
  }
  const key = table?.match(/\[\w+\.\w+\.(\w+)\]:\{[^{}]*strTest:"Achievement"/)?.[1];
  const messages = findModule("achievement notification message", [`"${CLASS}"`]);
  for (const value of Object.values(messages ?? {})) {
    const number = key && value && typeof value === "object" ? (value as Record<string, unknown>)[key] : undefined;
    if (typeof number === "number") {
      noteLookup("achievement notification type", true);
      return number;
    }
  }
  noteLookup("achievement notification type", false);
  return null;
});

export interface AchievementToast {
  appId: number;
  title: string;
  description: string;
  /** Steam shows the game's art in the toast, not this. */
  imageUrl: string;
  /** Share of players who have it, 0 to 100. */
  rarity: number;
}

/** Show it; false if Steam's build no longer has what this needs. */
export function showAchievementToast(toast: AchievementToast): boolean {
  const store = notificationStore();
  const Class = messageClass();
  const type = achievementType();
  if (!store?.OnNotification || !Class || type === null) return false;
  try {
    const message = Class.fromObject({
      achievement_id: `deckyemu-${toast.title}`,
      appid: toast.appId,
      name: toast.title,
      description: toast.description,
      image_url: toast.imageUrl,
      achieved: true,
      rtime_unlocked: Math.floor(Date.now() / 1000),
      global_achieved_pct: toast.rarity,
    });
    store.OnNotification(store.m_nNextTestNotificationID++, type, message.serializeBinary());
    return true;
  } catch (error) {
    console.error("[deckyemu] could not show an achievement notification", error);
    return false;
  }
}
