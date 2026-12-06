import {
  ToggleField,
  ButtonItem,
  ConfirmModal,
  PanelSection,
  PanelSectionRow,
} from "./steamui";
import { addEventListener, removeEventListener, toaster } from "./host";
import { useCallback, useEffect, useState } from "react";

import {
  clearLibrary,
  cloudBackupNow,
  cloudStatus,
  cloudWaiting,
  fetchGameIcon,
  gamesWithoutIcon,
  getSettings,
  listAdded,
  setSettings,
  type AddedGame,
  type GameWithoutIcon,
} from "./backend";
import { removeShortcut, setShortcutIcon } from "./steam";
import { ProgressBar } from "./TransferModal";
import { useCopyPercent } from "./useCopyPercent";
import { namesOf } from "./waitingNames";
import { sweepEmptyCollections, unfileGames } from "./collections";
import { AddedGamesModal } from "./AddedGamesModal";
import { clearWarning, shouldConfirmClear } from "./clearWarning";
import { DANGER_CLASS, DANGER_CSS } from "./danger";
import { InstallProgress } from "./InstallProgress";
import { OrphanModal } from "./OrphanModal";
import { CloudSetupModal } from "./CloudSetupModal";
import { RestoreSavesModal } from "./RestoreSavesModal";
import { FullBackupModal } from "./FullBackupModal";
import { CompressModal } from "./CompressModal";
import { SendLiveModal } from "./SendLiveModal";
import { RestoreEverythingModal } from "./RestoreEverythingModal";
import { callWithRetry } from "./timeout";
import { humanSize } from "./TransferModal";
import { ago } from "./ago";
import { logError } from "./logError";
import { openModal } from "./modalStack";
import { showFailure } from "./showFailure";
import { device } from "./device";
import { GameModeSetting } from "./GameModeRow";

interface Props {
  onRefresh: () => void;
}

/**
 * How much of the bar the backend's own work is worth.
 *
 * Deleting the files is where the minutes go -- an unpacked PS3 game is an
 * rmtree over tens of gigabytes -- while emptying the collections and removing
 * the shortcuts is a handful of Steam calls. A bar split evenly would crawl to
 * halfway and then jump.
 */
const BACKEND_SHARE = 0.9;

/**
 * What to do about games already in Steam: find the ones that drifted out of
 * sync, or take every one of them back out.
 *
 * Nothing here is a setting, which is why it is no longer called one -- both
 * controls act on the library immediately.
 */
