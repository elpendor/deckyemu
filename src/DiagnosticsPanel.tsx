import { ButtonItem, Field, PanelSection, PanelSectionRow } from "./steamui";

import { describe, FRONTEND_BUILD, FRONTEND_VERSION, isStale } from "./version";
import { useBackendVersion } from "./useBackendVersion";
import { openModal } from "./modalStack";
import { ReportModal } from "./ReportModal";
import { device } from "./device";

/**
 * What is actually running, and how to report it when it misbehaves.
 *
 * Split out of the Updates tab, where all of this sat under a section already
 * titled "Diagnostics" — a label admitting it was in the wrong place. Somebody
 * checking for an update had to scroll past two version rows, a possible
 * restart warning and a bug-report button to reach the thing they came for.
 *
 * The three belong together and nowhere else: the version pair exists because
 * the two halves can disagree, the restart notice is that disagreement firing,
 * and the report gathers the same facts one layer deeper. Updates is now only
 * about what is available and installing it.
 */
export function DiagnosticsPanel() {
  const backend = useBackendVersion();
  const stale = backend ? isStale(backend.version, backend.build) : false;

  return (
    <>
      {/* Which half is which, spelled out. "Installed" and "Interface" alone
          did not say, and the distinction only matters because they differ --
          which is the first question whenever something here misbehaves, and
          answering it from outside meant reading timestamps out of the CEF
          debugger. */}
      <PanelSection title="Versions">
        <PanelSectionRow>
          <Field label={`Installed on this ${device()}`}>
            {backend
              ? describe(backend.version, backend.build) +
                (backend.built_at ? ` — built ${backend.built_at.slice(0, 10)}` : "")
              : "Loading..."}
          </Field>
        </PanelSectionRow>
        <PanelSectionRow>
          <Field label="Running in Steam">{describe(FRONTEND_VERSION, FRONTEND_BUILD)}</Field>
        </PanelSectionRow>

        {/* The two halves load independently: the service restarts the backend on
            every update while Steam keeps the bundle it already evaluated. The
            symptom is that an update appears to have changed nothing. */}
        {stale && backend && (
          <PanelSectionRow>
            <Field
              label="Restart Steam to finish updating"
              description={`DeckyEmu is now ${describe(
                backend.version,
                backend.build,
              )}, but Steam is still showing ${describe(
                FRONTEND_VERSION,
                FRONTEND_BUILD,
              )} until it restarts.`}
            />
          </PanelSectionRow>
        )}
      </PanelSection>

      {/* Titled for the thing rather than for the situation: "Something wrong"
          is a sentence fragment where every other group is a noun, and this is
          already what the report calls itself on the page it is served on. */}
      <PanelSection title="Reporting a problem">
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => openModal(<ReportModal />)}
            description="Collects what a bug report needs (this version, what's installed, and the end of the log) and makes it readable from a phone or PC. Keys, tokens and your game names are left out."
          >
            Report a problem
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
    </>
  );
}
