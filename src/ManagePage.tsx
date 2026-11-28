import {
  ButtonItem,
  Field,
  PanelSection,
  PanelSectionRow,
  SidebarNavigation,
} from "./steamui";
import { useCallback, useEffect, useState } from "react";
import {
  FaBoxOpen,
  FaDownload,
  FaEraser,
  FaGamepad,
  FaImage,
  FaLayerGroup,
  FaListUl,
  FaStethoscope,
} from "react-icons/fa";
import { SiRetroarch } from "react-icons/si";

import { getStatus, refreshRetroArch, type RetroArchStatus } from "./backend";
import { MetadataPanel } from "./MetadataPanel";
import { CollectionsPanel } from "./CollectionsPanel";
import { DevPanel } from "./DevPanel";
import { ErrorBoundary } from "./ErrorBoundary";
import { EmulatorsPanel } from "./EmulatorsPanel";
import { PortsPanel } from "./PortsPanel";
import { LibraryPanel } from "./LibraryPanel";
import { RetroArchPanel } from "./RetroArchPanel";
import { UpdatePanel } from "./UpdatePanel";
import { DiagnosticsPanel } from "./DiagnosticsPanel";
import { callWithRetry } from "./timeout";
import { IS_DEV_BUILD } from "./version";


// The route helpers live in manageRoute.ts, which imports no components --
// this module renders the panels that want to navigate here, so holding them
// made the import graph a loop. Re-exported, so importers read the same.
export { MANAGE_ROUTE, openManagePage } from "./manageRoute";
import { tabRoute } from "./manageRoute";

const PAGE: React.CSSProperties = {
  // Steam's own pages inset their content; matching that keeps the page from
  // sitting flush against the screen edge.
  marginTop: "40px",
  height: "calc(100% - 40px)",
};

/**
 * The setup and maintenance side of the plugin, on its own screen.
 *
 * These sections used to live in the Quick Access panel alongside adding games,
 * which meant scrolling past four of them to reach Settings. The panel is now
 * only what you use while playing; everything configured once lives here, where
 * there is room for it.
 */
export function ManagePage() {
  const [status, setStatus] = useState<RetroArchStatus | null>(null);
  const [unreachable, setUnreachable] = useState(false);

  const load = useCallback(async () => {
    try {
      setStatus(await callWithRetry(getStatus));
      setUnreachable(false);
    } catch (error) {
      // Same reload hazard as the panel: never wait forever on a lost reply.
      console.error("[deckyemu] could not load status", error);
      setUnreachable(true);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const rescan = useCallback(() => {
    refreshRetroArch()
      .then(setStatus)
      .catch((error) => console.error("[deckyemu] rescan failed", error));
  }, []);

  // Bumped after a development reset, and read by the core list. Every panel
  // here holds a picture of what is installed, taken when it mounted; a reset
  // makes all of them wrong at once, and none of them would ever find out.
  const [resets, setResets] = useState(0);
  const afterReset = useCallback(() => {
    rescan();
    setResets((count) => count + 1);
  }, [rescan]);

  if (!status) {
    return (
      <div style={PAGE}>
        <PanelSection title={unreachable ? "Backend not responding" : "Loading..."}>
          {unreachable && (
            <>
              <PanelSectionRow>
                <Field description="No reply from DeckyEmu's backend. It may have restarted mid-request." />
              </PanelSectionRow>
              <PanelSectionRow>
                <ButtonItem layout="below" onClick={() => void load()}>
                  Try again
                </ButtonItem>
              </PanelSectionRow>
            </>
          )}
        </PanelSection>
      </div>
    );
  }

  const pages = [
    // An icon each, the way Steam's own left-hand menu reads: the eye finds a
    // shape faster than a word, and these tabs are returned to rather than read
    // through. `SidebarNavigation` takes one per page and places it itself.
    //
    // Ordered by how most people get here: RetroArch and its cores are the main
    // path and the only tab that matters before anything can be added, so it
    // leads. Custom emulators are the alternative to it, artwork and collections
    // shape what the library looks like afterwards, and the last two are
    // maintenance you visit rarely.
    {
      title: "RetroArch",
      icon: <SiRetroarch />,
      route: tabRoute("retroarch"),
      content: <RetroArchPanel status={status} onRefresh={rescan} reloadKey={resets} />,
    },
    {
      title: "Emulators",
      icon: <FaGamepad />,
      route: tabRoute("emulators"),
      content: <EmulatorsPanel onChanged={rescan} />,
    },
    {
      title: "Ports",
      icon: <FaBoxOpen />,
      route: tabRoute("ports"),
      content: <PortsPanel onChanged={rescan} />,
    },
    {
      title: "Metadata",
      icon: <FaImage />,
      route: tabRoute("metadata"),
      content: <MetadataPanel />,
    },
    {
      title: "Collections",
      icon: <FaLayerGroup />,
      route: tabRoute("collections"),
      content: <CollectionsPanel />,
    },
    {
      title: "Library",
      icon: <FaListUl />,
      route: tabRoute("library"),
      content: <LibraryPanel onRefresh={rescan} />,
    },
    {
      title: "Updates",
      icon: <FaDownload />,
      route: tabRoute("updates"),
      content: <UpdatePanel />,
    },
    {
      title: "Diagnostics",
      icon: <FaStethoscope />,
      route: tabRoute("diagnostics"),
      content: <DiagnosticsPanel />,
    },
    // Development builds only, and absent rather than hidden: IS_DEV_BUILD is a
    // build-time constant, so a release bundle contains no Reset tab and no
    // DevPanel to reach. See version.ts.
    ...(IS_DEV_BUILD
      ? [
          {
            title: "Reset",
      icon: <FaEraser />,
            route: tabRoute("reset"),
            content: <DevPanel onChanged={afterReset} />,
          },
        ]
      : []),
  ];

  /*
   * A boundary per tab rather than one around the page. Both keep a throw out
   * of Steam's tree, but per tab the sidebar survives it: the tab that broke
   * says so and every other one still works, where a single outer boundary
   * would replace the whole screen -- including the way to the Updates tab,
   * which is how a bad build gets replaced.
   */
  const guarded = pages.map((page) => ({
    ...page,
    content: <ErrorBoundary where={`The ${page.title} tab`}>{page.content}</ErrorBoundary>,
  }));

  return (
    <div style={PAGE}>
      <SidebarNavigation pages={guarded} />
    </div>
  );
}
