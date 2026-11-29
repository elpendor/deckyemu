import { afterEach, describe, expect, it } from "vitest";

import { PATCHES } from "./patches";

/*
 * The two patches that put DeckyEmu into Steam's in-game menu, run against a
 * module written here in the shape of Steam's: the menu builder that returns
 * `[...].filter(Boolean)`, the Notes page every overlay page copies, and
 * the list of pages beside the menu. Once as webpack built Steam (stable) and
 * once as Vite does (beta). The names are minified-looking on purpose: the
 * patches must capture them, never assume them.
 */
const WEBPACK = `(n)=>{
let currentPath="";
const calls=[];
const le={BV:{GamepadUI:{AppOverlay:{Root:a=>"/overlay/"+a,Notes:a=>"/overlay/"+a+"/notes"}}}};
const ct=(De,path)=>()=>calls.push(path);
const pt=()=>({});
const xe={RD:()=>({pathname:currentPath}),OU:path=>currentPath===path};
const v={we:s=>s};
const a={useRef:()=>({}),useCallback:f=>f};
const Tt=()=>{};
const e={jsx:(type,props)=>({type,props}),jsxs:(type,props)=>({type,props})};
const T={Z:"Panel"};
const O={A:(...c)=>c.filter(Boolean).join(" ")};
const k=()=>({ActiveContent:"active",AppColumnContent:"column"});
const Et="Pages",ft="Other";
function it(De,He){const Rt=De?.IsVRGamepadUIOverlayWindow(),Ot=He?.appid??0,fe=()=>0,Ie=ct(De,le.BV.GamepadUI.AppOverlay.Notes(Ot));const Ae=pt(De),jt=(0,xe.RD)(Ae)?.pathname;return[!Rt&&{strKey:"resume",strLabel:(0,v.we)("#AppOverlay_Resume"),fnAction:fe},{strKey:"notes",strLabel:"Notes",fnAction:Ie},{strKey:"exit",strLabel:(0,v.we)("#AppOverlay_ExitGame"),fnAction:fe}].filter(Boolean)}
function de(De){const{app:He}=De,Rt=a.useRef(void 0),Ot=(0,xe.OU)(le.BV.GamepadUI.AppOverlay.Notes(He.appid)),fe=a.useCallback(()=>Ot,[Ot]);Tt(Ot,Rt);const pe=1;return Ot?(0,e.jsx)(T.Z,{className:(0,O.A)(Ot&&k().ActiveContent,k().AppColumnContent),navRef:Rt,fnCanTakeFocus:fe,children:"notes"}):null}
function Ue(De){const{app:He}=De;return (0,e.jsxs)(Et,{onCancel:0,children:[(0,e.jsx)(de,{app:He}),(0,e.jsx)(ft,{app:He})]})}
n.it=it;n.Ue=Ue;n.calls=calls;n.go=p=>{currentPath=p};
}`;

const VITE = `(n)=>{
let currentPath=\`\`;
const calls=[];
const Z={GamepadUI:{AppOverlay:{Root:a=>\`/overlay/\`+a,Notes:a=>\`/overlay/\`+a+\`/notes\`}}};
const k$=(e,path)=>()=>calls.push(path);
const Zii=()=>({});
const Uue=()=>({pathname:currentPath});
const Vo=path=>currentPath===path;
const A=s=>s;
const q={useRef:()=>({}),useCallback:f=>f};
const A$=()=>{};
const Y={jsx:(type,props)=>({type,props}),jsxs:(type,props)=>({type,props})};
const B=\`Panel\`;
const U=(...c)=>c.filter(Boolean).join(\` \`);
const O$=\`column\`;
const Et=\`Pages\`,ft=\`Other\`;
function Kii(e,t){let n=e?.IsVRGamepadUIOverlayWindow(),r=t?.appid??0,a=()=>0,l=k$(e,Z.GamepadUI.AppOverlay.Notes(r));let y=Zii(e),b=Uue(y)?.pathname;return[!n&&{strKey:\`resume\`,strLabel:A(\`#AppOverlay_Resume\`),fnAction:a},{strKey:\`notes\`,strLabel:\`Notes\`,fnAction:l},{strKey:\`exit\`,strLabel:A(\`#AppOverlay_ExitGame\`),fnAction:a}].filter(Boolean)}
function aai(e){let{app:t}=e,n=q.useRef(void 0),r=Vo(Z.GamepadUI.AppOverlay.Notes(t.appid)),i=q.useCallback(()=>r,[r]);A$(r,n);return r?(0,Y.jsx)(B,{className:U(r&&\`rtqzV-\${t.appid}\`,O$),navRef:n,fnCanTakeFocus:i,children:\`notes\`}):null}
function Ue(e){let{app:t}=e;return (0,Y.jsxs)(Et,{onCancel:0,children:[(0,Y.jsx)(aai,{app:t}),(0,Y.jsx)(ft,{app:t})]})}
n.it=Kii;n.Ue=Ue;n.calls=calls;n.go=p=>{currentPath=p};
}`;

