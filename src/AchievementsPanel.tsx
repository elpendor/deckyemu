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
 * RetroAchievements reads the emulated console's memory as the game runs. Most
 * cores allow it, some say so in their core info, and the rest say nothing:
 * a core declaring no memory map still worked on the Deck. So only RetroArch's
 * notice at launch is certain, and this says that rather than guessing.
 */
const UNSUPPORTED_EXPLANATION =
  "Achievements work by watching the emulated console's memory. Most cores allow it; if one can't, RetroArch says so when the game starts, and that system needs another core. A game also needs a set on RetroAchievements for that exact ROM.";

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
              description={`Signed in as ${status.username}. Achievements need a supported core and a known ROM version. With any other ROM you won't earn achievements, and nothing will tell you.`}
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

              {named("yes") && (
                <PanelSectionRow>
                  <Field label="Supported" description={named("yes")} />
                </PanelSectionRow>
              )}

              {/* Not "unsupported": a core whose info says nothing, or says it
                  has no memory map, has still worked. */}
              {named("unknown") && (
                <PanelSectionRow>
                  <Field
                    label="Not stated by the core"
                    description={`${named("unknown")}. Most of these work too; RetroArch tells you at launch if one doesn't.`}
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
            <Field description="Unlocks achievements in supported cores, with a free retroachievements.org account. Scan the code to sign in on a phone or PC; you'll need your username, password and web API key." />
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
