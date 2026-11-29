/**
 * What the preload leaves on `window.__deckyemu` for the main bundle.
 *
 * Types, and the one shared constant. The preload and the bundle are built
 * separately and meet at runtime, so this file is the whole of the contract
 * between them.
 */

/** The key our Quick Access tab is listed under. Steam's own run 0-8. */
export const TAB_KEY = 4242;

export interface Store<T> {
  get(): T | undefined;
  set(value: T): void;
  subscribe(listener: () => void): () => void;
}

/** Steam's jsx runtime: `jsx(type, props, key)` and `jsxs`, and `Fragment`. */
export interface JsxRuntime {
  jsx(type: unknown, props: Record<string, unknown>, key?: string): unknown;
  jsxs(type: unknown, props: Record<string, unknown>, key?: string): unknown;
  Fragment: unknown;
}

/** Steam's context menu components, as the game menu's module imports them. */
export type MenuModule = Record<string, unknown>;

/** The running game, as Steam's in-game menu has it. */
export interface OverlayApp {
  appid: number;
  display_name?: string;
  BIsShortcut?: () => boolean;
}

/** One row of Steam's in-game menu, as its own builder returns them. */
export interface OverlayItem {
  strKey: string;
  strLabel: string;
  bDisabled: boolean;
  bActive?: boolean;
  fnAction: () => void;
}

/**
 * Bumped whenever this preload changes what it patches or offers. Steam runs
 * the preload only when it starts, so a bundle newer than the preload it finds
 * compares this to know a Steam restart is needed. See src/preloadCheck.ts.
 */
export const PRELOAD_REVISION = 3;

export interface Bridge {
  status: {
    version: string;
    /** PRELOAD_REVISION of the preload Steam is running; absent before 2. */
    revision?: number;
    /** The preload arrived after Steam's chunks had started loading. */
    late: boolean;
    /** Steam's UI is Vite's ES modules rather than webpack's chunks. */
    vite?: boolean;
    /**
     * Per patch: "waiting", "patched <module>", "refused: <why>", or, once it
     * threw in Steam's code, "faulted: <error>".
     */
    patches: Record<string, string>;
    /** Steam has called our tab placeholder: the Quick Access patch is live. */
    rendered: boolean;
    /** Set by the bundle when it could not start; the tab shows it. */
    failed?: string;
    /** Set by the bundle once it has registered everything. */
    started?: string;
  };
  /** Steam's own React pieces, captured from the Quick Access module. */
  steam: {
    jsx?: JsxRuntime;
    Focusable?: unknown;
    React?: unknown;
    ReactDOM?: unknown;
    Route?: unknown;
  };
  qam: Store<{ icon: unknown; title: unknown; content: unknown }>;
  pages: Store<() => unknown>;
  menu: Store<(apps: { appid: number }[], jsx: JsxRuntime, menus: MenuModule) => unknown[]>;
  qamTabs(jsx: JsxRuntime, Focusable: unknown, React: unknown, ReactDOM: unknown): unknown[];
  routes(jsx: JsxRuntime, Route: unknown): unknown[];
  gameMenu(apps: { appid: number }[], jsx: JsxRuntime, menus: MenuModule, children: unknown[]): unknown[];
  /** Our rows for Steam's in-game menu, built from the running app. */
  overlay: Store<(app: OverlayApp, open: () => void, list: OverlayItem[], active: boolean) => OverlayItem[]>;
  overlayMenu(app: unknown, list: unknown[], open: () => void, active: boolean): unknown[];
  /** What our page beside the in-game menu shows. */
  overlayPages: Store<(app: OverlayApp) => unknown>;
  overlayPage(app: unknown): unknown;
  /** A patched place threw; Steam's own list was kept. */
  fault?(patch: string, error: unknown): void;
  /** Set by the service, before it evaluates the bundle. */
  service?: { version: string };
  /** Set by the bundle: undoes what it registered, before a newer one loads. */
  unload?: () => void;
}
