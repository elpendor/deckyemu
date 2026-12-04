import {
  ButtonItem,
  ConfirmModal,
  DialogButton,
  Field,
  Focusable,
  ModalRoot,
  PanelSection,
  PanelSectionRow,
} from "./steamui";
import {
  addEventListener,
  FileSelectionType,
  openFilePicker,
  removeEventListener,
  toaster,
} from "./host";
import type { ReactNode } from "react";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  FaDownload,
  FaFolderOpen,
  FaLink,
  FaEraser,
  FaCheckCircle,
  FaCodeBranch,
  FaExclamationTriangle,
  FaMicrochip,
  FaPen,
  FaQuestion,
  FaTrash,
  FaWindowMaximize,
} from "react-icons/fa";

import { EmulatorLegendModal } from "./EmulatorLegendModal";

import {
  checkEmulatorUpdates,
  emulatorBuilds,
  firmwareStatus,
  getStatus,
  importedEmulators,
  installEmulator,
  listEmulatorCatalog,
  listEmulators,
  locateEmulator,
  prepareEmulatorGui,
  registerEmulator,
  removeImportedEmulator,
  runningWork,
  uninstallEmulator,
  type CatalogEmulator,
  type CustomEmulator,
  type EmulatorBuild,
  type FirmwareReport,
  type FirmwareState,
} from "./backend";
import { FirmwareModal } from "./FirmwareModal";
import { firmwareState, STATE_COLOR, type FirmwareRowState } from "./firmwareState";
import { ImportDefinitionModal } from "./ImportDefinitionModal";
import { ScrollList } from "./ScrollList";
import { EmulatorEditorModal } from "./EmulatorEditorModal";
import { EmulatorVersionModal } from "./EmulatorVersionModal";
import { RemoveEmulatorModal } from "./RemoveEmulatorModal";
import { InstallProgress } from "./InstallProgress";
import { motion } from "./motionState";
import { emulatorRowActions } from "./emulatorActions";
import { sourceLabel } from "./emulatorSource";
import { byName } from "./order";
import { openSetupShortcut } from "./setupShortcut";
import { callWithRetry, OVER_THE_NETWORK } from "./timeout";
import { logError } from "./logError";
import { runningId } from "./runningWork";
import { openModal } from "./modalStack";
import { importProblems } from "./importProblems";
import { ICON_BUTTON, ICON_BUTTON_NARROW } from "./iconButton";
import { showFailure } from "./showFailure";
import { device } from "./device";

interface Props {
  /** Re-read cores and emulators, so a new install becomes selectable. */
  onChanged: () => void;
  /**
   * List native ports instead of emulators. Same rows, same buttons: a port is
   * a catalog entry installed and launched the same way.
   */
  ports?: boolean;
  /**
   * "installed" is the tab: what is on the Deck, with Install and the update
   * check above it. "available" is the install dialog's list: the rest.
   */
  view?: "installed" | "available";
}

const MUTED = { fontSize: "12px", opacity: 0.6 };

/**
 * The line under an emulator's name: what it runs, where it came from, and
 * anything that wants acting on.
 *
 * A port says which game it plays first, because that is what identifies it;
 * its source is left out, since every port comes from its project's releases.
 * File types are not listed: they are only interesting when something will not
 * open, and the emulator's editor has them.
 */
function details(entry: CatalogEmulator, build?: EmulatorBuild): ReactNode {
  // A bring-your-own entry with nothing located yet: the plugin knows how to
  // run this emulator but will not obtain it.
  if (entry.kind === "byo" && !entry.present) {
    return `${entry.system} · you supply the emulator, this sets it up`;
  }
  // Present but not registered: installed by Discover or another setup, so it
  // has no extensions here and a ROM matches nothing until it is linked.
  if (entry.present && !entry.registered) {
    return `${entry.system} · installed elsewhere · press the link button to set it up`;
  }
  // Only when there is something to say. "Held" most of all: a pinned
  // emulator stops receiving updates, and an invisible pin is a trap.
  const version = build?.held
    ? "held at this build"
    : build?.update_state === "available"
      ? "update available"
      : "";
  const parts = entry.port
    ? [entry.plays, entry.system]
    : [entry.system, sourceLabel(entry.kind), motion(entry)];
  const text = parts.filter(Boolean).join(" · ");
  // First and bold: the one thing on the line that is news.
  return version ? (
    <>
      <span style={{ fontWeight: 700 }}>{version}</span>
      {text ? ` · ${text}` : ""}
    </>
  ) : (
    text
  );
}

/** One thing a row needs from the user, and whether it is there. */
interface Need {
  name: string;
  /** "unknown" names what to bring; "unread" is a status read that failed. */
  state: FirmwareRowState | "unknown" | "unread";
}

/**
 * What only the user can supply, for the row's last line.
 *
 * An emulator's files are checked, so each says whether it is in place. A
 * port's game cannot be, since it is only needed when the game is added, so
 * that line names what to bring.
 */
