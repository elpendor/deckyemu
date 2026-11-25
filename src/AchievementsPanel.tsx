import { ButtonItem, Field, PanelSection, PanelSectionRow, ToggleField } from "./steamui";
import { toaster } from "./host";
import { useCallback, useEffect, useState } from "react";

import {
  type Core,
  cheevosSignOut,
  cheevosStatus,
  listCores,
  realCores,
  setSettings,
  type CheevosStatus,
} from "./backend";
import { CheevosPhoneModal } from "./CheevosPhoneModal";
import { openModal } from "./modalStack";
import { callWithRetry } from "./timeout";

/**
 * Why some cores answer "achievements are unsupported" at launch.
 *
 * RetroAchievements reads the emulated console's memory as the game runs, so a
 * core that publishes no memory map cannot take part -- there is nothing to
 * read. It is a property of the core, not of the game or the account, and
 * nothing this plugin sets can change it. The fix is always to run that system
 * on a different core.
 */
const UNSUPPORTED_EXPLANATION =
  "Achievements work by watching the emulated console's memory, so a core that does not publish a memory map cannot support them — RetroArch says so when the game starts. It depends on the core, not on your account or the ROM. Supported here means the core can take part, not that every game has achievements.";

/**
 * The one thing that must not be discovered by accident.
 *
 * RetroArch defaults hardcore *on*, and hardcore is not a difficulty setting:
 * it turns off save states, rewind, slowdown and cheats, which on a handheld is
 * most of how people actually play. So it defaults off here and says what it
 * costs, rather than being a word next to a switch.
 */
const HARDCORE_DESCRIPTION =
  "Achievements only count in hardcore mode on the hardcore leaderboard. It disables save states, rewind, slowdown and cheats for games launched from here. Off is the normal way to play; achievements still unlock.";

/**
 * Signing in to RetroAchievements and switching it on for launched games.
 *
 * Signing in is done on a phone or PC, by QR code (CheevosPhoneModal): it
 * takes a username, a password and the web API key, which is copied from the
 * account's settings page, and typing those on the Deck is the worst way to.
 * RetroAchievements has no OAuth or device-code flow, so the password is
 * unavoidable; only the Connect token it returns is kept.
 */
export function AchievementsPanel() {
  const [status, setStatus] = useState<CheevosStatus | null>(null);
  const [busy, setBusy] = useState(false);
  // Installed cores grouped by what their .info file declares. Named rather than
  // described in the abstract: "BlastEm cannot" is actionable, "some cores
  // cannot" is not.
  const [cores, setCores] = useState<Core[]>([]);

  const load = useCallback(() => {
    callWithRetry(cheevosStatus).then(setStatus).catch(() => undefined);
  }, []);

  useEffect(load, [load]);

  useEffect(() => {
    callWithRetry(listCores)
      .then((all) => setCores(realCores(all)))
      .catch(() => undefined);
  }, []);

  const named = (support: Core["cheevos"]) =>
    cores
      .filter((core) => core.cheevos === support)
      .map((core) => core.short_name)
      // A middle dot, not a comma: core names carry hyphens and slashes of their
      // own ("Sega - Mega Drive - Genesis"), and a comma disappears among them.
      .join(" · ");

  const patch = useCallback(
    async (changes: Record<string, unknown>) => {
      try {
        await setSettings(changes);
        load();
      } catch (error) {
        console.error("[deckyemu] could not save achievement settings", error);
      }
    },
    [load],
  );

  const signIn = useCallback(() => openModal(<CheevosPhoneModal onChanged={load} />), [load]);

  const signOut = useCallback(async () => {
    setBusy(true);
    try {
      await cheevosSignOut();
      toaster.toast({
        title: "Signed out",
        body: "RetroArch's own achievements login is untouched.",
      });
      load();
    } finally {
      setBusy(false);
    }
  }, [load]);

  if (!status) {
    return (
      <PanelSection title="Achievements">
        <PanelSectionRow>
          <Field label="Loading..." />
        </PanelSectionRow>
      </PanelSection>
    );
  }

  return (
    <PanelSection title="Achievements">
      {status.signed_in ? (
        <>
          <PanelSectionRow>
            <ToggleField
              label="Track RetroAchievements"
              description={`Signed in as ${status.username}. Achievements need a supported core and an exact ROM match — a dump that does not match any known version earns nothing, silently.`}
              checked={status.enabled}
              onChange={(value) => void patch({ cheevos_enable: value })}
              disabled={busy}
            />
          </PanelSectionRow>

          {status.enabled && (
            <PanelSectionRow>
              <ToggleField
                label="Hardcore mode"
                description={HARDCORE_DESCRIPTION}
                checked={status.hardcore}
                onChange={(value) => void patch({ cheevos_hardcore: value })}
                disabled={busy}
              />
            </PanelSectionRow>
          )}

          {status.enabled && (
            <PanelSectionRow>
              <ToggleField
                label="Show unlocks as Steam notifications"
                description="An unlock appears the way a Steam achievement does, in place of RetroArch's own popup."
                checked={status.steam_toasts}
                onChange={(value) => void patch({ cheevos_steam_toasts: value })}
                disabled={busy}
              />
            </PanelSectionRow>
          )}

          {status.enabled && !status.steam_toasts && (
            <PanelSectionRow>
              <ToggleField
                label="Unlock sound"
                description="Plays a chime with the popup when an achievement unlocks."
                checked={status.unlock_sound}
                onChange={(value) => void patch({ cheevos_unlock_sound: value })}
                disabled={busy}
              />
            </PanelSectionRow>
          )}

          {status.enabled && cores.length > 0 && (
            <>
              <PanelSectionRow>
                <Field label="Core compatibility" description={UNSUPPORTED_EXPLANATION} />
              </PanelSectionRow>

              <PanelSectionRow>
                <Field
                  label="Supported"
                  description={named("yes") || "None of your installed cores."}
                />
              </PanelSectionRow>

              <PanelSectionRow>
                <Field
                  label="Unsupported"
                  description={named("no") || "None — every installed core can take part."}
                />
              </PanelSectionRow>

              {/* Only when there are any. A core whose .info file omits the field
                  has not refused, and guessing either way would state something
                  the file does not say. */}
              {named("unknown") && (
                <PanelSectionRow>
                  <Field
                    label="Not declared"
                    description={`${named("unknown")} — their core info does not say either way, so the only way to find out is to launch a game and read RetroArch's own notice.`}
                  />
                </PanelSectionRow>
              )}
            </>
          )}

          {/* Signed in before the key was asked for: once more, with it. */}
          {!status.web_key_set && (
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                onClick={signIn}
                disabled={busy}
                description="Your sign-in has no web API key, which lists every achievement in a game. Sign in again to add it."
              >
                Sign in again from your phone
              </ButtonItem>
            </PanelSectionRow>
          )}

          <PanelSectionRow>
            <ButtonItem
              layout="below"
              onClick={() => void signOut()}
              disabled={busy}
              description="Forgets the sign-in and the key stored here. RetroArch's own achievements login is left alone."
            >
              Sign out
            </ButtonItem>
          </PanelSectionRow>
        </>
      ) : (
        <>
          <PanelSectionRow>
            <Field description="Unlocks achievements in supported cores, with a free retroachievements.org account. You sign in on a phone or PC: scan the code, then enter your username, password and web API key there." />
          </PanelSectionRow>

          <PanelSectionRow>
            <ButtonItem layout="below" onClick={signIn}>
              Sign in from your phone
            </ButtonItem>
          </PanelSectionRow>
        </>
      )}
    </PanelSection>
  );
}
