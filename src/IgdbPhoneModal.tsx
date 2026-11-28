import { endIgdbSetup, igdbStatus, startIgdbSetup } from "./backend";
import { retryGameDetails } from "./gameDetails";
import { PhoneSignInModal, type PhoneSignIn } from "./PhoneSignInModal";

/**
 * Signing in to IGDB, on a phone or PC: a Twitch application's client ID and
 * secret, made on dev.twitch.tv, which wants two-factor sign-in.
 */
const IGDB: PhoneSignIn = {
  service: "IGDB",
  then: "then follow the steps there to make a Twitch application and paste in its client ID and secret.",
  start: startIgdbSetup,
  end: endIgdbSetup,
  check: async () => {
    const { signed_in } = await igdbStatus();
    return { signature: String(signed_in), done: signed_in };
  },
  toast: () => ({ title: "Signed in to IGDB", body: "Each game's Game Info tab now has its details." }),
  done: retryGameDetails,
};

export function IgdbPhoneModal(props: { onChanged?: () => void; closeModal?: () => void }) {
  return <PhoneSignInModal signIn={IGDB} {...props} />;
}