export function LibraryPanel({ onRefresh }: Props) {
  const [clearing, setClearing] = useState(false);
  /*
   * What the clear is doing right now, on one 0-100 scale that spans both
   * halves of it.
   *
   * The backend reports its own progress and knows nothing of the Steam side,
   * so its number is folded into the first `BACKEND_SHARE` here rather than
   * shown raw -- otherwise the bar would fill, then sit at 100% while the
   * collections and shortcuts are still going.
   */
  const [progress, setProgress] = useState({ text: "", percent: 0 });
  // null while unread and after a failed read, which is not the same as 0 --
  // nothing here may treat "could not ask" as "there is nothing there".
  const [games, setGames] = useState<AddedGame[] | null>(null);
  /**
   * The added-games layout, or null until the setting has been read.
   *
   * Null disables the switch rather than showing it off, so it cannot be
   * flipped in the moment before its real value lands -- which would write the
   * default back over whatever was already stored.
   */
  const [tabs, setTabs] = useState<boolean | null>(null);
  const [cloudRemote, setCloudRemote] = useState("");
  /* The automatic copy: whether it is on, and when it last ran. Read with the
     destination, since neither means anything without the other. */
  const [afterPlay, setAfterPlay] = useState(true);
  const [beforePlay, setBeforePlay] = useState(true);
  const [lastSync, setLastSync] = useState(0);
  // Which copy is running, or "" -- see `cloud_copying`. Two of the four start
  // on their own and say nothing, and an automatic thing that never shows
  // itself is reported as a plugin that is not working.
  const [copying, setCopying] = useState("");
  const [signinLost, setSigninLost] = useState(false);
  const [signingIn, setSigningIn] = useState("");
  // Emulators whose saves are newer than the last copy that went up. Read after
  // the tab has drawn: answering walks every save directory on the Deck.
  const [waiting, setWaiting] = useState<{ id: string; name: string }[]>([]);
  const percent = useCopyPercent(copying);
  /*
   * Games still wearing the shipped icon, and how far through fetching real
   * ones we are.
   *
   * Null while unread, so the button does not flash into view and reflow the
   * rows under it before we know whether there is anything to do.
   */
  const [plain, setPlain] = useState<GameWithoutIcon[] | null>(null);
  const [icons, setIcons] = useState({ running: false, done: 0, found: 0 });

  // Bound to the component rather than started with the clear: the backend
  // emits from the moment the call lands, and a listener attached inside the
  // handler races the first few events on a large library.
  useEffect(() => {
    const onProgress = (text: string, percent: number) =>
      setProgress({
        text,
        percent: Math.round(Math.max(0, Math.min(100, percent)) * BACKEND_SHARE),
      });
    const listener = addEventListener<[text: string, percent: number]>(
      "clear_library_progress",
      onProgress,
    );
    return () => removeEventListener("clear_library_progress", listener);
  }, []);

  useEffect(() => {
    // A failure leaves the switch disabled rather than reporting anything: not
    // knowing the layout preference is a switch nobody can flip, which is a far
    // smaller problem than the two buttons below it not working.
    callWithRetry(getSettings)
      .then((settings) => setTabs(Boolean(settings.added_games_tabs)))
      .catch((error) => logError("could not read the added-games layout", error));
  }, []);

  // What has not been copied up yet. Its own call because answering walks every
  // save directory on the Deck, and this asks after the tab has drawn.
  const loadWaiting = useCallback(() => {
    cloudWaiting()
      .then((result) => setWaiting(result.waiting || []))
      .catch((error) => logError("could not read what is waiting to be copied", error));
  }, []);

  useEffect(() => loadWaiting(), [loadWaiting]);

  // A copy can start while this panel is open -- closing a game is how most of
  // them start -- and the backend says so rather than being asked on a timer.
  useEffect(() => {
    const moving = addEventListener<[kind: string]>(
      "cloud_copying",
      (kind) => {
        setCopying(kind || "");
        if (kind) return;
        // Finishing is what empties the waiting list and moves "last copied",
        // and this panel is showing both.
        loadWaiting();
        void cloudStatus(false)
          .then((result) => setLastSync(Number(result.last_sync) || 0))
          .catch((error) => logError("could not re-read the cloud status", error));
      },
    );
    return () => removeEventListener("cloud_copying", moving);
  }, [loadWaiting]);

  const loadCloud = useCallback(() => {
    // The row names the service, which is local. Asking the provider who you
    // are would be two round trips on every open of the Library tab.
    cloudStatus(false)
      .then((result) => {
        setAfterPlay(Boolean(result.after_play));
        setBeforePlay(Boolean(result.before_play));
        setLastSync(Number(result.last_sync) || 0);
        setCopying(String(result.copying || ""));
        setSigninLost(Boolean(result.signin_lost));
        setSigningIn(String(result.signing_in || ""));
        return result;
      })
      .then((result) =>
        // The service, and the account when the service will say. Never the
        // rclone name: that is a config key the Deck picked for itself, and a
        // row reading "saves go to dropbox-2" says less than "Dropbox" does.
        setCloudRemote(
          result.remote
            ? [result.label || result.kind, result.account].filter(Boolean).join(" — ")
            : "",
        ),
      )
      .catch((error) => logError("could not read the cloud destination", error));
  }, []);

  // Again whenever the storage in use changes, which happens in a dialog
  // over this panel or on a phone.
  useEffect(() => {
    loadCloud();
    const changed = addEventListener<[]>("cloud_storage_changed", () => {
      loadCloud();
      loadWaiting();
    });
    return () => removeEventListener("cloud_storage_changed", changed);
  }, [loadCloud, loadWaiting]);

  const loadPlainIcons = useCallback(() => {
    gamesWithoutIcon()
      .then(setPlain)
      .catch((error: unknown) => {
        // The button simply does not appear. Nothing else on this tab depends
        // on the answer.
        logError("could not check which games have no icon", error);
        setPlain([]);
      });
  }, []);

  useEffect(() => loadPlainIcons(), [loadPlainIcons]);

  /**
   * Fetch a real icon for every game that has only the shipped one.
   *
   * One game at a time on purpose. Each is a SteamGridDB search, an icon
   * lookup and a download, and firing a library's worth of those at once is
   * how a key gets rate-limited -- so this is a slow, visible, one-off action
   * rather than anything automatic.
   *
   * A game SteamGridDB has no icon for is not a failure and does not stop the
   * run; it keeps the picture it has.
   */
  const fetchIcons = useCallback(async () => {
    const waiting = plain ?? [];
    if (waiting.length === 0) return;

    setIcons({ running: true, done: 0, found: 0 });
    let found = 0;
    for (const [index, game] of waiting.entries()) {
      try {
        const result = await fetchGameIcon(game.app_id);
        // The path is set either way. Not finding an icon answers with the
        // shipped picture, so a game that had none at all leaves this with the
        // plain tile rather than staying blank -- `found` is only the tally.
        if (result.ok && result.path) {
          setShortcutIcon(game.app_id, result.path);
          if (result.found) found += 1;
        }
      } catch (error) {
        logError(`could not fetch an icon for ${game.app_id}`, error);
      }
      setIcons({ running: true, done: index + 1, found });
    }

    setIcons({ running: false, done: waiting.length, found });
    toaster.toast({
      title: "Icons",
      body:
        found === 0
          ? "No icons found for these games."
          : `${found} of ${waiting.length} game(s) got their own icon.`,
    });
    loadPlainIcons();
  }, [plain, loadPlainIcons]);

  const loadGames = useCallback(async () => {
    try {
      setGames(await callWithRetry(listAdded));
    } catch (error) {
      logError("could not list added games", error);
      setGames(null);
    }
  }, []);

  useEffect(() => {
    void loadGames();
  }, [loadGames]);

  /**
   * Undo everything this plugin has added: shortcuts, collections and launchers.
   *
   * Order matters. Collections are emptied first, while the app overviews Steam
   * needs to identify those apps still exist -- removing the shortcuts first would
   * leave the collections behind holding nothing. Each collection is only deleted
   * once it is empty, so anything the user dragged in by hand survives.
   *
   * The games go too — the ROMs this plugin filed and the games it unpacked into
   * emulators — for the same reason removing one game deletes it. A ROM the user
   * keeps somewhere of their own was never ours to move and is left alone.
   */
  const clearEverything = useCallback(async () => {
    setClearing(true);
    // Named before the first event arrives. The backend has to read the
    // registry and walk the first game before it can say whose files it is
    // deleting, and an empty bar in the meantime says nothing.
    setProgress({ text: "Deleting games", percent: 0 });
    try {
      const cleared = await clearLibrary();

      await unfileGames(cleared.games, (done, total) =>
        setProgress({
          text: `Emptying collections (${done + 1} of ${total})`,
          percent: Math.round(100 * BACKEND_SHARE + (5 * done) / total),
        }),
      );

      setProgress({ text: "Removing shortcuts", percent: 95 });
      for (const game of cleared.games) {
        removeShortcut(game.app_id);
      }
      for (const appId of cleared.unclaimed ?? []) {
        removeShortcut(appId);
      }

      // A backstop for shelves earlier sessions left standing, not the
      // mechanism for the games just removed -- see `sweepEmptyCollections`.
      // Clearing the library was the one place certain to have just made some
      // and it swept none of them.
      setProgress({ text: "Deleting empty collections", percent: 97 });
      const emptied = await sweepEmptyCollections();
      setProgress({ text: "Done", percent: 100 });

      const removed = [`${cleared.launchers_deleted} launcher(s) deleted`];
      if (emptied > 0) removed.push(`${emptied} empty collection(s) deleted`);
      if (cleared.freed) removed.push(`${humanSize(cleared.freed)} freed`);

      toaster.toast({
        title:
          cleared.games.length > 0
            ? `Removed ${cleared.games.length} game(s)`
            : "Nothing to remove",
        body:
          cleared.games.length > 0
            ? `${removed.join(", ")}.`
            : "No games were tracked by DeckyEmu.",
      });
      // The row above still shows the old count until this runs, and it sits
      // directly over the button that was just pressed.
      void loadGames();
      onRefresh();
    } catch (error) {
      logError("could not clear the library", error);
      showFailure(
        "Could not clear the library",
        "Nothing may have been removed. Diagnostics has the log.",
      );
    } finally {
      setClearing(false);
    }
  }, [onRefresh, loadGames]);

  /*
   * Counted at the moment of asking, not from whatever the tab read on mount.
   *
   * The confirmation sentence is the whole of the protection here -- there is no
   * undo and no checkbox -- so a number in it has to be the number that is about
   * to go. The list can have changed since this tab loaded: the games modal
   * above removes games, and it is the obvious thing to have just been using.
   *
   * A failed read falls back to the wording with no count rather than guessing
   * one. Vague and true beats specific and wrong on a dialog that deletes games.
   */
  const confirmClearEverything = useCallback(async () => {
    let count: number | null = null;
    try {
      const current = await callWithRetry(listAdded);
      setGames(current);
      count = current.length;
    } catch (error) {
      logError("could not count games before clearing", error);
    }

    if (!shouldConfirmClear(count)) {
      toaster.toast({
        title: "Nothing to remove",
        body: "No games are tracked by DeckyEmu.",
      });
      return;
    }

    openModal(
      <ConfirmModal
        strTitle="Remove every DeckyEmu game?"
        strDescription={clearWarning(count)}
        strOKButtonText="Remove everything"
        bDestructiveWarning
        onOK={() => void clearEverything()}
      />,
    );
  }, [clearEverything]);

  return (
    <>
      <style>{DANGER_CSS}</style>

      {/* Untitled: the sidebar already says "Library", and a PanelSection title
          that repeats its tab prints the heading twice. */}
      <PanelSection>
        {/* First, and above the two controls that act on the library, because
            this is the one that shows what they would be acting on. The count
            was only in the Quick Access panel, so the tab holding
            "remove everything" was the one place you could not see what
            everything meant.

            Rendered whether or not the count has arrived, rather than appearing
            when it does -- a row that materialises reflows the two buttons under
            it, and those buttons are the reason anyone is on this tab. */}
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={games !== null && games.length === 0}
            onClick={() =>
              openModal(
                <AddedGamesModal
                  onChanged={() => {
                    void loadGames();
                    onRefresh();
                  }}
                />,
              )
            }
            description={
              games === null
                ? "Rename a game, change what runs it, replace its artwork, or remove it."
                : games.length === 0
                  ? "Games added from the Quick Access panel appear here."
                  : "Rename a game, change what runs it, replace its artwork, or remove it."
            }
          >
            {games === null
              ? "Added games"
              : games.length === 0
                ? "No games added yet"
                : `Added games (${games.length})`}
          </ButtonItem>
        </PanelSectionRow>

        {/* Only when there is something to fix, because that is the whole of
            what it offers. Every game gets an icon when it is added -- the one
            SteamGridDB had, or a plain gamepad tile -- so this is for the games
            that ended up on the tile, which is all of them for a library added
            before icons existed. */}
        {plain !== null && plain.length > 0 && (
          <PanelSectionRow>
            <ButtonItem
              layout="below"
              disabled={icons.running}
              onClick={() => void fetchIcons()}
              description={
                icons.running
                  ? `Looking each one up on SteamGridDB. ${icons.found} found so far.`
                  : `${plain.length} game(s) are using the plain icon. This looks each one up on SteamGridDB, which takes a moment per game.`
              }
            >
              {icons.running
                ? `Fetching icons... (${icons.done} of ${plain.length})`
                : "Get real icons for these games"}
            </ButtonItem>
          </PanelSectionRow>
        )}

        {/* Directly under the button it governs, rather than in a settings
            group of its own: it changes what opening that list looks like, and
            nothing else. */}
        <PanelSectionRow>
          <ToggleField
            label="One tab per system"
            description="One tab per system, switched with L1 and R1. Handy when a system has a lot of games."
            checked={tabs === true}
            disabled={tabs === null}
            onChange={(value) => {
              // Optimistic, and safe to be: the switch is the whole of the
              // change, so a write that fails leaves a stale toggle rather than
              // a library in a state nobody asked for. Put back on failure.
              setTabs(value);
              setSettings({ added_games_tabs: value }).catch((error) => {
                logError("could not save the added-games layout", error);
                setTabs(!value);
              });
            }}
          />
        </PanelSectionRow>

        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => openModal(<OrphanModal onChanged={onRefresh} />)}
            description="Finds games whose ROM or launcher has gone missing, records with no Steam shortcut, empty collections, and games left behind by a previous install."
          >
            Check the library
          </ButtonItem>
        </PanelSectionRow>

        {/* A PC only. Here because it is about how Steam's library is opened,
            and the panel's setup row goes away once Steam is in Game Mode. */}
        <GameModeSetting />
      </PanelSection>

      {/* Where saves go and whether they are there, in one row; the copy
          button only when it has something to do; one switch for both
          automatic copies. */}
      <PanelSection title="Save data">
        <PanelSectionRow>
          <ButtonItem
            label="Cloud saves"
            onClick={() => openModal(<CloudSetupModal />)}
            description={
              signingIn
                ? `Signing in to ${signingIn} in Steam's browser. Open this to cancel.`
                : !cloudRemote
                ? "Not set up. Keeps saves in Dropbox, WebDAV, SFTP or S3, set up from a phone or PC."
                : signinLost
                  ? `${cloudRemote}. The sign-in has expired, so nothing is copied. Open this to sign in again.`
                  : copying
                  ? `${cloudRemote}. Copying...`
                  : waiting.length > 0
                    ? `${cloudRemote}. ${namesOf(waiting)} ${waiting.length === 1 ? "has" : "have"} saves not copied yet.`
                    : lastSync
                      ? `${cloudRemote}. Everything copied ${ago(lastSync)}.`
                      : `${cloudRemote}. Nothing copied yet.`
            }
          >
            {cloudRemote ? "Change" : "Set up"}
          </ButtonItem>
        </PanelSectionRow>

        {cloudRemote && copying && (
          <PanelSectionRow>
            <div style={{ paddingBottom: "8px" }}>
              <ProgressBar fraction={percent < 0 ? -1 : percent / 100} />
            </div>
          </PanelSectionRow>
        )}

        {cloudRemote && !copying && (waiting.length > 0 || !(beforePlay && afterPlay)) && (
          <PanelSectionRow>
            <ButtonItem
              layout="below"
              onClick={() => {
                void cloudBackupNow(waiting.length > 0 ? waiting.map((one) => one.id) : null)
                  .then((result) => {
                    if (!result.ok) {
                      showFailure("Could not copy the saves", result.error);
                    }
                  })
                  .catch((error) => logError("could not start the copy", error));
              }}
            >
              Upload saves now
            </ButtonItem>
          </PanelSectionRow>
        )}

        {cloudRemote && (
          <PanelSectionRow>
            <ToggleField
              label="Sync automatically"
              description="Saves come down before a game starts and go up after it closes. Off for a slow connection."
              checked={beforePlay && afterPlay}
              onChange={(on) => {
                // Both halves move together; a failed write shows as the
                // switch going back.
                setBeforePlay(on);
                setAfterPlay(on);
                void setSettings({ cloud_before_play: on, cloud_after_play: on })
                  .then(() => cloudStatus(false))
                  .then((result) => {
                    setBeforePlay(Boolean(result.before_play));
                    setAfterPlay(Boolean(result.after_play));
                    setLastSync(Number(result.last_sync) || 0);
                  })
                  .catch((error) => {
                    logError("could not change automatic sync", error);
                    setBeforePlay(!on);
                    setAfterPlay(!on);
                  });
              }}
            />
          </PanelSectionRow>
        )}


        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => openModal(<RestoreSavesModal />)}
            description={`From your cloud storage, or the copies kept on this ${device()} when saves were replaced. Nothing here is overwritten unless you ask.`}
          >
            Restore saves
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="Storage">
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => openModal(<CompressModal />)}
            description="Shrink disc images and ROMs into files their emulators read directly."
          >
            Compress games
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      {/* Two sections, because they are two different things. A live
          transfer goes straight to another device running DeckyEmu and
          makes no file; an archive is one .zip, kept somewhere and
          restored later. Four buttons under one heading read as one thing four ways
          and nobody could tell them apart. */}
      <PanelSection title="Live transfer">
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => openModal(<SendLiveModal />)}
            description="Straight to another Deck or PC on your network. No file."
          >
            Send to another Deck or PC
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => openModal(<RestoreEverythingModal transfer />)}
            description="Pick what to bring from another Deck or PC on your network."
          >
            Receive from another Deck or PC
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="Archives">
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => openModal(<FullBackupModal />)}
            description="Everything in one .zip, on an SD card, USB drive, phone or PC."
          >
            Make an archive
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => openModal(<RestoreEverythingModal />)}
            description="From a DeckyEmu archive .zip made here or on another device."
          >
            Restore an archive
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="Starting over">
        <PanelSectionRow>
          <div className={DANGER_CLASS}>
            {/* The bar goes where the description does, and the button stays
                put. This can run for minutes -- deleting an unpacked game is
                tens of gigabytes -- and "Removing..." over a disabled button
                looked the same at second one and minute three. There is no
                second window on a Deck to check whether it is still alive. */}
            <ButtonItem
              layout="below"
              onClick={() => void confirmClearEverything()}
              disabled={clearing}
              description={
                clearing ? (
                  <InstallProgress
                    inline
                    label="Removing"
                    percent={progress.percent}
                    status={progress.text}
                  />
                ) : (
                  `Deletes every shortcut, launcher and empty collection DeckyEmu made, and every ROM, unpacked game, update and DLC it put on this ${device()}.`
                )
              }
            >
              {clearing ? "Removing..." : "Delete all DeckyEmu games and their files"}
            </ButtonItem>
          </div>
        </PanelSectionRow>
      </PanelSection>
    </>
  );
}
