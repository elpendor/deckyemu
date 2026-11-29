/**
 * The six edits the preload makes to Steam's own code, as pure functions of
 * a module's source, so each can be tested and checked without Steam.
 *
 * Every anchor is a string literal, a localization key or a prop name --
 * nothing minification renames. Any doubt refuses: a missing anchor or a
 * capture that fails leaves Steam's code exactly as it was, so the worst a
 * Steam update can do is take one of ours away. `npm run check:steam` runs
 * them against the Deck's current Steam (see scripts/check-steam-patches.sh).
 */

import { TAB_KEY } from "./bridge";

export interface Patch {
  name: string;
  /** Every one of these must appear in the module's source. */
  anchors: string[];
  /** The patched source, or a reason it could not be patched. */
  apply(src: string): string | { refused: string };
}

const CALL = "globalThis.__deckyemu";

/**
 * `body` (statements ending in a return) run where anything it throws -- a
 * capture that names the wrong thing after a Steam update -- is noted and
 * `fallback` stands in, so Steam's own list is never the one that breaks.
 */
function guarded(name: string, body: string, fallback: string): string {
  return `((()=>{try{${body}}catch(__dkeError){${CALL}?.fault?.(${JSON.stringify(name)},__dkeError)}})()??${fallback})`;
}

/**
 * The index of the bracket closing the one at `open`, skipping string and
 * template literals (and the code inside a template's `${}`), or -1.
 * Minified code has no comments, and a regex literal containing a bracket is
 * not something these few modules write.
 */
export function closingBracket(src: string, open: number): number {
  const pairs: Record<string, string> = { "[": "]", "(": ")", "{": "}" };
  const stack: string[] = [];
  for (let i = open; i < src.length; i++) {
    const c = src[i];
    if (c === '"' || c === "'") {
      for (i++; i < src.length && src[i] !== c; i++) if (src[i] === "\\") i++;
      continue;
    }
    if (c === "`") {
      i = templateEnd(src, i);
      if (i < 0) return -1;
      continue;
    }
    if (pairs[c]) stack.push(pairs[c]);
    else if (c === "]" || c === ")" || c === "}") {
      if (stack.pop() !== c) return -1;
      if (stack.length === 0) return i;
    }
  }
  return -1;
}

/** The index of the backtick closing the template opened at `open`. */
function templateEnd(src: string, open: number): number {
  for (let i = open + 1; i < src.length; i++) {
    if (src[i] === "\\") i++;
    else if (src[i] === "`") return i;
    else if (src[i] === "$" && src[i + 1] === "{") {
      i = closingBracket(src, i + 1);
      if (i < 0) return -1;
    }
  }
  return -1;
}

// Steam's build has been webpack, with double-quoted strings and
// module-qualified names ("X.BV.GamepadUI", "(0,a.b)("), and is now Vite, with
// backtick strings and bare names ("Z.GamepadUI", "Vo("). Every capture
// accepts both.
const Q = "[\"'`]";
const ID = "[\\w$]+";
const REF = "(?:[\\w$]+\\.)?[\\w$]+";