function needs(entry: CatalogEmulator, firmware?: FirmwareState[], unread = false): Need[] {
  if (entry.port) {
    const what = entry.needs_short || (entry.needs_what ? `Needs ${entry.needs_what}` : "");
    return what ? [{ name: what, state: "unknown" }] : [];
  }
  // Nothing read is not nothing needed: one that declares files says so.
  if (!firmware && unread && entry.firmware.length > 0) {
    return [{ name: "Couldn't read whether its files are in place", state: "unread" }];
  }
  return (firmware ?? [])
    .filter((requirement) => !requirement.optional)
    .map((requirement) => ({ name: requirement.name, state: firmwareState(requirement) }));
}

function NeedsLine({ items }: { items: Need[] }) {
  if (!items.length) return null;
  return (
    <div style={{ fontSize: "13px", display: "flex", flexWrap: "wrap", gap: "2px 12px", paddingTop: "2px" }}>
      {items.map((item) => (
        // Warnings at full strength: the faintest text on the row was the
        // one asking for something.
        <span
          key={item.name}
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: "5px",
            opacity: item.state === "installed" || item.state === "unknown" ? 0.7 : 1,
          }}
        >
          {item.state !== "unknown" && (
            item.state === "installed" ? (
              <FaCheckCircle style={{ color: STATE_COLOR.installed, flexShrink: 0 }} />
            ) : (
              <FaExclamationTriangle
                style={{ color: STATE_COLOR[item.state === "unread" ? "missing" : item.state], flexShrink: 0 }}
              />
            )
          )}
          {item.state === "missing"
            ? `${item.name} missing`
            : item.state === "waiting"
              ? `${item.name} ready to install`
              : item.name}
        </span>
      ))}
    </div>
  );
}

/** What isn't installed yet, with Import a definition under it. */
export function CatalogInstallModal({
  ports = false,
  onChanged,
  closeModal,
}: {
  ports?: boolean;
  onChanged: () => void;
  closeModal?: () => void;
}) {
  return (
    <ModalRoot closeModal={closeModal} bAllowFullSize>
      <h1 style={{ marginTop: 0, marginBottom: "4px", fontSize: "23px" }}>
        {ports ? "Install a port" : "Install an emulator"}
      </h1>
      <div style={{ opacity: 0.7, fontSize: "13px", marginBottom: "12px" }}>
        {ports
          ? "Native versions of single games. You add your own copy of the game afterwards."
          : "For the systems RetroArch does not cover, set up for you."}
      </div>
      <EmulatorCatalogPanel view="available" ports={ports} onChanged={onChanged} />
    </ModalRoot>
  );
}

