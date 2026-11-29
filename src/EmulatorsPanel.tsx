import { useCallback, useState } from "react";

import { EmulatorCatalogPanel } from "./EmulatorCatalogPanel";
import { RegisteredEmulatorsPanel } from "./RegisteredEmulatorsPanel";
import { ToolsPanel } from "./ToolsPanel";

interface Props {
  /** Re-read status/cores after a change, so new emulators become selectable. */
  onChanged: () => void;
}

export function EmulatorsPanel({ onChanged }: Props) {
  // Bumped whenever an emulator is installed, removed or registered, so the
  // sections below, which load once on mount, read again.
  const [changes, setChanges] = useState(0);

  const afterChange = useCallback(() => {
    setChanges((count) => count + 1);
    onChanged();
  }, [onChanged]);

  return (
    <>
      <EmulatorCatalogPanel onChanged={afterChange} />
      {/* Each emulator's BIOS and firmware are on its own row now. Tools are
          what this plugin fetches, said apart from the user's own dumps. */}
      <ToolsPanel reloadKey={changes} />

      <RegisteredEmulatorsPanel onChanged={afterChange} reloadKey={changes} />
    </>
  );
}
