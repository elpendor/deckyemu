import {
  ButtonItem,
  ConfirmModal,
  DropdownItem,
  Field,
  Navigation,
  PanelSection,
  PanelSectionRow,
  TextField,
  type SingleDropdownOption,
} from "./steamui";
import { toaster } from "./host";
import { useCallback, useEffect, useRef, useState } from "react";

import {
  getSettings,
  igdbSignOut,
  missingMetadata,
  setSettings,
  validateSgdbKey,
  type PluginSettings,
} from "./backend";
import type { FillPlan, FillResult } from "./fillMissing";
import { fillProgress, onFillProgress, startFill, type FillProgress } from "./fillRun";
import { reloadGameDetails } from "./gameDetails";
import { logError } from "./logError";
import { plural } from "./plural";
import { IgdbPhoneModal } from "./IgdbPhoneModal";
import { openModal } from "./modalStack";
import { callWithRetry } from "./timeout";
import { pasteInto } from "./pasteText";
import { showFailure } from "./showFailure";

const ART_SOURCE_OPTIONS: SingleDropdownOption[] = [
  { data: "auto", label: "Both" },
  { data: "libretro", label: "libretro only" },
  { data: "sgdb", label: "SteamGridDB only" },
];

// The detail lives here, so the dropdown's own label fits its box.
const ART_SOURCE_DESCRIPTIONS: Record<string, string> = {
  auto: "SteamGridDB first, then libretro's thumbnails for what it lacks.",
  libretro: "libretro's box art alone, with no heroes or logos.",
  sgdb: "SteamGridDB alone. Needs the key below.",
};

const SGDB_ORIGIN = "https://www.steamgriddb.com";

/** Where a SteamGridDB key is generated. */
const SGDB_KEY_URL = `${SGDB_ORIGIN}/profile/preferences/api`;

/**
 * Sign in to SteamGridDB without leaving Game Mode.
 *
 * SteamGridDB authenticates through Steam OpenID, but its own "Login via Steam"
 * button calls `window.open()`, and Steam's in-app browser ignores that -- so
 * the button does nothing in Game Mode and the key appears unobtainable without
 * a desktop browser.
 *
 * This is the same URL the site builds, navigated to in the current tab so no
 * popup is involved. Steam's in-app browser is already authenticated to
 * steamcommunity.com, so this usually completes with no typing; if the session
 * has lapsed, Steam's own sign-in form appears, which works fine on a Deck.
 * `mobileminimal=1` is what the site itself passes, and renders a lighter page.
 *
 * It ends on a blank page rather than anywhere useful: `/login/steam` is a JSON
 * endpoint the site only ever opens as a popup, which signals its opener and is
 * closed. There is no page to land on and no redirect parameter to aim it
 * somewhere better, hence step 2 being a separate button.
 */
const SGDB_STEAM_LOGIN_URL = `https://steamcommunity.com/openid/login?${new URLSearchParams({
  "openid.ns": "http://specs.openid.net/auth/2.0",
  "openid.mode": "checkid_setup",
  "openid.identity": "http://specs.openid.net/auth/2.0/identifier_select",
  "openid.claimed_id": "http://specs.openid.net/auth/2.0/identifier_select",
  "openid.realm": SGDB_ORIGIN,
  "openid.return_to": `${SGDB_ORIGIN}/login/steam`,
  mobileminimal: "1",
}).toString()}`;

/**
 * Which step was last pressed, so focus can be put back on it.
 *
 * Module scope on purpose: opening the browser navigates the whole UI away and
 * unmounts this panel, so state or a ref would be rebuilt empty on the way back.
 * Coming back to the top of the list means hunting for your place in a
 * three-step sequence with a thumbstick.
 */
let lastStep: "signin" | "key" | "paste" | null = null;

/**
 * Ask Steam to focus this step on mount, if it is the one you left from.
 *
 * `autoFocus` is missing from our `ButtonItem` typings but reaches the
 * focusable Steam renders: the component spreads every prop it does not
 * recognise onto it, and its own nav code reads `autoFocus` (`BWantsAutoFocus`)
 * to claim focus as it mounts. Going through Steam's focus manager rather than
 * calling `.focus()` on the DOM node is deliberate -- a plain `.focus()` does
 * make the button `document.activeElement`, but Steam's manager never learns
 * about it, so the focus ring stays where it was and the gamepad still moves
 * from the old position.
 */