export function EmulatorCatalogPanel({ onChanged, ports = false, view = "installed" }: Props) {
  const [entries, setEntries] = useState<CatalogEmulator[]>([]);
  // Each installed emulator's own files, for its row's last line.
  const [firmware, setFirmware] = useState<Record<string, FirmwareState[]>>({});
  // Installed from the dialog while it is open: they stay listed, marked so.
  const [justInstalled, setJustInstalled] = useState<string[]>([]);
  // The firmware status could not be read: rows say so rather than nothing.
  const [firmwareUnread, setFirmwareUnread] = useState(false);
  // The dialog row to put focus on next, after an install from it finishes.
  const [focusNext, setFocusNext] = useState<{ id: string; tick: number } | null>(null);
  const [registered, setRegistered] = useState<Record<string, CustomEmulator>>({});
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);
  // Which entry is installing, and how far along. Only one at a time: two
  // concurrent flatpak transactions block on each other's lock anyway.
  const [busyId, setBusyId] = useState("");
  // Read by the install-finished handler: the tab and the dialog both hear it,
  // and only the one that started the install reports on it.
  const busyRef = useRef("");
  useEffect(() => {
    busyRef.current = busyId;
  }, [busyId]);
  /*
   * What the busy row is busy doing, e.g. "Removing PCSX2".
   *
   * Carried rather than hardcoded in the row, which said "Installing" whatever
   * was actually happening -- so registering, opening or removing an emulator
   * all claimed to be installing it if they got as far as drawing the bar.
   */
  const [busyLabel, setBusyLabel] = useState("");
  const [percent, setPercent] = useState(0);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [homeDir, setHomeDir] = useState("");
  // Which installed emulators can have their build changed, keyed by entry id.
  // Two flatpak queries for all of them, so it is cheap enough to read here and
  // saves the version dialog asking again for the row that opened it.
  const [builds, setBuilds] = useState<Record<string, EmulatorBuild>>({});
  /*
   * What the last update check found, as a sentence to show under the button.
   *
   * Kept here rather than written into the rows, because "nothing is out of
   * date" has no row to live on: the rows only ever say something when there IS
   * an update, so a check that finds none would otherwise look identical to a
   * check that never ran. That was the whole complaint being fixed.
   */
  const [checkNote, setCheckNote] = useState("");
  const [checking, setChecking] = useState(false);

  /*
   * Separate from the catalog load, and a failure here must not blank the
   * catalog: not knowing whether an update is waiting is a missing button,
   * while not knowing what is installed is an empty tab.
   *
   * Reads only. The AppImage side of this answers from what the last check
   * wrote down, so calling it again after a check is what moves the rows.
   */
  const loadBuilds = useCallback(
    () =>
      callWithRetry(emulatorBuilds)
        .then((rows) =>
          setBuilds(Object.fromEntries(rows.map((row) => [row.id, row]))),
        )
        .catch((buildError) =>
          logError("could not read emulator builds", buildError),
        ),
    [],
  );

  /*
   * The one thing on this tab that goes to the network for every installed
   * AppImage emulator, so it happens because somebody asked and not because a
   * tab was opened. Flatpak emulators are already answered for by the two
   * queries `emulatorBuilds` makes.
   */
  const runCheck = useCallback(async () => {
    setChecking(true);
    setCheckNote("");
    try {
      // **Over the network, and it has to say so.** This asks each project's
      // release API in turn -- a dozen or more calls on a Deck with this many
      // emulators -- so the default two-second attempt expires long before the
      // answer arrives, reports "could not check for updates", and then tries
      // again up to eight times. Each retry starts the whole sweep afresh, so
      // one press could spend a hundred and sixty requests against GitHub's
      // sixty-an-hour budget for the address, and the rate limiting that
      // followed looked like GitHub being unreachable.
      const result = await callWithRetry(() => checkEmulatorUpdates(ports), OVER_THE_NETWORK);
      await loadBuilds();
      // The failures first, and kept even when something was checked
      // successfully: "everything is up to date" alongside a project that could
      // not be reached is the sentence that makes somebody stop looking.
      const parts: string[] = [];
      if (result.available > 0) {
        // Named for the list this button is under. It said "emulators" on both
        // tabs, so removing every port and pressing it answered "4 emulators
        // have updates" on a page with no ports on it.
        const noun = ports ? "port" : "emulator";
        parts.push(
          result.available === 1
            ? `1 ${noun} has an update.`
            : `${result.available} ${noun}s have updates.`,
        );
      } else if (result.checked > 0) {
        parts.push(
          ports
            ? "Every port is up to date."
            : "Every emulator from GitHub is up to date.",
        );
      } else if (!result.error) {
        // Nothing to check is not a failure and not a success. It is the state
        // of a Deck whose emulators all came from Flathub, which is most of
        // them, and saying "up to date" there would answer about emulators this
        // button never looked at.
        parts.push(
          ports
            ? "None of these come from GitHub, so there was nothing to ask about."
            : "None of these emulators come from GitHub, so there was nothing to ask about.",
        );
      }
      if (result.error) {
        parts.push(result.error);
      }
      setCheckNote(parts.join(" "));
    } catch (checkError) {
      logError("could not check emulators for updates", checkError);
      setCheckNote("Could not check for updates.");
    } finally {
      setChecking(false);
    }
  }, [loadBuilds, ports]);
  const takeReport = useCallback((report: FirmwareReport) => {
    setFirmwareUnread(false);
    setFirmware(
      Object.fromEntries(report.emulators.map((emulator) => [emulator.id, emulator.requirements])),
    );
  }, []);
  // A failure costs the rows' last line, not the list.
  const loadFirmware = useCallback(
    () =>
      callWithRetry(firmwareStatus)
        .then(takeReport)
        .catch((firmwareError) => {
          logError("could not read firmware status", firmwareError);
          setFirmwareUnread(true);
        }),
    [takeReport],
  );

  // Why any definition file was refused. Empty is the ordinary case.
  const [problems, setProblems] = useState<string[]>([]);

  const load = useCallback(() => {
    /*
     * Definitions first, and awaited before the catalog is listed.
     *
     * `imported_emulators` re-reads emulators.d and rebuilds the catalog as a
     * side effect, so listing in parallel with it is a race whose two outcomes
     * are "the definition you just sent is there" and "it is not". Awaited, the
     * tab also picks up a file that arrived since it was last open.
     *
     * A failure here must not cost the catalog -- not knowing why a definition
     * was refused is one missing row; not knowing what is installed is an empty
     * tab.
     */
    setLoading(true);
    setLoadFailed(false);
    void (async () => {
      try {
        setProblems((await callWithRetry(importedEmulators)).problems);
      } catch (problemError) {
        logError("could not read the imported definitions", problemError);
      }
      // Each row's registration, for its Edit button and its notices. Losing
      // it costs those, not the list.
      callWithRetry(listEmulators)
        .then((all) => setRegistered(Object.fromEntries(all.map((one) => [one.id, one]))))
        .catch((registeredError) => logError("could not list registrations", registeredError));
      callWithRetry(listEmulatorCatalog)
        .then((all) => setEntries(all.filter((entry) => Boolean(entry.port) === ports)))
        .catch((loadError) => {
          logError("could not read the catalog", loadError);
          setLoadFailed(true);
        })
        .finally(() => setLoading(false));
    })();
    void loadBuilds();
    if (view === "installed" && !ports) void loadFirmware();
  }, [loadBuilds, loadFirmware, ports, view]);

  // Where the "locate" picker starts. Read from the backend rather than
  // hardcoded, because the real home is not /home/deck on every install.
  useEffect(() => {
    callWithRetry(getStatus)
      .then((status) => setHomeDir(status.home_dir))
      .catch(() => undefined);
  }, []);

  useEffect(load, [load]);

  // Steam throws this panel's state away whenever the Quick Access panel
  // closes, so `busyId` comes back empty with the install still going and the
  // row offers Install again -- which started a second flatpak transaction on
  // the same lock. Asked on mount, so the row that is installing says so. The
  // backend refuses the duplicate too; this is the half that shows the truth.
  useEffect(() => {
    runningWork()
      .then((work) => {
        const id = runningId(work, "emulator_install_done");
        if (id) {
          setBusyId(id);
          setBusyLabel("Installing");
          setStatus("Installing...");
        }
      })
      .catch((askError) => logError("could not ask what is running", askError));
  }, []);

  useEffect(() => {
    const onProgress = (_id: string, text: string, pct: number) => {
      setStatus(text.length > 110 ? `${text.slice(0, 107)}...` : text);
      if (pct >= 0) setPercent(Math.max(0, Math.min(100, pct)));
    };
    const onDone = (id: string, ok: boolean, message: string) => {
      // Started by the other view: catch up, and leave the telling to it.
      if (busyRef.current !== id) {
        if (ok) {
          load();
        }
        return;
      }
      setBusyId("");
      setPercent(0);
      setStatus("");
      const entry = entries.find((item) => item.id === id);
      if (ok) {
        toaster.toast({
          title: `${entry?.name ?? "Emulator"} installed`,
          // A notice here means it installed but could not be registered, which
          // is the one case where "installed" alone would be misleading.
          body: message || "It is ready to pick when you add a game.",
        });
        setJustInstalled((ids) => [...ids, id]);
        // The row just installed loses its button, and with it the focus.
        // The next one still to install takes it, so several can be
        // installed in a row without going back to the top each time.
        if (view === "available") {
          const left = [...entries]
            .filter((item) => !item.present && item.id !== id && !justInstalled.includes(item.id))
            .sort(byName);
          const done = entry ? left.findIndex((item) => byName(item, entry) > 0) : -1;
          const next = done >= 0 ? left[done] : left[left.length - 1];
          if (next) setFocusNext((before) => ({ id: next.id, tick: (before?.tick ?? 0) + 1 }));
        }
        load();
        onChanged();
      } else {
        setError(message || "The install did not complete.");
      }
    };

    const progressListener = addEventListener<[id: string, text: string, percent: number]>(
      "emulator_install_progress",
      onProgress,
    );
    const doneListener = addEventListener<[id: string, ok: boolean, message: string]>(
      "emulator_install_done",
      onDone,
    );
    // Whoever changed the catalog, not only this panel. A definition can be
    // imported from the transfer dialog with this list open behind it, and
    // removing one is reachable from more than one place -- so the list is told
    // rather than each caller remembering to refresh it.
    const catalogListener = addEventListener("emulator_catalog_changed", () => {
      load();
      onChanged();
    });
    return () => {
      removeEventListener("emulator_install_progress", progressListener);
      removeEventListener("emulator_install_done", doneListener);
      removeEventListener("emulator_catalog_changed", catalogListener);
    };
  }, [entries, justInstalled, load, onChanged, view]);

  const start = useCallback(async (entry: CatalogEmulator) => {
    setBusyId(entry.id);
    setBusyLabel(`Installing ${entry.name}`);
    setError("");
    setPercent(0);
    setStatus("Starting...");
    try {
      const result = await installEmulator(entry.id);
      if (!result.ok) {
        setError(result.error ?? "Could not start the install.");
        setBusyId("");
      }
    } catch (startError) {
      logError("emulator install could not start", startError);
      setError("Could not start the install.");
      setBusyId("");
    }
  }, []);

  const confirmInstall = useCallback(
    (entry: CatalogEmulator) => {
      // Firmware is the honest part of this flow: the install gets you the
      // emulator, not necessarily a working system, and saying so before the
      // download beats a game that fails to boot afterwards.
      const needs = entry.firmware;
      if (needs.length === 0 && entry.verified && !entry.note) {
        void start(entry);
        return;
      }

      openModal(
        <ConfirmModal
          strTitle={`Install ${entry.name}?`}
          strOKButtonText="Install"
          onOK={() => void start(entry)}
          // Through strDescription rather than as children: it is typed as a
          // ReactNode and it is the form every other modal here already uses,
          // and ./steamui's props are a description of Steam's components
          // rather than a contract worth testing on the device.
          strDescription={
            <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
              <div>
                {entry.kind === "flatpak"
                  ? "Installed from Flathub for your user — no password needed."
                  : "Downloaded from the project's own releases."}
              </div>

              {entry.note && <div style={MUTED}>{entry.note}</div>}

              {/* Named before it happens rather than discovered afterwards.
                  This plugin fetching a binary from somebody else's project is
                  a thing to say out loud, even when it is small and the reason
                  is good -- and "where did that come from" is exactly the
                  question a silent download leaves behind. */}
              {entry.motion?.declared && (
                <div style={MUTED}>
                  A small motion server is downloaded with it, so the Deck's gyro
                  reaches games without giving up Steam Input. It runs only while
                  a game is open, and can be removed under Tools.
                </div>
              )}

              {!entry.verified && (
                <div style={MUTED}>
                  Its launch arguments are a best reading of the documentation rather than
                  confirmed behaviour. If a game opens the emulator but not the game, edit
                  them under Custom emulators.
                </div>
              )}

              {needs.length > 0 && (
                <div>
                  <div style={{ marginBottom: "4px" }}>You will also need to supply:</div>
                  {needs.map((requirement) => (
                    <div key={requirement.name} style={{ marginBottom: "4px" }}>
                      <div>{requirement.name}</div>
                      <div style={MUTED}>{requirement.note}</div>
                    </div>
                  ))}
                  <div style={MUTED}>
                    These are your own dumps and are never downloaded by this plugin. Send
                    them over with Transfer once the emulator is installed.
                  </div>
                </div>
              )}
            </div>
          }
        />,
      );
    },
    [start],
  );

  /**
   * The bracketing every awaited catalog action shares: row busy, act, refresh.
   *
   * Busy for the same reason installing is, and one that is not cosmetic:
   * without it the row looked idle for the seconds a flatpak transaction takes
   * and its buttons stayed live, so Remove could be pressed twice -- the second
   * call failing with "not installed" and reporting an error for something that
   * had just worked.
   *
   * No percentage, because none of these report one. The bar travels instead,
   * which is what "working, no idea how long" looks like.
   *
   * Cleared in `finally` here rather than by an event: unlike an install, these
   * are awaited rather than streamed, so nothing else will ever clear it.
   */
  const runBusy = useCallback(
    async (job: {
      entry: CatalogEmulator;
      /** Both the progress row's caption and the status line, e.g. "Removing PCSX2". */
      label: string;
      action: () => Promise<{ ok: boolean; error?: string }>;
      failure: string;
      success: { title: string; body: string };
    }) => {
      setBusyId(job.entry.id);
      setBusyLabel(job.label);
      setStatus(job.label);
      setPercent(-1);
      try {
        const result = await job.action();
        if (!result.ok) {
          showFailure(job.failure, result.error);
          return;
        }
        toaster.toast(job.success);
        load();
        onChanged();
      } finally {
        setBusyId("");
        setStatus("");
      }
    },
    [load, onChanged],
  );

  // No confirmation: this only adds a registration, and the Remove button
  // beside it undoes the whole thing.
  const register = useCallback(
    (entry: CatalogEmulator) => {
      void runBusy({
        entry,
        label: `Setting up ${entry.name}`,
        action: () => registerEmulator(entry.id),
        failure: "Could not set up",
        success: {
          title: `${entry.name} is ready`,
          body: `It can now be picked when adding a ${entry.system} game.`,
        },
      });
    },
    [runBusy],
  );

  // Opens the emulator's own interface as a Steam shortcut, then launches it.
  //
  // Through Steam rather than directly because gamescope only composites what
  // Steam started: run from the plugin, RPCS3's firmware installer opens a
  // dialog that is genuinely on screen in X and that nobody can ever see, and
  // waits for a click forever. This is the only route to the jobs an emulator
  // keeps behind its own windows.
  const openGui = useCallback(
    (entry: CatalogEmulator) => {
      setBusyId(entry.id);
      setBusyLabel(`Opening ${entry.name}`);
      setStatus(`Opening ${entry.name}`);
      setPercent(-1);
      void (async () => {
        try {
          const prepared = await prepareEmulatorGui(entry.id);
          if (!prepared.ok || !prepared.exe) {
            showFailure("Could not open", prepared.error);
            return;
          }

          const appId = await openSetupShortcut({
            title: prepared.title ?? entry.name,
            exe: prepared.exe,
            start_dir: prepared.start_dir,
            app_id: prepared.app_id,
          });
          if (!appId) {
            showFailure(
              `Could not open ${entry.name}`,
              // The shortcut is hidden, so "find it in your library" would send
              // somebody looking somewhere it does not appear.
              `Steam would not start it. "${prepared.title}" is in your hidden games if you want to run it yourself.`,
            );
            return;
          }
          onChanged();
        } catch (openError) {
          logError("could not open the emulator", openError);
          showFailure("Could not open", openError);
        } finally {
          setBusyId("");
          setStatus("");
        }
      })();
    },
    [onChanged],
  );

  // Bring-your-own: the plugin supplies the recipe, the user supplies the
  // binary. openFilePicker *rejects* when the user backs out, so a cancel has
  // to be caught rather than read off the result.
  const locate = useCallback(
    (entry: CatalogEmulator) => {
      void (async () => {
        let picked;
        try {
          picked = await openFilePicker(
            FileSelectionType.FILE,
            homeDir || "/home/deck",
            true,
          );
        } catch {
          return;
        }
        // Bound to a const so it stays narrowed inside the action closure.
        const path = picked?.path;
        if (!path) return;

        await runBusy({
          entry,
          label: `Setting up ${entry.name}`,
          action: () => locateEmulator(entry.id, path),
          failure: "Could not set up",
          success: {
            title: `${entry.name} is ready`,
            body: `It can now be picked when adding a ${entry.system} game.`,
          },
        });
      })();
    },
    [homeDir, runBusy],
  );

  // Removing an imported emulator means removing the definition, not
  // uninstalling anything: the binary is the user's and was never ours to
  // delete.
  const confirmForget = useCallback(
    (entry: CatalogEmulator) => {
      openModal(
        <ConfirmModal
          strTitle={entry.present && entry.kind !== "byo" ? `Remove ${entry.name}?` : `Forget ${entry.name}?`}
          strDescription={
            entry.present && entry.kind !== "byo"
              ? `This uninstalls ${entry.name} and removes the definition ` +
                `(${entry.source_file}). Both, because once the definition is gone ` +
                "there is no row left to uninstall it from. Games already added keep " +
                "their launcher scripts, and re-importing the file brings it all back."
              : `This removes the imported definition (${entry.source_file}) and its ` +
                "setup. Nothing is uninstalled — this plugin did not install anything " +
                "for it. Games already added keep their launcher scripts."
          }
          strOKButtonText="Forget"
          bDestructiveWarning
          onOK={() => {
            // The slowest of the three: this uninstalls the emulator before
            // deleting the definition, so it carries a whole flatpak or
            // AppImage removal behind one press.
            void runBusy({
              entry,
              label: `Removing ${entry.name}`,
              action: () => removeImportedEmulator(entry.id),
              failure: "Could not remove",
              success: { title: "Definition removed", body: entry.name },
            });
          }}
        />,
      );
    },
    [runBusy],
  );

  const confirmRemove = useCallback(
    (entry: CatalogEmulator) => {
      openModal(
        // The dialog owns the question -- keep this emulator's data or not --
        // because the answer changes what it says, and the panel owns what
        // happens after, because that is the row that goes busy.
        <RemoveEmulatorModal
          emulator={entry}
          onConfirm={(deleteData) => {
            void runBusy({
              entry,
              label: `Removing ${entry.name}`,
              action: () => uninstallEmulator(entry.id, deleteData),
              failure: "Could not remove emulator",
              success: {
                title: "Emulator removed",
                body: deleteData ? `${entry.name}, with its data` : entry.name,
              },
            });
          }}
        />,
      );
    },
    [runBusy],
  );

  const refused = importProblems(problems);

  // Nothing installed from a release means nothing for the check to ask about.
  // This list's rows only: `builds` covers the whole catalog.
  const hasReleaseBuilds = entries.some(
    (entry) => builds[entry.id]?.channel === "github",
  );

  const installed = view === "installed";
  const shown = [...entries]
    .filter((entry) => (installed ? entry.present : !entry.present || justInstalled.includes(entry.id)))
    .sort(byName);

  const firstToInstall = shown.find((entry) => !entry.present)?.id;
  const focusId = focusNext?.id ?? firstToInstall;
  // The chip button on a failed read too: the dialog reads again, and is the
  // way to the files whether or not this list could tell.
  const hasFirmware = (entry: CatalogEmulator) =>
    (firmware[entry.id]?.length ?? 0) > 0 || (firmwareUnread && !firmware[entry.id] && entry.firmware.length > 0);

  const row = (entry: CatalogEmulator) => {
    const actions = emulatorRowActions(entry);
    // Five full-size icons run past the card's edge, so a row that has five
    // gets narrower ones. Counted the way the buttons below decide.
    const buttonCount = [
      actions.register,
      builds[entry.id] && !builds[entry.id].reason,
      actions.gui,
      installed && hasFirmware(entry),
      actions.locate,
      registered[entry.id],
      actions.install || actions.remove,
      actions.forget,
    ].filter(Boolean).length;
    const iconStyle = buttonCount >= 5 ? ICON_BUTTON_NARROW : ICON_BUTTON;
    if (busyId === entry.id) {
      // The same Field as every other row, with the bar in the description,
      // so an installing row keeps its name's size and inset.
      return (
        <Field
          label={entry.name}
          description={
            <InstallProgress
              inline
              label={busyLabel || `Working on ${entry.name}`}
              percent={percent}
              status={status}
            />
          }
        />
      );
    }
    if (!installed && entry.present) {
      return (
        <Field label={entry.name} description={details(entry, builds[entry.id])} childrenContainerWidth="min">
          <div style={{ fontSize: "13px", opacity: 0.8, whiteSpace: "nowrap", display: "flex", alignItems: "center", gap: "6px" }}>
            <FaCheckCircle style={{ color: STATE_COLOR.installed }} />
            Installed
          </div>
        </Field>
      );
    }
    return (
      <Field
        label={entry.name}
        description={
          <>
            <div>{details(entry, builds[entry.id])}</div>
            {installed && <NeedsLine items={needs(entry, firmware[entry.id], firmwareUnread)} />}
            {/* The thing to do about either notice is update the emulator,
                and this row is where that happens. */}
            {(registered[entry.id]?.fix_notices ?? []).map((notice) => (
              <div key={notice.id} style={{ paddingTop: "4px", opacity: 0.9 }}>
                {notice.name}: {notice.note}
              </div>
            ))}
            {registered[entry.id]?.source_notice && (
              <div style={{ paddingTop: "4px", opacity: 0.9 }}>
                {registered[entry.id].source_notice}
              </div>
            )}
          </>
        }
        childrenContainerWidth="min"
      >
              <div style={{ display: "flex", gap: "6px" }}>
                {/* Installed elsewhere and never registered here: the only row
                    that would otherwise offer nothing but Remove, leaving no
                    way to make the emulator usable. */}
                {actions.register && (
                  <DialogButton
                    disabled={Boolean(busyId)}
                    onClick={() => register(entry)}
                    style={iconStyle}
                    // Each icon's legend word goes in Steam's footer.
                    onOKActionDescription="Set up for adding games"
                  >
                    <FaLink />
                  </DialogButton>
                )}
                {/* Only for an emulator whose build can actually be moved --
                    a user-scope flatpak that is installed. Everything else is
                    absent rather than disabled: an AppImage has no published
                    history to choose from, and a system-scope flatpak would need
                    a password this plugin cannot give.

                    One button for four things (update, the list of earlier
                    builds, the hold and its release) because this row already
                    carries up to four of its own, and six small icons in a row
                    cannot be hit with a thumbstick. */}
                {builds[entry.id] && !builds[entry.id].reason && (
                  <DialogButton
                    disabled={Boolean(busyId)}
                    onClick={() =>
                      openModal(
                        <EmulatorVersionModal
                          emulator={builds[entry.id]}
                          onChanged={() => {
                            load();
                            onChanged();
                          }}
                        />,
                      )
                    }
                    style={iconStyle}
                    onOKActionDescription="Version"
                  >
                    <FaCodeBranch />
                  </DialogButton>
                )}
                {/* Registered installs only: opening the interface of an
                    emulator this plugin does not know about would give a
                    window with nothing behind it. */}
                {actions.gui && (
                  <DialogButton
                    disabled={Boolean(busyId)}
                    onClick={() => openGui(entry)}
                    style={iconStyle}
                    onOKActionDescription="Open the emulator"
                  >
                    <FaWindowMaximize />
                  </DialogButton>
                )}
                {/* Bring-your-own: there is nothing to download, so the
                    action is to point at the binary. Offered again once
                    located, because an AppImage the user replaced with a newer
                    build is the ordinary case rather than an error. */}
                {actions.locate && (
                  <DialogButton
                    disabled={Boolean(busyId)}
                    onClick={() => locate(entry)}
                    style={iconStyle}
                    onOKActionDescription="Point at the file"
                  >
                    <FaFolderOpen />
                  </DialogButton>
                )}
                {/* The emulator's own files: what the last line says, and
                    where they are sent, installed and removed. */}
                {installed && hasFirmware(entry) && (
                  <DialogButton
                    disabled={Boolean(busyId)}
                    onClick={() =>
                      openModal(
                        <FirmwareModal
                          emulatorId={entry.id}
                          emulatorName={entry.name}
                          onReport={takeReport}
                        />,
                      )
                    }
                    style={iconStyle}
                    onOKActionDescription="BIOS and firmware"
                  >
                    <FaMicrochip />
                  </DialogButton>
                )}
                {/* The registration's own details, on the row it came from
                    rather than on a second copy of the row further down. */}
                {registered[entry.id] && (
                  <DialogButton
                    disabled={Boolean(busyId)}
                    onClick={() =>
                      openModal(
                        <EmulatorEditorModal
                          emulator={registered[entry.id]}
                          onSaved={() => {
                            load();
                            onChanged();
                          }}
                        />,
                      )
                    }
                    style={iconStyle}
                    onOKActionDescription="Edit"
                  >
                    <FaPen />
                  </DialogButton>
                )}
                {/* Installing and forgetting are independent, and conflating
                    them cost a working button: while an imported entry was
                    always bring-your-own, "imported" and "installable" could
                    not both be true, so one chain served for both. Once an
                    imported definition could name a source, that chain reached
                    Forget first and the download button became unreachable --
                    the emulator looked un-installable with no way to say why.

                    Install/remove follows the source; Forget follows where the
                    definition came from. A bring-your-own entry has neither:
                    nothing to download, and the binary is the user's rather
                    than something this plugin put there and may take away. */}
                {(actions.install || actions.remove) &&
                  (actions.remove ? (
                    <DialogButton
                      // A system-wide flatpak belongs to root, so removal would
                      // hit a password prompt nothing here can answer.
                      disabled={Boolean(busyId) || entry.scope === "system"}
                      onClick={() => confirmRemove(entry)}
                      style={iconStyle}
                      onOKActionDescription="Uninstall"
                    >
                      <FaTrash />
                    </DialogButton>
                  ) : (
                    <DialogButton
                      disabled={Boolean(busyId)}
                      onClick={() => confirmInstall(entry)}
                      // The dialog opens on its first row, not on Import below.
                      autoFocus={!installed && entry.id === focusId}
                      // A new key remounts it, which is what lets autoFocus
                      // move focus here again after an install.
                      key={entry.id === focusNext?.id ? `focus-${focusNext.tick}` : "install"}
                      style={iconStyle}
                      onOKActionDescription="Install"
                    >
                      <FaDownload />
                    </DialogButton>
                  ))}
                {actions.forget && (
                  <DialogButton
                    disabled={Boolean(busyId)}
                    onClick={() => confirmForget(entry)}
                    style={iconStyle}
                    onOKActionDescription="Forget"
                  >
                    <FaEraser />
                  </DialogButton>
                )}
              </div>
      </Field>
    );
  };

  const problemsRow = refused && (
    <Field
      label={refused.label}
      description={
        <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
          {refused.refusals.map((item) => (
            /* Wrapped rather than truncated: this is all the user gets to act
               on. `anywhere` because it carries a filename without spaces. */
            <div key={item.headline} style={{ overflowWrap: "anywhere" }}>
              <div>{item.headline}</div>
              {item.details.map((detail) => (
                <div key={detail} style={{ paddingLeft: "12px" }}>
                  {detail}
                </div>
              ))}
            </div>
          ))}
          <div style={MUTED}>Fix the file and send it again, or remove it.</div>
        </div>
      }
    />
  );

  const loadingRow = loading ? (
    <Field label="Loading..." />
  ) : loadFailed ? (
    <ButtonItem
      layout="below"
      description={`DeckyEmu didn't answer, so the list of ${ports ? "ports" : "emulators"} couldn't load.`}
      onClick={load}
    >
      Try again
    </ButtonItem>
  ) : null;

  const errorRow = error && (
    <div style={{ color: "#e35d5d", fontSize: "13px", padding: "4px 0" }}>{error}</div>
  );

  if (!installed) {
    return (
      <>
        {problemsRow}
        {loadingRow}
        {!loading && !loadFailed && shown.length === 0 && (
          <Field
            description={ports ? "Every port in the list is installed." : "Every emulator in the list is installed."}
          />
        )}
        {shown.length > 0 && (
          <ScrollList style={{ maxHeight: "44vh" }}>
            {shown.map((entry) => (
              <div key={entry.id}>{row(entry)}</div>
            ))}
          </ScrollList>
        )}
        {errorRow}
        <div style={{ marginTop: "12px" }}>
          <ButtonItem
            layout="below"
            description={`A .deckyemu.json sent with Transfer to ${device()}. You see what it installs first.`}
            onClick={() =>
              openModal(
                <ImportDefinitionModal
                  onImported={() => {
                    load();
                    onChanged();
                  }}
                />,
              )
            }
          >
            Import a definition
          </ButtonItem>
        </div>
      </>
    );
  }

  const openInstall = () =>
    openModal(
      <CatalogInstallModal
        ports={ports}
        onChanged={() => {
          load();
          onChanged();
        }}
      />,
    );

  return (
    // Untitled: SidebarNavigation already renders the tab's heading.
    <PanelSection>
      {!loading && !loadFailed && shown.length === 0 && (
        <PanelSectionRow>
          <Field
            description={
              ports
                ? "Native versions of single games. Install one, then add your own copy of the game the usual way."
                : "For the systems RetroArch does not cover. Install one and the system, file types and launch arguments are set up for you."
            }
          />
        </PanelSectionRow>
      )}

      {/* Getting another one and checking these for updates are what this
          tab is for, so they lead it. The icons below have no labels, so
          their meanings sit one press away. */}
      <PanelSectionRow>
        <Focusable style={{ display: "flex", gap: "8px", padding: "8px 0" }} flow-children="row">
          <DialogButton style={{ flex: 1, minWidth: 0 }} onClick={openInstall}>
            {ports ? "Install a port" : "Install an emulator"}
          </DialogButton>
          {hasReleaseBuilds && (
            <DialogButton style={{ flex: 1, minWidth: 0 }} disabled={checking} onClick={() => void runCheck()}>
              {checking ? "Checking..." : "Check for updates"}
            </DialogButton>
          )}
          <DialogButton
            onClick={() => openModal(<EmulatorLegendModal />)}
            style={ICON_BUTTON}
            onOKActionDescription="What the buttons mean"
          >
            <FaQuestion />
          </DialogButton>
        </Focusable>
      </PanelSectionRow>
      {checkNote && (
        <PanelSectionRow>
          <Field description={checkNote} />
        </PanelSectionRow>
      )}

      {loadingRow && <PanelSectionRow>{loadingRow}</PanelSectionRow>}

      {shown.map((entry) => (
        <PanelSectionRow key={entry.id}>{row(entry)}</PanelSectionRow>
      ))}

      {errorRow && <PanelSectionRow>{errorRow}</PanelSectionRow>}
    </PanelSection>
  );
}
