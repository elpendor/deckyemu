/**
 * The script Steam's UI runs before any of its own code.
 *
 * The service registers this on the SharedJSContext page, so it runs at the
 * start of every document that page loads, and evaluates it once more in the
 * document already loading when the service attached. It applies the edits
 * in patches.ts to Steam's code before Steam first runs it:
 *
 *  - the Quick Access menu gets a tab, at the end of Steam's own tab list;
 *  - the Game Mode router gets a `/deckyemu` route, at the start of its list;
 *  - the game context menu gets our items, ahead of Properties;
 *  - the in-game menu gets a DeckyEmu row, and the pane beside it our page.
 *
 * How depends on Steam's build. Webpack (stable): each module factory is
 * rewritten as its chunk is pushed. Vite (beta): see vite.ts.
 *
 * Each insertion is a permanent placeholder that renders whatever the main
 * bundle registers on `window.__deckyemu` later, because Steam builds these
 * lists once, before the bundle can load.
 */

import { PRELOAD_REVISION, TAB_KEY, type Bridge, type OverlayApp, type OverlayItem, type Store } from "./bridge";
import { PATCHES, applyPatches, isPatched, type Patch } from "./patches";
import { isVite, patchedChunks } from "./vite";

declare const __DECKYEMU_VERSION__: string;

type Factory = (...args: unknown[]) => unknown;
type Chunk = [unknown, Record<string, Factory>, ...unknown[]];