function focusIfResuming(step: typeof lastStep): { autoFocus?: true } {
  return lastStep === step ? { autoFocus: true } : {};
}

/** The end of a fill-in, said once: what got filled, found empty, or failed. */
function showFillResult(result: FillResult) {
  const names = (titles: string[]) =>
    `${titles.slice(0, 12).join(", ")}${titles.length > 12 ? `, and ${titles.length - 12} more` : ""}`;
  const said = [
    result.filled.length === result.total
      ? `All ${plural(result.total, "game")} got artwork or details.`
      : `${result.filled.length} of ${plural(result.total, "game")} got artwork or details.`,
    result.failed.length
      ? `IGDB or the artwork source couldn't be reached for ${names(result.failed)}. Try again later.`
      : "",
    result.empty.length ? `Nothing close enough was found for ${names(result.empty)}.` : "",
  ];
  const title =
    result.filled.length > 0 ? "Filled in" : result.failed.length > 0 ? "Couldn't reach the sources" : "Nothing found";
  openModal(
    <ConfirmModal strTitle={title} strDescription={said.filter(Boolean).join(" ")} strOKButtonText="Close" bAlertDialog />,
  );
}

/** What a fill-in would do, or that there is nothing to. */
function missingSentence(plan: FillPlan & { igdb: boolean }): string {
  const lack = (count: number, what: string) => `${plural(count, "game")} ${count === 1 ? "lacks" : "lack"} ${what}`;
  const parts = [];
  if (plan.art.length) parts.push(lack(plan.art.length, "artwork"));
  if (plan.details.length) parts.push(lack(plan.details.length, "details"));
  if (parts.length) return `${parts.join(", ")}.`;
  return plan.igdb
    ? "Every game has its artwork and details."
    : "Every game has its artwork. Sign in to IGDB above for details too.";
}

/**
 * Saving or removing the key swaps the buttons, and the one pressed goes with
 * them; this hands focus to the button that takes its place, once.
 */
let swapFocus: "signin" | "remove" | null = null;

function takeSwapFocus(step: typeof swapFocus): { autoFocus?: true } {
  if (swapFocus !== step) return {};
  swapFocus = null;
  return { autoFocus: true };
}

/**
 * Where artwork and game details come from: the SteamGridDB key that unlocks
 * the better artwork, the IGDB sign-in, and filling in what either lacks.
 *
 * Its own tab because getting a key is a multi-step errand through an external
 * browser; wedged into Settings between notification toggles and collection
 * naming, it read as one more option rather than a sequence to follow.
 */
