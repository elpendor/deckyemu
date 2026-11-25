import { useEffect, useRef, useState } from "react";

import { cheevosStatus, endCheevosSetup, startCheevosSetup, type FileServerStatus } from "./backend";
import { COLUMN, MUTED } from "./dialogStyle";
import { HandoffCode } from "./HandoffCode";
import { toaster } from "./host";
import { logError } from "./logError";
import { ModalRoot, Spinner } from "./steamui";

/**
 * Signing in to RetroAchievements, on a phone or PC.
 *
 * The same QR code and six digits as a file transfer. The page there takes the
 * username, the password and the web API key, and its browser is usually
 * signed in to retroachievements.org already, so the key is a copy and a
 * paste. This end shows the code, watches for the sign-in, and closes once it
 * has happened, saying who is signed in.
 */

/** How often to look for the sign-in: a settings read. */
const POLL_MS = 1500;

interface Props {
  /** Called once the sign-in has happened. */
  onChanged?: () => void;
  closeModal?: () => void;
}

export function CheevosPhoneModal({ onChanged, closeModal }: Props) {
  const [server, setServer] = useState<Partial<FileServerStatus> | null>(null);
  const [error, setError] = useState("");
  const offered = useRef(false);

  useEffect(() => {
    let live = true;
    void startCheevosSetup()
      .then((result) => {
        // Set even if this closed meanwhile, so the form is still withdrawn.
        if (result.ok) offered.current = true;
        if (!live) return;
        if (result.ok) setServer(result);
        else setError(result.error ?? "The sign-in page could not be opened.");
      })
      .catch((startError) => {
        logError("could not open the RetroAchievements sign-in page", startError);
        if (live) setError("The sign-in page could not be opened.");
      });
    return () => {
      live = false;
      // Every way out: a form that takes a password must not outlive this.
      if (offered.current)
        void endCheevosSetup().catch((endError) =>
          logError("could not close the RetroAchievements sign-in page", endError),
        );
    };
  }, []);

  // The sign-in happens on the other device, so this end learns of it by
  // looking: a new username, or a key where there was none.
  useEffect(() => {
    let live = true;
    let before: string | null = null;
    const tick = () =>
      void cheevosStatus()
        .then((status) => {
          const now = `${status.signed_in ? status.username : ""}|${status.web_key_set}`;
          if (before === null) {
            before = now;
            return;
          }
          if (!live || now === before || !status.signed_in || !status.web_key_set) return;
          live = false;
          toaster.toast({
            title: `Signed in as ${status.username}`,
            body: "Achievements are on for games launched from here.",
          });
          onChanged?.();
          closeModal?.();
        })
        .catch((pollError) => logError("could not read the RetroAchievements status", pollError));
    tick();
    const timer = window.setInterval(tick, POLL_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [onChanged, closeModal]);

  return (
    <ModalRoot closeModal={closeModal}>
      <div style={COLUMN}>
        <h1 style={{ margin: 0, fontSize: "23px" }}>Sign in to RetroAchievements</h1>
        {error && <div>{error}</div>}
        {!error && !server?.url && <Spinner style={{ height: "32px" }} />}
        {!error && server?.url && (
          <HandoffCode url={server.url} shortUrl={server.short_url} pin={server.pin} pinLocked={server.pin_locked}>
            then enter your username, password and web API key.
          </HandoffCode>
        )}
        <div style={MUTED}>
          This closes by itself once you are signed in. The page goes over your home network without
          encryption, so use it on a network you trust.
        </div>
      </div>
    </ModalRoot>
  );
}
