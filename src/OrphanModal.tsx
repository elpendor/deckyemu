import { ConfirmModal, DialogButton, Focusable, ModalRoot, Spinner } from "./steamui";
import { toaster } from "./host";
import { useCallback, useEffect, useState } from "react";

import {
  adoptPreviousInstall,
  auditLibrary,
  collectionShape,
  collectionTargets,
  deleteRom,
  deleteStrayLaunchers,
  discardPreviousInstall,
  forgetGames,
  type AuditReport,
  fullRestoreRekey,
  deleteLeftovers,
} from "./backend";
import {
  addAppsToCollection,
  fileUnfiledGames,
  findEmptyCollections,
  findGoneInCollections,
  findStaleCollections,
  findUnfiledGames,
  pruneStaleCollections,
  removeShortcut,
  repointShortcut,
  shortcutExists,
  type StaleCollection,
} from "./steam";
import { deleteEmptied, forgetDeleted, unfileGames } from "./collections";
import { humanSize } from "./TransferModal";
import { device } from "./device";
import { ownedCollectionMatcher } from "./collectionMatch";
import { callWithRetry } from "./timeout";
import { logError } from "./logError";
import { openModal } from "./modalStack";
import { plural } from "./plural";
import { ScrollList, ScrollRow } from "./ScrollList";

interface Props {
  onChanged: () => void;
  closeModal?: () => void;
}

interface Finding {
  key: string;
  title: string;
  detail: string;
  action: string;
  run: () => Promise<string>;
  destructive?: boolean;
  /**
   * Exactly what the button will act on, one line each.
   *
   * Shown when it is pressed, not on the card: a count answers "is anything
   * wrong", and the names answer "do I want this to happen", which is a
   * different question asked at a different moment. Several findings used to
   * paste the list into `detail`, which made the card long enough to hide the
   * findings under it and still gave nothing to read before pressing.
   */
  items?: string[];
}

/**
 * Forget entries and empty the collections they were filed into.
 *
 * Forgetting only the record left the collection behind holding nothing, which is
 * exactly the "orphaned collections" this dialog is supposed to clear. A collection
 * is deleted only once it is empty, so one holding games added by hand survives.
 */
async function forgetAndUnfile(appIds: number[]): Promise<string> {
  const result = await forgetGames(appIds);
  const emptied = await unfileGames(result.games ?? []);
  return (
    `${result.removed.length} forgotten` +
    (emptied ? `, ${emptied} collection(s) tidied` : "") +
    "."
  );
}

function basename(path: string): string {
  return path.slice(path.lastIndexOf("/") + 1) || path;
}

const SECTION: React.CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: "4px",
  padding: "10px 0",
  borderBottom: "1px solid rgba(255,255,255,0.08)",
};

/**
 * Reports everything that has drifted out of sync and offers to fix each one.
 *
 * Called "orphaned entries" while it only found records with nothing behind
 * them. It also reports collections left holding nothing, which are not
 * entries and are not orphans, so both it and its button are named for the job
 * rather than for one of the findings.
 *
 * Five things can disagree: this plugin's registry, the launcher scripts, the
 * ROM files, Steam's own shortcuts, and Steam's collections. The backend can see the first three; whether
 * a shortcut still exists is only knowable here, so that check happens in the
 * frontend against the registry the backend returns.
 */
