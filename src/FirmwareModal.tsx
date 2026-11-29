import { ModalRoot } from "./steamui";

import type { FirmwareReport } from "./backend";
import { FirmwarePanel } from "./FirmwarePanel";

/**
 * One emulator's BIOS, firmware and keys, opened from its row.
 *
 * The row says what is in place and what is missing; this is where the files
 * are sent, installed and removed, with the same rows the tab used to carry.
 */
interface Props {
  emulatorId: string;
  emulatorName: string;
  onReport?: (report: FirmwareReport) => void;
  closeModal?: () => void;
}

export function FirmwareModal({ emulatorId, emulatorName, onReport, closeModal }: Props) {
  return (
    <ModalRoot closeModal={closeModal}>
      <h1 style={{ marginTop: 0, marginBottom: "4px", fontSize: "23px" }}>
        {emulatorName}: BIOS and firmware
      </h1>
      <div style={{ opacity: 0.7, fontSize: "13px", marginBottom: "12px" }}>
        Files only you can supply. They are never downloaded by DeckyEmu: send one
        from another device and it is put where {emulatorName} reads it.
      </div>
      <FirmwarePanel only={emulatorId} onReport={onReport} />
    </ModalRoot>
  );
}