export const PATCHES: Patch[] = [
  {
    name: "quick access tab",
    anchors: ["QuickAccessMenuBrowserView", "#QuickAccess_Tab_Help_Title"],
    apply(src) {
      const help = src.indexOf("#QuickAccess_Tab_Help_Title");
      const end = src.indexOf("].filter(Boolean)", help);
      if (end < 0 || end - help > 2000) return { refused: "no end to the tab list" };
      const before = Math.max(0, help - 20000);
      const jsx = /tab:\(0,([\w$]+)\.jsx\)/.exec(src.slice(before, end));
      const focusable = new RegExp(`\\(0,${ID}\\.jsxs?\\)\\((${REF}),\\{id:${Q}QuickAccess-Menu${Q}`).exec(src);
      const react = /return ([\w$]+)\.useMemo\(\(\)=>\{let [\w$]+=\[/.exec(src.slice(before, end));
      const dom = /([\w$]+)\.createPortal\(/.exec(src);
      if (!jsx || !focusable || !react || !dom) return { refused: "a capture is missing" };
      const add = `,...${guarded(
        "quick access tab",
        `return ${CALL}?.qamTabs(${jsx[1]},${focusable[1]},${react[1]},${dom[1]})`,
        "[]",
      )}`;
      return src.slice(0, end) + add + src.slice(end);
    },
  },
  {
    // Steam's tab panel swallows Up at its top edge, so the title above it is
    // unreachable by pad. Let Up through for our tab only, to reach the cog.
    name: "title focus",
    anchors: ["quickaccess_content_", "onMoveUp:"],
    apply(src) {
      const tab = new RegExp(`id:${Q}quickaccess_content_${Q}\\+(${ID})\\.key`).exec(src);
      if (!tab) return { refused: "no tab panel" };
      const up = new RegExp(`onMoveUp:(${ID})\\?void 0:(${REF}),`).exec(src.slice(tab.index, tab.index + 1500));
      if (!up) return { refused: "no panel move handler" };
      const at = tab.index + up.index;
      return (
        src.slice(0, at) +
        `onMoveUp:${up[1]}||${tab[1]}.key===${TAB_KEY}?void 0:${up[2]},` +
        src.slice(at + up[0].length)
      );
    },
  },
  {
    name: "route",
    anchors: ["GamepadUI.Oobe.Root()", "GamepadUI.Login()"],
    apply(src) {
      const list = new RegExp(
        `\\{children:\\[\\(0,(${ID})\\.jsx\\)\\((${REF}),\\{path:(?:${ID}\\.)+GamepadUI\\.Oobe\\.Root\\(\\),`,
      ).exec(src);
      if (!list) return { refused: "no route list" };
      const at = list.index + "{children:[".length;
      if (src.indexOf(list[0], list.index + 1) >= 0) return { refused: "route list is not unique" };
      return src.slice(0, at) + `...${guarded("route", `return ${CALL}?.routes(${list[1]},${list[2]})`, "[]")},` + src.slice(at);
    },
  },
  {
    // One "DeckyEmu" row in the in-game menu, opening our page in the pane
    // beside it the way Notes opens. Steam's own navigate helper is called
    // alongside its others, so the row behaves like theirs.
    name: "overlay menu",
    anchors: ["#AppOverlay_Resume", "#AppOverlay_ExitGame", "GamepadUI.AppOverlay.Notes("],
    apply(src) {
      const head = new RegExp(
        `function ${ID}\\((${ID}),(${ID})\\)\\{(?:const|let|var) ${ID}=\\1\\?\\.IsVRGamepadUIOverlayWindow\\(\\),(${ID})=\\2\\?\\.appid\\?\\?0`,
      ).exec(src);
      if (!head) return { refused: "no menu builder" };
      const nav = new RegExp(`=(${ID})\\((${ID}),((?:${ID}\\.)+)GamepadUI\\.AppOverlay\\.Notes\\((${ID})\\)\\)`).exec(
        src.slice(head.index, head.index + 3000),
      );
      if (!nav || nav[2] !== head[1] || nav[4] !== head[3]) return { refused: "no navigate helper" };
      const resume = new RegExp(`strKey:${Q}resume${Q}`).exec(src.slice(head.index, head.index + 6000));
      const at = resume ? src.lastIndexOf("return[", head.index + resume.index) : -1;
      if (!resume || at < head.index) return { refused: "no menu list" };
      const open = at + "return".length;
      const close = closingBracket(src, open);
      const tail = ".filter(Boolean)";
      if (close < 0 || src.slice(close + 1, close + 1 + tail.length) !== tail) return { refused: "the list does not close" };
      const list = src.slice(open, close + 1 + tail.length);
      if (!new RegExp(`strKey:${Q}exit${Q}`).test(list)) return { refused: "Exit is not in the list" };
      // Where the menu is now, which Steam already read for its own rows'
      // highlight: the statement just before the list.
      const here = new RegExp(`(${ID})=(?:\\(0,${ID}\\.${ID}\\)|${ID})\\(${ID}\\)\\?\\.pathname;$`).exec(
        src.slice(at - 120, at),
      );
      if (!here) return { refused: "no current path" };
      const hook =
        `const __dkePath=${nav[3]}GamepadUI.AppOverlay.Root(${head[3]})+"/deckyemu",` +
        `__dkeOpen=${nav[1]}(${head[1]},__dkePath);`;
      const call = `return ${CALL}?.overlayMenu(${head[2]},${list},__dkeOpen,!!${here[1]}?.startsWith(__dkePath))`;
      return src.slice(0, at) + "return" + guarded("overlay menu", hook + call, list) + src.slice(close + 1 + tail.length);
    },
  },
  {
    // Our page in the pane beside the in-game menu: a copy of Steam's Notes
    // page, routed to us and showing ours, so it takes focus and scrolls the
    // same.
    name: "overlay page",
    anchors: ["GamepadUI.AppOverlay.Notes(", "fnCanTakeFocus:"],
    apply(src) {
      const fn = new RegExp(`function (${ID})\\((${ID})\\)\\{(?:const|let|var)\\{app:(${ID})\\}=\\2,`, "g");
      let notes: RegExpExecArray | null = null;
      for (let m = fn.exec(src); m; m = fn.exec(src)) {
        const body = src.slice(m.index, m.index + 700);
        if (body.includes(`GamepadUI.AppOverlay.Notes(${m[3]}.appid)`) && body.includes("fnCanTakeFocus:")) {
          notes = m;
          break;
        }
      }
      if (!notes) return { refused: "no Notes page to copy" };
      const [, name, param, app] = notes;
      const open = notes.index + `function ${name}(${param})`.length;
      const close = closingBracket(src, open);
      if (close < 0) return { refused: "the Notes page does not close" };
      let page = src.slice(notes.index, close + 1).replace(`function ${name}(`, "function __dkeOverlayPage(");
      const route = `GamepadUI.AppOverlay.Notes(${app}.appid)`;
      if (page.split(route).length !== 2) return { refused: "the Notes route is not used once" };
      page = page.replace(route, `GamepadUI.AppOverlay.Root(${app}.appid)+"/deckyemu"`);
      const focus = page.indexOf("fnCanTakeFocus:");
      const props = page.lastIndexOf("{className:", focus);
      const children = page.indexOf(",children:", focus);
      const propsEnd = props < 0 ? -1 : closingBracket(page, props);
      if (props < 0 || children < 0 || propsEnd < children) return { refused: "no panel to fill" };
      page = page.slice(0, children) + `,children:${CALL}?.overlayPage(${app})??null` + page.slice(propsEnd);
      const jsx = /\(0,([\w$]+)\.jsx\)/.exec(page);
      if (!jsx) return { refused: "no jsx in the Notes page" };
      const use = `(0,${jsx[1]}.jsx)(${name},{app:`;
      const first = src.indexOf(use);
      if (first < 0 || src.indexOf(use, first + 1) >= 0) return { refused: "Notes is not listed once" };
      const appVar = /^\(0,[\w$]+\.jsx\)\([\w$]+,\{app:([\w$]+)\}\)/.exec(src.slice(first));
      if (!appVar) return { refused: "no app beside Notes" };
      const listed = `,(0,${jsx[1]}.jsx)(__dkeOverlayPage,{app:${appVar[1]}})`;
      // Two insertions; the later one first, so the earlier offset holds.
      const edits = [[first + appVar[0].length, listed], [notes.index, page]] as [number, string][];
      edits.sort((a, b) => b[0] - a[0]);
      return edits.reduce((out, [at, text]) => out.slice(0, at) + text + out.slice(at), src);
    },
  },
  {
    name: "game menu",
    anchors: ["#GameAction_GameProperties", "this.GetTargetApps()"],
    apply(src) {
      const menu = new RegExp(
        `render\\(\\)\\{(?:const|let|var) (${ID})=this\\.GetTargetApps\\(\\)[\\s\\S]*?return\\(0,(${ID})\\.jsxs\\)\\((${REF}),\\{label:[\\s\\S]*?children:\\[`,
      ).exec(src);
      if (!menu || menu[0].length > 2000) return { refused: "no menu render" };
      // The whole children array is handed over, so our items can go where they
      // belong -- above Properties, Steam's last entry -- rather than first.
      const open = menu.index + menu[0].length - 1;
      const close = closingBracket(src, open);
      if (close < 0) return { refused: "the menu's children do not close" };
      const items = src.slice(open, close + 1);
      if (!items.includes("#GameAction_GameProperties")) return { refused: "Properties is not in the menu" };
      // Steam's menu parts: their module under webpack; under Vite, which has
      // none, the components this menu itself renders.
      let parts = menu[3].split(".")[0];
      if (!menu[3].includes(".")) {
        const used = new Set([menu[3]]);
        const call = new RegExp(`\\(0,${menu[2]}\\.jsxs?\\)\\((${ID})[,)]`, "g");
        for (let m = call.exec(items); m; m = call.exec(items)) used.add(m[1]);
        parts = `{${[...used].join(",")}}`;
      }
      return (
        src.slice(0, open) +
        guarded("game menu", `return ${CALL}?.gameMenu(${menu[1]},${menu[2]},${parts},${items})`, items) +
        src.slice(close + 1)
      );
    },
  },
];

/** Whether `patch` has found its place, per `status` (see applyPatches). */
export function isPatched(status: Record<string, string>, patch: Patch): boolean {
  return status[patch.name]?.startsWith("patched") ?? false;
}

/**
 * `src` with every patch whose anchors it has applied, each noted in `status`
 * by name: "patched <where>", or "refused: <why>" until some other module
 * takes it. Anchors can match a module that isn't the one, so a refusal never
 * stops the search.
 */
export function applyPatches(
  src: string,
  where: string,
  status: Record<string, string>,
  note: (message: string) => void = () => undefined,
): string {
  for (const patch of PATCHES) {
    if (isPatched(status, patch) || !patch.anchors.every((anchor) => src.includes(anchor))) continue;
    const out = patch.apply(src);
    if (typeof out !== "string") {
      status[patch.name] = `refused: ${out.refused}`;
      note(`${patch.name}: ${out.refused}`);
      continue;
    }
    src = out;
    status[patch.name] = `patched ${where}`;
    note(`${patch.name}: patched ${where}`);
  }
  return src;
}