type Item = { strKey: string; fnAction: () => void; bActive?: boolean };
type Element = { type: unknown; props: { children?: unknown } };
type Steam = {
  it(window: unknown, app: unknown): Item[];
  Ue(props: { app: unknown }): Element;
  calls: string[];
  go(path: string): void;
};

afterEach(() => {
  delete (globalThis as { __deckyemu?: unknown }).__deckyemu;
});

function patched(src: string): string {
  let out = src;
  for (const name of ["overlay menu", "overlay page"]) {
    const patch = PATCHES.find((p) => p.name === name)!;
    expect(patch.anchors.every((anchor) => out.includes(anchor))).toBe(true);
    const result = patch.apply(out);
    if (typeof result !== "string") throw new Error(`${name}: ${result.refused}`);
    out = result;
  }
  return out;
}

function load(src: string): Steam {
  const steam = {} as Steam;
  (0, eval)(`(${src})`)(steam);
  return steam;
}

const game = { appid: 7 };
const overlayWindow = { IsVRGamepadUIOverlayWindow: () => false };

describe.each([
  ["webpack", WEBPACK, "fnCanTakeFocus:fe"],
  ["Vite", VITE, "fnCanTakeFocus:i"],
])("in Steam built by %s", (_build, STEAM, focusProp) => {
  describe("the in-game menu row", () => {
    it("is offered to the bundle just above Exit, with a way to open our page", () => {
      const steam = load(patched(STEAM));
      let opened: () => void = () => {};
      (globalThis as { __deckyemu?: unknown }).__deckyemu = {
        overlayMenu: (_app: unknown, list: Item[], open: () => void, active: boolean) => {
          opened = open;
          const ours = { strKey: "deckyemu", fnAction: open, bActive: active };
          return [...list.slice(0, -1), ours, ...list.slice(-1)];
        },
      };

      const rows = steam.it(overlayWindow, game);
      expect(rows.map((row) => row.strKey)).toEqual(["resume", "notes", "deckyemu", "exit"]);
      expect(rows[2].bActive).toBe(false);

      opened();
      expect(steam.calls).toEqual(["/overlay/7/deckyemu"]);
      steam.go("/overlay/7/deckyemu");
      expect(steam.it(overlayWindow, game)[2].bActive).toBe(true);
    });

    it("leaves Steam's list alone when no bundle is there to add to it", () => {
      const steam = load(patched(STEAM));
      expect(steam.it(overlayWindow, game).map((row) => row.strKey)).toEqual(["resume", "notes", "exit"]);
    });

    it("is refused, leaving the module as it was, when Exit is not where it was", () => {
      const menu = PATCHES.find((p) => p.name === "overlay menu")!;
      const moved = STEAM.replace(/strKey:(["`])exit\1/, "strKey:$1leave$1");
      expect(menu.apply(moved)).toEqual({ refused: "Exit is not in the list" });
    });
  });

  describe("the page beside the menu", () => {
    it("is listed after Notes and shows only on its own route", () => {
      const steam = load(patched(STEAM));
      (globalThis as { __deckyemu?: unknown }).__deckyemu = { overlayPage: () => "our page" };
      const pages = steam.Ue({ app: game }).props.children as Element[];
      const ours = pages[1].type as (props: { app: unknown }) => Element | null;
      expect(pages.length).toBe(3);

      expect(ours({ app: game })).toBeNull();
      steam.go("/overlay/7/deckyemu");
      expect(ours({ app: game })?.props.children).toBe("our page");
    });

    it("is refused when Notes no longer looks the way the page copies it", () => {
      const page = PATCHES.find((p) => p.name === "overlay page")!;
      const result = page.apply(STEAM.replace(focusProp, focusProp.replace("TakeFocus", "Focus")));
      expect(typeof result).not.toBe("string");
    });
  });
});