export function OrphanModal({ onChanged, closeModal }: Props) {
  const [report, setReport] = useState<AuditReport | null>(null);
  const [missingShortcuts, setMissingShortcuts] = useState<AuditReport["registry"]>([]);
  const [busy, setBusy] = useState("");
  const [emptyCollections, setEmptyCollections] = useState<string[]>([]);
  const [unfiled, setUnfiled] = useState<StaleCollection[]>([]);
  const [stale, setStale] = useState<StaleCollection[]>([]);
  const [gone, setGone] = useState<StaleCollection[]>([]);
  // Kept beside the two collection checks: the backend sends the names with the
  // targets, and a confirmation listing app ids would say nothing.
  const [titles, setTitles] = useState<Record<string, string>>({});
  const [done, setDone] = useState<string[]>([]);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      const fetched = await callWithRetry(auditLibrary);
      // Steam writes its shortcuts file a few seconds after a removal, so the
      // check run right after "Remove from Steam" listed the same game again.
      const result = {
        ...fetched,
        unknown_shortcuts: fetched.unknown_shortcuts.filter((item) =>
          shortcutExists(item.app_id)),
      };
      setReport(result);
      // A shortcut deleted directly in Steam leaves our registry entry behind.
      // Not a game moved from another device: its shortcut is here under
      // another id (`moved` below), and forgetting it would delete a game
      // that plays.
      const moving = new Set(
        result.unknown_shortcuts
          .filter((item) => item.kind === "moved" && item.entry_id)
          .map((item) => String(item.entry_id)),
      );
      setMissingShortcuts(
        result.registry.filter(
          (entry) => !shortcutExists(entry.app_id) && !moving.has(String(entry.app_id)),
        ),
      );
      // One ownership answer for every collection question below: a shelf this
      // plugin did not make is neither ours to delete nor ours to take games
      // out of.
      const owns = ownedCollectionMatcher(await collectionShape());
      // Shelves with nothing left on them. Not derivable from the registry --
      // an empty collection is one no registered game names any more.
      setEmptyCollections(findEmptyCollections(owns));
      // Games removed without being taken off their shelf: no shortcut on
      // any device, no record here. They keep a shelf from reading as empty.
      setGone(
        findGoneInCollections(
          owns,
          new Set(result.registry.map((entry) => String(entry.app_id))),
        ),
      );

      // Where each game belongs, against where Steam actually has it. Empty
      // when collections are switched off, so both checks below fall away with
      // the feature rather than reporting a library-wide fault.
      const { targets, titles: named } = await collectionTargets();
      setTitles(named ?? {});
      setUnfiled(findUnfiledGames(targets));
      setStale(findStaleCollections(targets, owns));
    } catch (loadError) {
      logError("audit failed", loadError);
      setError("Could not check the library.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const perform = useCallback(
    async (finding: Finding) => {
      setBusy(finding.key);
      setError("");
      try {
        const message = await finding.run();
        setDone((previous) => [...previous, finding.key]);
        toaster.toast({ title: finding.title, body: message });
        onChanged();
        await load();
      } catch (runError) {
        logError("fix failed", runError);
        setError("That could not be completed — see the plugin log.");
      } finally {
        setBusy("");
      }
    },
    [onChanged, load],
  );

  /**
   * Ask before acting, and say what will be acted on.
   *
   * Every one of these presses changes something outside the dialog -- a Steam
   * shortcut, a file, a collection -- and until this existed the button was the
   * whole interaction: press it and read a toast about what had already
   * happened. A count is not consent.
   */
  const confirm = useCallback(
    (finding: Finding) => {
      const items = finding.items ?? [];
      openModal(
        <ConfirmModal
          strTitle={finding.action + "?"}
          strOKButtonText={finding.action}
          bDestructiveWarning={finding.destructive}
          onOK={() => void perform(finding)}
          strDescription={
            <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
              <div>{finding.detail}</div>
              {items.length > 0 && (
                <ScrollList style={{ maxHeight: "34vh", gap: "2px" }}>
                  {items.map((item, index) => (
                    <ScrollRow key={`${item}-${index}`}>
                      <div style={{ overflowWrap: "anywhere", whiteSpace: "pre-wrap" }}>{item}</div>
                    </ScrollRow>
                  ))}
                </ScrollList>
              )}
            </div>
          }
        />,
      );
    },
    [perform],
  );


  const findings: Finding[] = [];

  for (const install of report?.previous_installs ?? []) {
    // Adopting a game whose shortcut is gone just manufactures a fresh orphan to
    // forget, which is how this dialog started going round in circles. Only the
    // frontend can see Steam, so the filter has to happen here.
    const adoptable = install.games.filter(
      (game) => game.rom_exists && shortcutExists(game.app_id),
    );
    const noShortcut = install.games.filter((game) => !shortcutExists(game.app_id)).length;
    const noRom = install.games.filter((game) => !game.rom_exists).length;

    if (adoptable.length > 0) {
      findings.push({
        key: `previous-${install.path}`,
        title: `Games from a previous install (${install.name})`,
        detail:
          `${adoptable.length} of ${install.games.length} game(s) added under the old name can be ` +
          `taken over. Their Steam shortcuts still work; adopting rebuilds each launcher here and ` +
          `repoints the shortcut at it.` +
          (noRom ? ` ${noRom} cannot be adopted because their ROM is missing.` : "") +
          (noShortcut ? ` ${noShortcut} no longer have a Steam shortcut.` : ""),
        items: adoptable.map((game) => game.title || String(game.app_id)),
        action: `Adopt ${adoptable.length}`,
        run: async () => {
        const result = await adoptPreviousInstall(install.path);
        if (!result.ok) throw new Error(result.error);

        const adopted = result.adopted ?? [];
        let repointed = 0;
        // Point each shortcut at its rebuilt launcher, or it keeps running the
        // old install's script.
        for (const game of adopted) {
          if (repointShortcut(game.app_id, game.exe)) repointed += 1;
        }

        // Filing into collections is a Steam-side operation, so the backend can
        // only say where each game belongs -- it cannot put it there.
        const byCollection = new Map<string, number[]>();
        for (const game of adopted) {
          if (!game.collection) continue;
          byCollection.set(game.collection, [
            ...(byCollection.get(game.collection) ?? []),
            game.app_id,
          ]);
        }
        let filed = 0;
        for (const [tag, appIds] of byCollection) {
          if (await addAppsToCollection(tag, appIds)) filed += appIds.length;
        }

          const skipped = result.skipped?.length ?? 0;
          return (
            `${repointed} adopted` +
            (filed ? `, ${filed} added to collections` : "") +
            (skipped ? `, ${skipped} skipped` : "") +
            "."
          );
        },
      });
    }

    // The other half of the choice. Without it the old registry stays on disk and
    // the same games are offered again after every adopt-then-forget cycle.
    findings.push({
      key: `discard-${install.path}`,
      title: `Forget the previous install (${install.name})`,
      detail:
        adoptable.length > 0
          ? `Stop offering these ${install.games.length} game(s). Their launcher scripts are kept, ` +
            `so any shortcut that still works keeps working — this only deletes the old record.`
          : `None of its ${install.games.length} game(s) can be taken over` +
            (noShortcut ? ` — Steam has no shortcut for ${noShortcut} of them` : "") +
            `. Deleting the old record stops it being offered every time. Launcher scripts are kept.`,
      items: install.games.map((game) => game.title || String(game.app_id)),
      action: "Discard the old record",
      destructive: true,
      run: async () => {
        const result = await discardPreviousInstall(install.path);
        if (!result.ok) throw new Error(result.error);
        return `${result.discarded ?? 0} old record(s) discarded.`;
      },
    });
  }

  if ((report?.broken.length ?? 0) > 0) {
    const broken = report!.broken;
    findings.push({
      key: "broken",
      title: "Games that can no longer launch",
      detail:
        `${plural(broken.length, "game")} ${broken.length === 1 ? "has" : "have"} lost their ROM or their launcher script. If another ` +
        `Deck or PC has them, Receive from another Deck or PC brings their files back instead. ` +
        `Removing takes the Steam shortcut and the record; the ROM, if it is still there, stays.`,
      items: broken.map(
        (entry) => `${entry.title || entry.app_id} — ${entry.reasons.join(" and ")}`,
      ),
      action: `Remove ${broken.length} from Steam`,
      destructive: true,
      run: async () => {
        for (const entry of broken) removeShortcut(entry.app_id);
        return forgetAndUnfile(broken.map((entry) => entry.app_id));
      },
    });
  }

  /*
   * An entry naming an appid that now belongs to somebody else's shortcut.
   *
   * Forgetting is the only safe repair, and the wording has to be careful: the
   * dangerous reading is "remove this game", which is exactly what must not
   * happen -- the Steam entry under that id is not this game and is not ours.
   * So the record goes and Steam is not touched at all.
   */
  const mispointed = report?.mispointed ?? [];
  if (mispointed.length > 0) {
    findings.push({
      key: "mispointed",
      title: "Entries pointing at somebody else's shortcut",
      detail:
        `${mispointed.length} tracked game(s) name a Steam entry that runs something else. Steam ` +
        `reuses the id of a deleted shortcut, so an id recorded here can end up belonging to a ` +
        `different game — and editing or removing one of these would have rewritten that game ` +
        `instead. Forgetting the record fixes it: no Steam entry is touched at all. The ROM ` +
        `stays where it is, so the game can be added again from the panel.`,
      // The two scripts, not the two titles. What differs is the record's
      // launcher against the shortcut's exe, and when both belong to the same
      // game the title line read "X -> X" and said nothing.
      items: mispointed.map(
        (entry) =>
          `${entry.title || entry.app_id}
` +
          `    record: ${basename(entry.launcher_path)}
` +
          `    Steam runs: ${basename(entry.runs)}` +
          (entry.runs_title && entry.runs_title !== entry.title
            ? ` (${entry.runs_title})`
            : ""),
      ),
      action: `Forget ${mispointed.length}`,
      run: async () => forgetAndUnfile(mispointed.map((entry) => entry.app_id)),
    });
  }

  if (missingShortcuts.length > 0) {
    findings.push({
      key: "missing-shortcuts",
      title: "Entries with no Steam shortcut",
      detail:
        `${missingShortcuts.length} game(s) are tracked here but Steam has no shortcut for them, ` +
        `which happens when a shortcut is deleted directly in Steam. Forgetting them removes the ` +
        `leftover record and its launcher script; no Steam entry is touched.`,
      items: missingShortcuts.map((entry) => entry.title || String(entry.app_id)),
      action: `Forget ${missingShortcuts.length}`,
      run: async () => forgetAndUnfile(missingShortcuts.map((entry) => entry.app_id)),
    });
  }

  /*
   * Shortcuts Steam has that the registry does not, read from shortcuts.vdf.
   *
   * Split by kind rather than offered as one pile: "cannot launch" and "plays
   * fine but is untracked" want different decisions, and a single button over
   * both would make deleting a working game the same press as sweeping up
   * wreckage.
   */
  const unknown = report?.unknown_shortcuts ?? [];
  const removeShortcuts = async (items: typeof unknown) => {
    let removed = 0;
    for (const item of items) {
      if (removeShortcut(item.app_id)) removed += 1;
    }
    return `${removed} of ${items.length} shortcut(s) removed from Steam.`;
  };

  // Games whose record names another device's Steam id, while this
  // machine's shortcut for the same launcher goes unclaimed. The record moves
  // to the shortcut; removing the shortcut, as for a duplicate, would leave
  // the game nothing that plays here.
  const moved = unknown.filter((item) => item.kind === "moved" && item.entry_id);
  if (moved.length > 0) {
    findings.push({
      key: "moved-games",
      title: "Games pointed at another device",
      detail:
        `${plural(moved.length, "game")} came from another Deck or PC and still ` +
        `${moved.length === 1 ? "carries" : "carry"} the Steam id they had there, so editing them or their artwork from here misses this ${device()}'s ` +
        `shortcut. Fixing points each record at the shortcut it has here. Nothing is removed.`,
      items: moved.map((item) => item.title || item.launcher),
      action: `Fix ${moved.length}`,
      run: async () => {
        let fixed = 0;
        for (const item of moved) {
          const result = await fullRestoreRekey(Number(item.entry_id), item.app_id);
          if (result.ok) fixed += 1;
        }
        return `${fixed} of ${plural(moved.length, "game")} now ${fixed === 1 ? "points" : "point"} at this ${device()}'s shortcut.`;
      },
    });
  }

  const dead = unknown.filter((item) => item.kind === "dead");
  if (dead.length > 0) {
    findings.push({
      key: "dead-shortcuts",
      title: "Shortcuts that cannot start",
      detail:
        `${dead.length} shortcut(s) in Steam were made by this plugin, but the launcher script ` +
        `each one runs is gone — so they do nothing when launched. A reset deletes the scripts ` +
        `and the records while leaving Steam's shortcuts behind, which is how these are left. ` +
        `Nothing else is touched: no ROM, no save, no emulator.`,
      items: dead.map((item) => item.title || item.launcher),
      action: `Remove ${dead.length}`,
      destructive: true,
      run: async () => removeShortcuts(dead),
    });
  }

  const duplicates = unknown.filter((item) => item.kind === "duplicate");
  if (duplicates.length > 0) {
    findings.push({
      key: "duplicate-shortcuts",
      title: "Duplicate shortcuts",
      detail:
        `${duplicates.length} shortcut(s) run the same launcher as a game already in your ` +
        `library, so each of these games appears twice in Steam. Removing these keeps the copy ` +
        `this plugin tracks — the game itself stays, along with its artwork and collections.`,
      items: duplicates.map((item) => item.title || item.launcher),
      action: `Remove ${duplicates.length}`,
      run: async () => removeShortcuts(duplicates),
    });
  }

  const orphans = unknown.filter((item) => item.kind === "orphan");
  if (orphans.length > 0) {
    findings.push({
      key: "orphan-shortcuts",
      title: "Shortcuts this plugin no longer tracks",
      detail:
        `${orphans.length} shortcut(s) still launch their game, but nothing here has a record of ` +
        `them — so editing and removing them from the plugin will not work. They are listed ` +
        `rather than swept up because they do still play. Removing one deletes the Steam entry ` +
        `only; its ROM and its launcher script stay where they are.`,
      items: orphans.map((item) => item.title || item.launcher),
      action: `Remove ${orphans.length}`,
      destructive: true,
      run: async () => removeShortcuts(orphans),
    });
  }

  // What removed games left: their updates and DLC (gigabytes, often), ROM
  // hacks and icons, under an app id no game has. Removing a game deletes
  // these; forgetting one, a reset, or an older version did not.
  if ((report?.leftovers?.length ?? 0) > 0) {
    const leftovers = report!.leftovers!;
    const bytes = leftovers.reduce((sum, item) => sum + item.bytes, 0);
    const named: Record<string, string> = {
      "updates-dlc": "updates and DLC",
      patches: "ROM hacks",
      icons: "icon",
    };
    findings.push({
      key: "leftovers",
      title: "Files left by removed games",
      detail:
        `${leftovers.length} item(s), ${humanSize(bytes)}, kept for games that are no longer ` +
        `on your list. Nothing uses them, and backups leave them out.`,
      // Each folder by what is in it; the icons as one line, as they are
      // many and say nothing apart.
      items: [
        ...leftovers
          .filter((item) => item.kind !== "icons")
          .map(
            (item) =>
              `${named[item.kind] ?? item.kind}: ${item.name || "a removed game"} — ` +
              humanSize(item.bytes),
          ),
        ...(() => {
          const icons = leftovers.filter((item) => item.kind === "icons");
          if (icons.length === 0) return [];
          const size = humanSize(icons.reduce((sum, item) => sum + item.bytes, 0));
          return [`${icons.length} icon(s) of removed games — ${size}`];
        })(),
      ],
      action: `Delete ${humanSize(bytes)}`,
      destructive: true,
      run: async () => {
        const result = await deleteLeftovers(leftovers.map((item) => item.path));
        return `${result.deleted} of ${leftovers.length} deleted, ${humanSize(result.bytes)} freed.`;
      },
    });
  }

  if ((report?.unused_roms.length ?? 0) > 0) {
    const unused = report!.unused_roms;
    const bytes = unused.reduce((sum, rom) => sum + rom.bytes, 0);
    findings.push({
      key: "unused-roms",
      title: "ROMs no game uses",
      detail:
        `${unused.length} file(s) filed under a system, totalling ${humanSize(bytes)}, ` +
        `that nothing in your library points at. Removing a game leaves its ROM by ` +
        `default, and a shortcut deleted in Steam itself never asks at all. Only the ` +
        `plugin's own roms folder is counted — anything you keep elsewhere is untouched.`,
      items: unused.map(
        (rom) => `${rom.system}/${rom.name} — ${humanSize(rom.bytes)}`,
      ),
      action: `Delete ${unused.length}`,
      destructive: true,
      run: async () => {
        let freed = 0;
        let failed = 0;
        for (const rom of unused) {
          const result = await deleteRom(rom.path);
          if (result.ok) freed += result.freed ?? 0;
          else failed += 1;
        }
        return (
          `${humanSize(freed)} freed` + (failed ? `, ${failed} could not be deleted.` : ".")
        );
      },
    });
  }

  /*
   * The two halves of "this game is on the wrong shelf", which used to be a
   * pair of buttons on the Collections tab that you pressed on suspicion.
   *
   * They are checks, not settings: nothing about them belongs next to the
   * naming format, and repairing a fault you have not been shown is the thing
   * this screen exists to replace. Kept as two findings rather than one because
   * they are genuinely independent -- a game can be missing from its collection
   * without being anywhere else, and the fix for one is additive while the fix
   * for the other removes.
   */
  if (unfiled.length > 0) {
    const count = unfiled.reduce((total, entry) => total + entry.appIds.length, 0);
    findings.push({
      key: "unfiled-games",
      title: "Games missing from their collection",
      detail:
        `${count} tracked game(s) are not on the shelf they belong to: ` +
        `${unfiled.map((entry) => entry.tag).join(", ")}. This happens when the collection ` +
        `was deleted in Steam, or when filing the game failed as it was added — the record ` +
        `says it is there, so nothing else notices.`,
      items: unfiled.flatMap((entry) =>
        entry.appIds.map((id) => `${titles[String(id)] || id} -> ${entry.tag}`),
      ),
      action: `File ${count}`,
      run: async () => {
        const filed = await fileUnfiledGames(unfiled);
        return `${filed} game(s) filed.`;
      },
    });
  }

  if (stale.length > 0) {
    const count = stale.reduce((total, entry) => total + entry.appIds.length, 0);
    findings.push({
      key: "stale-collections",
      title: "Games on a collection they have left",
      detail:
        `${stale.map((entry) => `${entry.tag} (${entry.appIds.length})`).join(", ")} — ` +
        `held here but belonging elsewhere now, usually after the naming was changed. ` +
        `They are removed from these collections only; any collection left empty is ` +
        `deleted. Only collections this plugin made are listed.`,
      items: stale.flatMap((entry) =>
        entry.appIds.map((id) => `${titles[String(id)] || id} <- ${entry.tag}`),
      ),
      action: `Remove ${count}`,
      destructive: true,
      run: async () => {
        const { pruned, deleted } = await pruneStaleCollections(stale);
        await forgetDeleted(deleted);
        return (
          `${pruned} entry(s) removed` +
          (deleted.length ? `, ${deleted.length} empty collection(s) deleted` : "") +
          "."
        );
      },
    });
  }

  if (gone.length > 0) {
    const count = gone.reduce((total, entry) => total + entry.appIds.length, 0);
    findings.push({
      key: "gone-in-collections",
      title: "Removed games still in collections",
      detail:
        `${gone.map((entry) => `${entry.tag} (${entry.appIds.length})`).join(", ")} — ` +
        `games whose shortcut is gone from every device but are still listed in ` +
        `these collections. A collection left with no games is deleted.`,
      items: gone.map((entry) => `${plural(entry.appIds.length, "removed game")} in ${entry.tag}`),
      action: `Take ${count} out`,
      run: async () => {
        const { pruned, deleted } = await pruneStaleCollections(gone);
        await forgetDeleted(deleted);
        return (
          `${pruned} taken out` +
          (deleted.length ? `, ${deleted.length} empty collection(s) deleted` : "") +
          "."
        );
      },
    });
  }

  if (emptyCollections.length > 0) {
    findings.push({
      key: "empty-collections",
      title: "Collections with nothing in them",
      detail:
        `${emptyCollections.join(", ")} — made by this plugin and now empty. ` +
        `A collection is deleted as its last game leaves, so these are left over ` +
        `from a shortcut deleted in Steam itself, or from before removal did that. ` +
        `Only collections matching the naming this plugin uses are listed, and only ` +
        `while they hold nothing.`,
      items: emptyCollections,
      action: `Delete ${emptyCollections.length}`,
      destructive: true,
      run: async () => {
        // Deleted and unclaimed together -- the backend's record of what this
        // plugin made is what decides ownership, so a name left in it after its
        // collection has gone would go on being claimed.
        const deleted = await deleteEmptied(emptyCollections);
        return `${deleted} collection(s) deleted.`;
      },
    });
  }

  if ((report?.strays.length ?? 0) > 0) {
    const strays = report!.strays;
    findings.push({
      key: "strays",
      title: "Launcher scripts with no game",
      detail: `${strays.length} script(s) in the launcher folder are not referenced by any tracked game.`,
      items: strays.map((path) => path.split("/").pop() || path),
      action: `Delete ${strays.length}`,
      destructive: true,
      run: async () => {
        const result = await deleteStrayLaunchers(strays);
        return `${result.deleted} deleted.`;
      },
    });
  }

  const pending = findings.filter((finding) => !done.includes(finding.key));

  return (
    <ModalRoot closeModal={closeModal} bAllowFullSize>
      <div style={{ fontSize: "20px", fontWeight: 600, marginBottom: "4px" }}>
        Library check
      </div>
      <div style={{ opacity: 0.7, fontSize: "13px", marginBottom: "8px" }}>
        Games, launcher scripts and Steam shortcuts that no longer line up.
      </div>

      {error && (
        <div style={{ color: "#e35d5d", fontSize: "13px", marginBottom: "8px" }}>{error}</div>
      )}

      {!report && (
        <div style={{ display: "flex", justifyContent: "center", padding: "24px" }}>
          <Spinner style={{ height: "32px" }} />
        </div>
      )}

      {report && pending.length === 0 && (
        <div style={{ padding: "14px 0", opacity: 0.8 }}>
          Everything's in place: every game has its ROM and its Steam shortcut.
        </div>
      )}

      {report && pending.length > 0 && (
        <ScrollList style={{ maxHeight: "50vh" }}>
          {pending.map((finding) => (
            <div key={finding.key} style={SECTION}>
              <div style={{ fontWeight: 500 }}>{finding.title}</div>
              <div style={{ fontSize: "12px", opacity: 0.7, whiteSpace: "pre-wrap" }}>
                {finding.detail}
              </div>
              <DialogButton
                onClick={() => confirm(finding)}
                disabled={Boolean(busy)}
                style={{ width: "auto", minWidth: "200px", marginTop: "6px" }}
              >
                {busy === finding.key ? "Working..." : finding.action}
              </DialogButton>
            </div>
          ))}
        </ScrollList>
      )}

      <Focusable style={{ display: "flex", gap: "8px", marginTop: "14px" }}>
        <DialogButton onClick={() => void load()} disabled={Boolean(busy)}>
          Re-check
        </DialogButton>
        <DialogButton onClick={() => closeModal?.()} disabled={Boolean(busy)}>
          Close
        </DialogButton>
      </Focusable>
    </ModalRoot>
  );
}
