import { useEffect, useRef, useState } from "react";

import type { FileServerStatus } from "./backend";
import { COLUMN, MUTED } from "./dialogStyle";
import { HandoffCode } from "./HandoffCode";
import { toaster } from "./host";
import { logError } from "./logError";
import { DialogButton, ModalRoot, Spinner } from "./steamui";

/**
 * Signing in to a service on a phone or PC.
 *
 * The same QR code and six digits as a file transfer, with a form there that
 * takes what the service wants. This end shows the code, watches for the
 * sign-in, and closes once it has happened.
 */

/** How often to look for the sign-in: a settings read. */
const POLL_MS = 1500;

export interface PhoneSignIn {
  /** "RetroAchievements": named in the title and the logs. */
  service: string;
  /** Ends "Scan the code, then ...". */
  then: string;
  start: () => Promise<{ ok: boolean; error?: string } & Partial<FileServerStatus>>;
  end: () => Promise<unknown>;
  /** `signature` changes on a sign-in; `done` says it is whole. */
  check: () => Promise<{ signature: string; done: boolean }>;
  /** Said once it has happened. */
  toast: () => { title: string; body: string };
  /** Anything else to do once it has. */
  done?: () => void;
}

interface Props {
  signIn: PhoneSignIn;
  onChanged?: () => void;
  closeModal?: () => void;
}

export function PhoneSignInModal({ signIn, onChanged, closeModal }: Props) {
  const [server, setServer] = useState<Partial<FileServerStatus> | null>(null);
  const [error, setError] = useState("");
  const offered = useRef(false);
  const { service } = signIn;

  useEffect(() => {
    let live = true;
    void signIn
      .start()
      .then((result) => {
        // Set even if this closed meanwhile, so the form is still withdrawn.
        if (result.ok) offered.current = true;
        if (!live) return;
        if (result.ok) setServer(result);
        else setError(result.error ?? "The sign-in page could not be opened.");
      })
      .catch((startError) => {
        logError(`could not open the ${service} sign-in page`, startError);
        if (live) setError("The sign-in page could not be opened.");
      });
    return () => {
      live = false;
      // Every way out: a form that takes a password must not outlive this.
      if (offered.current)
        void signIn.end().catch((endError) => logError(`could not close the ${service} sign-in page`, endError));
    };
  }, [signIn, service]);

  // The sign-in happens on the other device, so this end looks for it.
  useEffect(() => {
    let live = true;
    let before: string | null = null;
    const tick = () =>
      void signIn
        .check()
        .then(({ signature, done }) => {
          if (before === null) {
            before = signature;
            return;
          }
          if (!live || signature === before || !done) return;
          live = false;
          signIn.done?.();
          toaster.toast(signIn.toast());
          onChanged?.();
          closeModal?.();
        })
        .catch((pollError) => logError(`could not read the ${service} status`, pollError));
    tick();
    const timer = window.setInterval(tick, POLL_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [signIn, service, onChanged, closeModal]);

  return (
    <ModalRoot closeModal={closeModal}>
      <div style={COLUMN}>
        <h1 style={{ margin: 0, fontSize: "23px" }}>Sign in to {service}</h1>
        {error && <div>{error}</div>}
        {!error && !server?.url && <Spinner style={{ height: "32px" }} />}
        {!error && server?.url && (
          <HandoffCode url={server.url} shortUrl={server.short_url} pin={server.pin} pinLocked={server.pin_locked}>
            {signIn.then}
          </HandoffCode>
        )}
        <div style={MUTED}>
          This closes by itself once you are signed in. The page goes over your home network without
          encryption, so use it on a network you trust.
        </div>
        {/* A way out that can be seen, and something for focus to sit on:
            with none, B has nothing to close the dialog from. */}
        <DialogButton onClick={() => closeModal?.()}>Cancel</DialogButton>
      </div>
    </ModalRoot>
  );
}
