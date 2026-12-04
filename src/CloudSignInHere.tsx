import { cloudSignInHere } from "./backend";
import { COLUMN, MUTED } from "./dialogStyle";
import { addEventListener, removeEventListener, toaster } from "./host";
import { logError } from "./logError";
import { closeOpenModals } from "./modalStack";
import { showFailure } from "./showFailure";
import { DialogButton, Focusable, ModalRoot, Navigation } from "./steamui";
import { device } from "./device";

/**
 * Signing in to a storage in the Deck's own browser.
 *
 * The provider sends the browser back to rclone's local address, which on the
 * Deck is rclone itself, so the sign-in finishes without the address a phone
 * has to paste back. Dialogs close first, or they would sit over the browser;
 * the result is said when the provider sends the browser back, as a
 * confirmation or a failure dialog.
 */

/** Offered for a new storage. pCloud is phone-only: see cloud_sign_in_here. */
const HERE = [
  { kind: "dropbox", label: "Dropbox" },
  { kind: "onedrive", label: "OneDrive" },
];

/** The one sign-in being waited for, so its answer is heard once. */
let listening: ((ok: boolean, error: string, label: string, again: boolean) => void) | null = null;

/** Start a sign-in in Steam's browser. `name` renews that storage's sign-in. */
export async function signInHere(kind: string, name = ""): Promise<void> {
  try {
    const result = await cloudSignInHere(kind, name);
    if (!result.ok || !result.url) {
      showFailure("Could not start the sign-in", result.error ?? "");
      return;
    }
    if (listening) removeEventListener("cloud_login_done", listening);
    const done = (ok: boolean, error: string, label: string, again: boolean) => {
      removeEventListener("cloud_login_done", done);
      listening = null;
      // Its part done, the browser closes, unless it was already left. Not for
      // a sign-in abandoned there: whoever is in the browser is still using it.
      if ((ok || error) && Navigation.OnExternalWeb()) Navigation.NavigateBack();
      if (ok)
        toaster.toast(
          again
            ? { title: `Signed in to ${label} again`, body: "That account was already here, so it was renewed." }
            : { title: `Signed in to ${label}`, body: "Saves can be copied there." },
        );
      // No reason means the sign-in was left unfinished: nothing to say.
      else if (error) showFailure(`Could not sign in to ${label}`, error);
    };
    listening = done;
    addEventListener<[boolean, string, string, boolean]>("cloud_login_done", done);
    closeOpenModals();
    Navigation.CloseSideMenus();
    Navigation.NavigateToExternalWeb(result.url);
  } catch (error) {
    logError("could not start a cloud sign-in on the Deck", error);
    showFailure("Could not start the sign-in", error);
  }
}

/** Which storage to sign in to on the Deck. */
export function CloudSignInHere({ closeModal }: { closeModal?: () => void }) {
  return (
    <ModalRoot closeModal={closeModal}>
      <div style={COLUMN}>
        <h1 style={{ margin: 0, fontSize: "23px" }}>Sign in on this {device()}</h1>
        <div style={MUTED}>
          Opens the sign-in in Steam&apos;s browser and finishes by itself, with nothing to copy back. Signing in
          with Google, Apple or a passkey saves typing.
        </div>
        <Focusable style={{ display: "flex", gap: "8px" }}>
          {HERE.map((one) => (
            <DialogButton key={one.kind} onClick={() => void signInHere(one.kind)} style={{ flex: 1 }}>
              {one.label}
            </DialogButton>
          ))}
        </Focusable>
      </div>
    </ModalRoot>
  );
}