function store<T>(): Store<T> {
  let value: T | undefined;
  const listeners = new Set<() => void>();
  return {
    get: () => value,
    set(next) {
      value = next;
      listeners.forEach((listener) => {
        try {
          listener();
        } catch (error) {
          console.error("[deckyemu] listener failed", error);
        }
      });
    },
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}

(() => {
  const w = window as unknown as { __deckyemu?: Bridge; webpackChunksteamui?: Chunk[] };
  // Registered on every page target, and possibly evaluated twice in this one.
  if (location.host !== "steamloopback.host" || w.__deckyemu) return;

  const status: Bridge["status"] = {
    version: __DECKYEMU_VERSION__,
    revision: PRELOAD_REVISION,
    late: !!w.webpackChunksteamui,
    patches: Object.fromEntries(PATCHES.map((p) => [p.name, "waiting"])),
    rendered: false,
  };
  const note = (message: string) => console.log("[deckyemu] " + message);

  const qam = store<NonNullable<ReturnType<Bridge["qam"]["get"]>>>();
  const pages = store<NonNullable<ReturnType<Bridge["pages"]["get"]>>>();
  const menu = store<NonNullable<ReturnType<Bridge["menu"]["get"]>>>();
  const overlay = store<NonNullable<ReturnType<Bridge["overlay"]["get"]>>>();
  const overlayPages = store<NonNullable<ReturnType<Bridge["overlayPages"]["get"]>>>();

  // Built once, from the React that renders them: hooks have to come from
  // Steam's own copy or they throw.
  let parts: null | {
    TabIcon: () => unknown;
    TabTitle: () => unknown;
    TabPanel: () => unknown;
  } = null;

  function useStore<T>(React: any, which: Store<T>): T | undefined {
    const [, bump] = React.useState(0);
    React.useEffect(() => which.subscribe(() => bump((n: number) => n + 1)), [which]);
    return which.get();
  }

  function makeParts(jsx: any, React: any) {
    const fallback = (text: string) =>
      jsx.jsx("div", { style: { padding: "16px", lineHeight: "1.4" }, children: text });
    return {
      TabIcon() {
        const registered = useStore(React, qam);
        return registered?.icon ?? jsx.jsx("div", { style: { fontWeight: "bold" }, children: "DE" });
      },
      TabTitle() {
        const registered = useStore(React, qam);
        return registered?.title ?? jsx.jsx("div", { children: "DeckyEmu" });
      },
      TabPanel() {
        const registered = useStore(React, qam);
        if (registered) return registered.content;
        return fallback(
          w.__deckyemu?.status.failed
            ? `DeckyEmu could not start: ${w.__deckyemu.status.failed}. Open DeckyEmu from your library to repair or update it.`
            : "DeckyEmu is starting...",
        );
      },
    };
  }

  // No hooks here, so it needs no React: by the time anybody navigates to one
  // of our pages the bundle has registered it, and if it has not there is
  // nothing to wait for.
  let routeJsx: any = null;
  function PageHost() {
    const page = pages.get();
    if (page) return routeJsx.jsx(page, {});
    return routeJsx.jsx("div", {
      style: { padding: "48px" },
      children: w.__deckyemu?.status.failed
        ? `DeckyEmu could not start: ${w.__deckyemu.status.failed}`
        : "DeckyEmu is starting...",
    });
  }

  const bridge: Bridge = {
    status,
    steam: {},
    qam,
    pages,
    menu,
    qamTabs(jsx, Focusable, React, ReactDOM) {
      status.rendered = true;
      bridge.steam = { ...bridge.steam, jsx, Focusable, React, ReactDOM };
      // The bundle is built with these three as globals: one React, Steam's.
      Object.assign(window, { DECKYEMU_REACT: React, DECKYEMU_JSX: jsx, DECKYEMU_REACTDOM: ReactDOM });
      parts ??= makeParts(jsx, React);
      return [
        {
          key: TAB_KEY,
          tab: jsx.jsx(parts.TabIcon, {}),
          title: jsx.jsx(parts.TabTitle, {}),
          strTitle: "DeckyEmu",
          panel: jsx.jsx(parts.TabPanel, {}),
          vrPopupSize: "fit-content",
          vrLocation: "quick-access-menu",
        },
      ];
    },
    routes(jsx, Route) {
      bridge.steam.Route = Route;
      routeJsx = jsx;
      return [jsx.jsx(Route, { path: "/deckyemu", children: jsx.jsx(PageHost, {}) }, "deckyemu")];
    },
    overlay,
    overlayMenu(app, list, open, active) {
      const build = overlay.get();
      if (!build || !Array.isArray(list)) return list;
      try {
        const ours = build(app as OverlayApp, open, list as OverlayItem[], Boolean(active)) ?? [];
        if (!ours.length) return list;
        const exit = (list as Partial<OverlayItem>[]).findIndex((item) => item?.strKey === "exit");
        return exit < 0 ? [...list, ...ours] : [...list.slice(0, exit), ...ours, ...list.slice(exit)];
      } catch (error) {
        console.error("[deckyemu] the in-game menu builder failed", error);
        return list;
      }
    },
    fault(patch, error) {
      console.error(`[deckyemu] ${patch} failed in Steam's code`, error);
      status.patches[patch] = `faulted: ${String(error)}`;
    },
    overlayPages,
    overlayPage(app) {
      const page = overlayPages.get();
      if (!page) return null;
      try {
        return page(app as OverlayApp);
      } catch (error) {
        console.error("[deckyemu] the in-game page failed", error);
        return null;
      }
    },
    gameMenu(apps, jsx, Menus, children) {
      const build = menu.get();
      if (!build || !Array.isArray(children)) return children;
      try {
        const ours = build(apps, jsx, Menus) ?? [];
        if (!ours.length) return children;
        // Steam's last entry is the Properties group; ours go just above it.
        return [...children.slice(0, -1), ...ours, ...children.slice(-1)];
      } catch (error) {
        console.error("[deckyemu] the game menu builder failed", error);
        return children;
      }
    },
  };
  w.__deckyemu = bridge;

  const done = (patch: Patch) => isPatched(status.patches, patch);
  const patchSource = (src: string, where: string) => applyPatches(src, where, status.patches, note);

  function patchChunk(chunk: Chunk) {
    const modules = chunk?.[1];
    if (!modules || typeof modules !== "object") return;
    for (const id of Object.keys(modules)) {
      if (PATCHES.every(done)) return;
      const src = Function.prototype.toString.call(modules[id]);
      const before = { ...status.patches };
      const out = patchSource(src, id);
      if (out === src) continue;
      try {
        const factory = (0, eval)("(" + out + ")");
        if (typeof factory !== "function") throw new Error("not a function");
        modules[id] = factory;
      } catch (error) {
        for (const patch of PATCHES) {
          if (status.patches[patch.name] !== before[patch.name]) status.patches[patch.name] = `refused: ${String(error)}`;
        }
        note(`module ${id}: patched source rejected: ${String(error)}`);
      }
    }
  }

  /** Vite: see vite.ts. False when Steam is webpack's, for the code below. */
  function viteChunks(): boolean {
    const read = (path: string) => {
      const request = new XMLHttpRequest();
      request.open("GET", path, false);
      request.send();
      return request.status === 200 ? request.responseText : null;
    };
    let library: string | null = null;
    try {
      library = read("/library.js");
    } catch (error) {
      note(`could not read library.js: ${String(error)}`);
    }
    if (!library || !isVite(library)) return false;
    status.vite = true;
    if (document.querySelector("script[type=module]")) {
      // Steam's modules are already loading; only a reload can patch them,
      // which the service does.
      status.late = true;
      return true;
    }
    const copies = patchedChunks(library, location.origin + "/", read, patchSource, () => PATCHES.every(done));
    const imports = Object.fromEntries(
      Object.entries(copies).map(([url, copy]) => [url, URL.createObjectURL(new Blob([copy], { type: "text/javascript" }))]),
    );
    if (!Object.keys(imports).length) return true;
    // The map must be in before the first module or modulepreload. Steam's
    // head opens with an inline script, which runs the observer first.
    const add = () => {
      if (!document.head) return;
      watch.disconnect();
      const map = document.createElement("script");
      map.type = "importmap";
      map.textContent = JSON.stringify({ imports });
      document.head.prepend(map);
    };
    const watch = new MutationObserver(add);
    watch.observe(document, { childList: true, subtree: true });
    return true;
  }

  try {
    if (viteChunks()) return;
  } catch (error) {
    note(`could not patch Steam's modules: ${String(error)}`);
    return;
  }

  // Webpack replaces push once its runtime loads, keeping the old one to call
  // through to. Each wrapper captures the push current when it was read, so
  // that chain never loops back into itself.
  const chunks: Chunk[] = w.webpackChunksteamui || [];
  let push: (...items: Chunk[]) => number = chunks.push;
  Object.defineProperty(chunks, "push", {
    configurable: true,
    get: () => {
      const inner = push;
      return (...items: Chunk[]) => {
        items.forEach(patchChunk);
        return inner.apply(chunks, items);
      };
    },
    set: (fn) => {
      push = fn;
    },
  });
  // Arriving late: chunks already pushed may not have been run yet. If the
  // runtime has already copied a factory, swap its copy too; that only helps if
  // Steam has not required the module, which `rendered` will show.
  chunks.forEach(patchChunk);
  if (status.late && push !== Array.prototype.push) {
    let require: { m?: Record<string, Factory> } | undefined;
    push.call(chunks, [[Symbol("deckyemu")], {}, (r: typeof require) => (require = r)] as unknown as Chunk);
    for (const chunk of chunks) {
      for (const [id, factory] of Object.entries(chunk?.[1] ?? {})) {
        if (require?.m && Object.values(status.patches).includes(`patched ${id}`)) require.m[id] = factory;
      }
    }
  }
  w.webpackChunksteamui = chunks;
})();
