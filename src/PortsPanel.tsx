import { useCallback, useState } from "react";

import { EmulatorCatalogPanel } from "./EmulatorCatalogPanel";
import { RegisteredEmulatorsPanel } from "./RegisteredEmulatorsPanel";

interface Props {
  /** Re-read status/cores after a change, so a new port becomes selectable. */
  onChanged: () => void;
}

/**
 * Native ports of single games, laid out like the Emulators tab.
 *
 * The list is the catalog filtered to ports, so installing, updating and
 * removing one are the rows and buttons that tab already has. Ports ship with
 * the plugin like every other entry; the install dialog imports one that does
 * not.
 */
export function PortsPanel({ onChanged }: Props) {
  // As on the emulators tab: installing above registers a port below.
  const [changes, setChanges] = useState(0);
  const afterChange = useCallback(() => {
    setChanges((count) => count + 1);
    onChanged();
  }, [onChanged]);

  return (
    <>
      <EmulatorCatalogPanel onChanged={afterChange} ports />
      <RegisteredEmulatorsPanel onChanged={afterChange} ports reloadKey={changes} />
    </>
  );
}