export function MetadataPanel() {
  const [settings, setLocalSettings] = useState<PluginSettings | null>(null);
  const [keyInput, setKeyInput] = useState("");
  const [savingKey, setSavingKey] = useState(false);
  // TextField is not ref-forwarding, so reach the <input> through a wrapper.
  const keyBoxRef = useRef<HTMLDivElement>(null);

  // Undefined while counting; null when counting failed.
  const [plan, setPlan] = useState<(FillPlan & { igdb: boolean }) | null | undefined>(undefined);
  const [filling, setFilling] = useState<FillProgress | null>(fillProgress);
  useEffect(() => onFillProgress(() => setFilling(fillProgress())), []);

  const load = useCallback(() => {
    callWithRetry(getSettings).then(setLocalSettings).catch(() => undefined);
    missingMetadata()
      .then(setPlan)
      .catch((error) => {
        logError("could not count what is missing", error);
        setPlan(null);
      });
  }, []);
  useEffect(load, [load]);
  // A run started before this panel opened still refreshes it when it ends.
  const wasFilling = useRef(filling !== null);
  useEffect(() => {
    if (wasFilling.current && !filling) load();
    wasFilling.current = filling !== null;
  }, [filling, load]);

  const fill = useCallback(async () => {
    if (!plan) return;
    const result = await startFill(plan);
    if (result) showFillResult(result);
  }, [plan]);

  const igdbSignIn = useCallback(() => openModal(<IgdbPhoneModal onChanged={load} />), [load]);
  const igdbRemove = useCallback(() => {
    openModal(
      <ConfirmModal
        strTitle="Remove the IGDB sign-in?"
        strDescription="Games stop getting new details, and the ones looked up for them are cleared. Games whose details you chose in their editor keep them."
        strOKButtonText="Remove"
        bDestructiveWarning
        onOK={async () => {
          try {
            await igdbSignOut();
            await reloadGameDetails();
            load();
          } catch (error) {
            showFailure("Could not sign out of IGDB", error);
          }
        }}
      />,
    );
  }, [load]);

  const patch = useCallback(async (changes: Record<string, unknown>) => {
    try {
      setLocalSettings(await setSettings(changes));
      return true;
    } catch (error) {
      console.error("[deckyemu] failed to save settings", error);
      swapFocus = null;
      showFailure("Could not save that", error);
      return false;
    }
  }, []);

  /**
   * Check a key and store it.
   *
   * One path for every way a key arrives -- pasted, typed, or left in the field
   * -- so none of them can save an unchecked key. Validated first because a
   * mistyped key otherwise fails much later, when artwork silently comes from
   * libretro instead.
   */
  const commitKey = useCallback(
    async (raw: string): Promise<boolean> => {
      const key = raw.trim();
      if (!key) return false;
      setSavingKey(true);
      try {
        const result = await validateSgdbKey(key);
        if (!result.ok) {
          showFailure(
            "SteamGridDB key rejected",
            result.error ?? "Could not verify the key.",
          );
          return false;
        }
        swapFocus = "remove";
        if (!(await patch({ sgdb_api_key: key }))) return false;
        setKeyInput("");
        toaster.toast({
          title: "SteamGridDB key saved",
          body: "New games will use SteamGridDB artwork.",
        });
        return true;
      } finally {
        setSavingKey(false);
      }
    },
    [patch],
  );

  /**
   * Open a URL in Steam's own browser. The side menus have to be closed or the
   * browser opens behind them.
   */
  const openExternal = useCallback((url: string) => {
    try {
      Navigation.NavigateToExternalWeb(url);
      Navigation.CloseSideMenus();
    } catch (navError) {
      console.error("[deckyemu] could not open the browser", navError);
      showFailure("Could not open the browser", url);
    }
  }, []);

  /**
   * Take the key off the clipboard and save it in one step.
   *
   * The text is read out of the `paste` event rather than the clipboard.
   * `navigator.clipboard.readText()` on this module's window is refused outright
   * -- plugin code is evaluated in SharedJSContext, which never holds document
   * focus, so it answers `NotAllowedError: Document is not focused` and its
   * `clipboard-read` permission stays at "prompt". Through the input's own
   * window it does work, but only while that window has focus and only on a
   * permission nothing in Game Mode can grant if it is ever refused.
   * `event.clipboardData` needs neither.
   *
   * The default is prevented because the field is controlled: letting the
   * browser insert the text would put it only in the DOM, where React's next
   * render throws it away.
   */
  const pasteKey = useCallback(async () => {
    const input = keyBoxRef.current?.querySelector("input");
    if (!input) {
      showFailure(
        "Could not paste",
        "Type the key with the on-screen keyboard instead.",
      );
      return;
    }

    // Every hard part of this -- reading the text off the event rather than
    // the clipboard API, and pasting through the element's own window -- is in
    // pasteText.ts, because the Vita licence key needs the same thing.
    const text = (await pasteInto(input)).trim();
    if (text) {
      await commitKey(text);
      return;
    }

    // Distinct from "paste did not work": Steam pasted and there was nothing to
    // paste. A copy made in Steam's browser does survive coming back here, so
    // the likeliest cause really is that nothing was copied.
    showFailure(
      "Nothing on the clipboard",
      "Long-press the key on the API key page and choose Copy first.",
    );
  }, [commitKey]);

  const clearKey = useCallback(async () => {
    swapFocus = "signin";
    if (!(await patch({ sgdb_api_key: "" }))) return;
    setKeyInput("");
    toaster.toast({
      title: "SteamGridDB key removed",
      body: "Artwork will come from libretro thumbnails.",
    });
  }, [patch]);

  if (!settings) {
    return (
      <PanelSection>
        <PanelSectionRow>
          <Field label="Loading..." />
        </PanelSectionRow>
      </PanelSection>
    );
  }

  return (
    <>
      {/* Untitled first: the sidebar already labels this page "Metadata", and a
          PanelSection title that repeats its tab prints the heading twice. The
          key errand below is a group of its own. */}
      <PanelSection>
        <PanelSectionRow>
          <DropdownItem
            label="Artwork source"
            description={ART_SOURCE_DESCRIPTIONS[settings.art_source]}
            rgOptions={ART_SOURCE_OPTIONS}
            selectedOption={settings.art_source}
            onChange={(option) => void patch({ art_source: String(option.data) })}
          />
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="SteamGridDB">
        <PanelSectionRow>
          <Field
            description={
              settings.sgdb_api_key_set
                ? "Key saved. Steam-shaped capsules, heroes and logos are available."
                : "Optional. Without a key, boxart comes from libretro thumbnails. Getting one takes the three steps below."
            }
          />
        </PanelSectionRow>

        {settings.sgdb_api_key_set ? (
          <PanelSectionRow>
            <ButtonItem {...takeSwapFocus("remove")} layout="below" onClick={clearKey}>
              Remove SteamGridDB key
            </ButtonItem>
          </PanelSectionRow>
        ) : (
          <>
            {/* "B twice" is not a slip. Signing in is a redirect chain -- Steam's
                OpenID page, then SteamGridDB's -- and each leaves its own history
                entry, so the first B goes back to the sign-in page rather than
                out of the browser. Nothing here can collapse that: the history
                belongs to Steam's browser, not to the plugin. */}
            <PanelSectionRow>
              <ButtonItem
                {...focusIfResuming("signin")}
                {...takeSwapFocus("signin")}
                layout="below"
                onClick={() => {
                  lastStep = "signin";
                  openExternal(SGDB_STEAM_LOGIN_URL);
                }}
                disabled={savingKey}
                description="Step 1 of 3 — signs in through Steam, usually without typing anything. It ends on a blank page: that is the sign-in finishing, not an error. Press B twice to come back, since the sign-in page sits behind it."
              >
                Sign in to SteamGridDB
              </ButtonItem>
            </PanelSectionRow>

            <PanelSectionRow>
              <ButtonItem
                {...focusIfResuming("key")}
                layout="below"
                onClick={() => {
                  lastStep = "key";
                  openExternal(SGDB_KEY_URL);
                }}
                disabled={savingKey}
                description="Step 2 of 3 — opens your API key page. Hold your finger (or the trigger) on the key until the menu appears, choose Copy, then press B to come back."
              >
                Open the API key page
              </ButtonItem>
            </PanelSectionRow>

            <PanelSectionRow>
              <ButtonItem
                {...focusIfResuming("paste")}
                layout="below"
                onClick={() => {
                  lastStep = "paste";
                  void pasteKey();
                }}
                disabled={savingKey}
                description="Step 3 of 3 — pastes the copied key and saves it. Nothing else to press."
              >
                {savingKey ? "Checking..." : "Paste key and save"}
              </ButtonItem>
            </PanelSectionRow>

            {/* Kept for the hand-typed case, and because the on-screen keyboard has
                a paste key of its own that works here. Saved on blur so there is no
                second button to hunt for: leaving the field is the confirmation. */}
            <PanelSectionRow>
              <div ref={keyBoxRef}>
                <TextField
                  label="Or type the key"
                  value={keyInput}
                  bIsPassword
                  disabled={savingKey}
                  onChange={(event) => setKeyInput(event.target.value)}
                  onBlur={() => void commitKey(keyInput)}
                />
              </div>
            </PanelSectionRow>
        </>
      )}
    </PanelSection>

      <PanelSection title="IGDB">
        <PanelSectionRow>
          <Field
            description={
              settings.igdb_signed_in
                ? "Signed in. Game Info tabs show each game's details."
                : "Optional. Gives each game a description, developer, publisher and release date on its Game Info tab."
            }
          />
        </PanelSectionRow>
        <PanelSectionRow>
          {settings.igdb_signed_in ? (
            <ButtonItem layout="below" onClick={igdbRemove}>
              Remove IGDB sign-in
            </ButtonItem>
          ) : (
            <ButtonItem layout="below" onClick={igdbSignIn}>
              Sign in to IGDB
            </ButtonItem>
          )}
        </PanelSectionRow>
      </PanelSection>

      {plan !== undefined && (
        <PanelSection title="Missing">
          <PanelSectionRow>
            <Field
              description={
                plan ? missingSentence(plan) : "Couldn't count what is missing. Open this tab again to retry."
              }
            />
          </PanelSectionRow>
          {plan && (plan.art.length > 0 || plan.details.length > 0 || filling) && (
            <PanelSectionRow>
              <ButtonItem layout="below" disabled={!!filling} onClick={() => void fill()}>
                {filling ? `Filling in... ${filling.done} of ${filling.total}` : "Fill in what's missing"}
              </ButtonItem>
            </PanelSectionRow>
          )}
        </PanelSection>
      )}
    </>
  );
}
