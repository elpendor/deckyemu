/**
 * The RetroAchievements web API key, which lets the in-game page list every
 * achievement and which ones are earned.
 *
 * The sign-in token cannot do that: the API it works with is for emulators.
 * The key is on the account's settings page, so the way in mirrors the
 * SteamGridDB key's: open the page in Steam's browser, copy, come back, paste.
 */

import { useCallback, useRef, useState } from "react";

import { cheevosSaveWebKey } from "./backend";
import { toaster } from "./host";
import { pasteInto } from "./pasteText";
import { showFailure } from "./showFailure";
import { ButtonItem, Field, Navigation, PanelSectionRow, TextField } from "./steamui";

const SETTINGS_URL = "https://retroachievements.org/settings";

export function CheevosWebKey({ keySet, onChanged }: { keySet: boolean; onChanged: () => void }) {
  const [typed, setTyped] = useState("");
  const [saving, setSaving] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);

  const save = useCallback(
    async (raw: string) => {
      const key = raw.trim();
      if (!key) return;
      setSaving(true);
      try {
        const result = await cheevosSaveWebKey(key);
        if (!result.ok) {
          showFailure("Web API key not saved", result.error ?? "RetroAchievements did not accept it.");
          return;
        }
        setTyped("");
        toaster.toast({ title: "Web API key saved", body: "Games now list their achievements." });
        onChanged();
      } finally {
        setSaving(false);
      }
    },
    [onChanged],
  );

  const paste = useCallback(async () => {
    const input = boxRef.current?.querySelector("input");
    const text = input ? (await pasteInto(input)).trim() : "";
    if (text) await save(text);
    else showFailure("Nothing on the clipboard", "Long-press the key on your settings page and choose Copy first.");
  }, [save]);

  const remove = useCallback(async () => {
    const result = await cheevosSaveWebKey("");
    if (result.ok) onChanged();
  }, [onChanged]);

  if (keySet) {
    return (
      <PanelSectionRow>
        <ButtonItem
          layout="below"
          label="Achievement list"
          description="On. A game's DeckyEmu page lists its achievements and which you have."
          onClick={() => void remove()}
        >
          Remove web API key
        </ButtonItem>
      </PanelSectionRow>
    );
  }

  return (
    <>
      <PanelSectionRow>
        <Field
          label="Achievement list"
          description="Optional. With your web API key, a game's DeckyEmu page lists every achievement and which you have. Without it, the page shows the count and what you unlock as you play."
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem
          layout="below"
          disabled={saving}
          description="Sign in there if asked, find Keys, long-press the Web API Key and choose Copy, then press B to come back."
          onClick={() => {
            Navigation.NavigateToExternalWeb(SETTINGS_URL);
            Navigation.CloseSideMenus();
          }}
        >
          Open your RetroAchievements settings
        </ButtonItem>
      </PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem layout="below" disabled={saving} onClick={() => void paste()}>
          {saving ? "Checking..." : "Paste key and save"}
        </ButtonItem>
      </PanelSectionRow>
      <PanelSectionRow>
        <div ref={boxRef}>
          <TextField
            label="Or type the key"
            value={typed}
            bIsPassword
            disabled={saving}
            onChange={(event) => setTyped(event.target.value)}
            onBlur={() => void save(typed)}
          />
        </div>
      </PanelSectionRow>
    </>
  );
}
