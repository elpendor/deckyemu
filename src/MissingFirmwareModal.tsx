import { ConfirmModal } from "./steamui";

import { openManagePage } from "./manageRoute";
import { missingFirmwareMessage } from "./missingPiece";
import { openModal } from "./modalStack";

/**
 * Say why a launch was stopped, when a BIOS or key DeckyEmu installed is gone.
 *
 * **The tab first**, as installing it again is the fix. Start anyway stays,
 * unlike the missing game file: a file under a name DeckyEmu never saw may be
 * doing the job, and then the check is the one that is wrong.
 */
export function showMissingFirmware(props: {
  title: string;
  emulator: string;
  what: string;
  onStartAnyway: () => void;
}) {
  const message = missingFirmwareMessage(props.title, props.emulator, props.what);
  openModal(
    <ConfirmModal
      strTitle={message.heading}
      strDescription={message.body}
      strOKButtonText={message.tab === "retroarch" ? "Open RetroArch" : "Open Emulators"}
      onOK={() => openManagePage(message.tab)}
      strMiddleButtonText="Start anyway"
      onMiddleButton={props.onStartAnyway}
      strCancelButtonText="Close"
    />,
  );
}
