import { cheevosStatus, endCheevosSetup, startCheevosSetup } from "./backend";
import { PhoneSignInModal, type PhoneSignIn } from "./PhoneSignInModal";

/**
 * Signing in to RetroAchievements, on a phone or PC. The page there takes the
 * username, the password and the web API key, and its browser is usually
 * signed in to retroachievements.org already, so the key is a copy and a paste.
 */

let username = "";

const CHEEVOS: PhoneSignIn = {
  service: "RetroAchievements",
  then: "then enter your username, password and web API key.",
  start: startCheevosSetup,
  end: endCheevosSetup,
  // A new username, or a key where there was none.
  check: async () => {
    const status = await cheevosStatus();
    username = status.username;
    return {
      signature: `${status.signed_in ? status.username : ""}|${status.web_key_set}`,
      done: status.signed_in && status.web_key_set,
    };
  },
  toast: () => ({
    title: `Signed in as ${username}`,
    body: "Achievements are on for games launched from here.",
  }),
};

export function CheevosPhoneModal(props: { onChanged?: () => void; closeModal?: () => void }) {
  return <PhoneSignInModal signIn={CHEEVOS} {...props} />;
}
