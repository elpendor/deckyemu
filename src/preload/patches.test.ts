import { describe, expect, it } from "vitest";

import { TAB_KEY } from "./bridge";
import { PATCHES, closingBracket } from "./patches";

/*
 * Each patch against a module written in the shape of Steam's, once as
 * webpack built it (stable) and once as Vite does (beta). The in-game menu's
 * two patches have their own file, overlay.test.ts. When a Steam update
 * breaks a patch, add the new shape here before changing the patch.
 */

const CALL = "globalThis.__deckyemu?.";

function apply(name: string, src: string): string {
  const patch = PATCHES.find((p) => p.name === name)!;
  const missing = patch.anchors.filter((anchor) => !src.includes(anchor));
  if (missing.length) throw new Error(`${name}: no ${missing.join(", ")}`);
  const out = patch.apply(src);
  if (typeof out !== "string") throw new Error(`${name}: ${out.refused}`);
  expect(() => new Function(out)).not.toThrow();
  return out;
}

const QAM = {
  webpack: `function X(){u.useEffect(()=>"QuickAccessMenuBrowserView");return d.createPortal((0,l.jsxs)(c.A,{id:"QuickAccess-Menu",children:[]}),document.body)}
function Y(e){return n.useMemo(()=>{let t=[{key:1,tab:(0,l.jsx)(T,{}),strTitle:(0,v.we)("#QuickAccess_Tab_Help_Title")}].filter(Boolean);return t},[])}`,
  vite: `function X(){z6(!0,\`QuickAccessMenuBrowserView\`);return Of.createPortal((0,Y.jsxs)(B,{id:\`QuickAccess-Menu\`,children:[]}),document.body)}
function Yy(e){return q.useMemo(()=>{let t=[{key:1,tab:(0,Y.jsx)(T,{}),strTitle:A(\`#QuickAccess_Tab_Help_Title\`)}].filter(Boolean);return t},[])}`,
};

const TITLE = {
  webpack: `function P(e){return(0,l.jsx)(c.A,{id:"quickaccess_content_"+t.key,role:"tabpanel",fnCanTakeFocus:r,onMoveUp:i?void 0:p.Dh,onMoveDown:i?void 0:p.Dh,children:t.panel})}`,
  vite: `function P(e){return(0,Y.jsx)(Yo,{id:\`quickaccess_content_\`+t.key,role:\`tabpanel\`,className:U(_Oi,\`tab_\${NR[t.key]}\`),fnCanTakeFocus:r,onMoveUp:i?void 0:br,onMoveDown:i?void 0:br,children:t.panel})}`,
};

const ROUTES = {
  webpack: `function R(){return(0,l.jsxs)(r.Switch,{children:[(0,l.jsx)(r.Route,{path:o.BV.GamepadUI.Oobe.Root(),children:1}),(0,l.jsx)(r.Route,{path:o.BV.GamepadUI.Login(),children:2})]})}`,
  vite: `function R(){return(0,Y.jsxs)(S5r,{children:[(0,Y.jsx)(FA,{path:Z.GamepadUI.Oobe.Root(),children:1}),(0,Y.jsx)(FA,{path:Z.GamepadUI.Login(),children:2})]})}`,
};

const MENU = {
  webpack: `class G{GetTargetApps(){return[this.props.overview]}render(){const e=this.GetTargetApps(),t=1;return(0,l.jsxs)(m.tz,{label:"x",children:[(0,l.jsx)(m.kt,{children:"Fav"}),(0,l.jsxs)(l.Fragment,{children:[(0,l.jsx)(m.kt,{onSelected:()=>0,children:(0,c.we)("#GameAction_GameProperties")})]})]})}}`,
  vite: `class G{GetTargetApps(){return[this.props.overview]}render(){let e=this.GetTargetApps(),t=1;return(0,Y.jsxs)(aa,{label:\`x\`,children:[(0,Y.jsx)(H,{children:\`Fav\`}),(0,Y.jsx)(zi,{}),(0,Y.jsxs)(Y.Fragment,{children:[(0,Y.jsx)(H,{onSelected:()=>0,children:A(\`#GameAction_GameProperties\`)})]})]})}}`,
};

describe("the Quick Access tab", () => {
  it.each([
    ["webpack", QAM.webpack, "l,c.A,n,d"],
    ["Vite", QAM.vite, "Y,B,q,Of"],
  ])("joins the end of Steam's tab list (%s)", (_build, src, args) => {
    const out = apply("quick access tab", src);
    expect(out).toContain(`{try{return ${CALL}qamTabs(${args})}catch(__dkeError){`);
    expect(out).toContain("??[])].filter(Boolean)");
  });
});

describe("Up from our tab's panel", () => {
  it.each([
    ["webpack", TITLE.webpack, "p.Dh"],
    ["Vite", TITLE.vite, "br"],
  ])("reaches the title for our tab only (%s)", (_build, src, handler) => {
    expect(apply("title focus", src)).toContain(`onMoveUp:i||t.key===${TAB_KEY}?void 0:${handler},`);
  });
});

describe("the /deckyemu route", () => {
  it.each([
    ["webpack", ROUTES.webpack, "l,r.Route"],
    ["Vite", ROUTES.vite, "Y,FA"],
  ])("goes first in Steam's route list (%s)", (_build, src, args) => {
    const out = apply("route", src);
    expect(out).toContain("{children:[...((()=>{try{return " + `${CALL}routes(${args})}catch(__dkeError){`);
  });
});

describe("the game context menu", () => {
  it.each([
    ["webpack", MENU.webpack, "e,l,m,"],
    ["Vite", MENU.vite, "e,Y,{aa,H,zi},"],
  ])("hands its items and Steam's menu parts over (%s)", (_build, src, args) => {
    expect(apply("game menu", src)).toContain(`{try{return ${CALL}gameMenu(${args}[`);
  });

  it("is refused when Properties has left the menu", () => {
    const patch = PATCHES.find((p) => p.name === "game menu")!;
    const moved = MENU.vite.replace("#GameAction_GameProperties", "#GameAction_Other") + "`#GameAction_GameProperties`";
    expect(patch.apply(moved)).toEqual({ refused: "Properties is not in the menu" });
  });
});

describe("a hook that throws in Steam's code", () => {
  it("leaves Steam's list as it was, and notes the patch", () => {
    const out = apply("route", ROUTES.vite);
    const faults: string[] = [];
    const g = globalThis as { __deckyemu?: unknown };
    g.__deckyemu = {
      routes: () => {
        throw new Error("no Route");
      },
      fault: (name: string) => faults.push(name),
    };
    try {
      const children = (_type: unknown, props: { children: unknown }) => props.children;
      const paths = { GamepadUI: { Oobe: { Root: () => 0 }, Login: () => 0 } };
      const R = new Function("Y", "S5r", "FA", "Z", `${out};return R`)({ jsx: children, jsxs: children }, 0, 0, paths);
      expect(R()).toEqual([1, 2]);
      expect(faults).toEqual(["route"]);
    } finally {
      delete g.__deckyemu;
    }
  });
});

describe("closingBracket", () => {
  it("skips strings and templates, including code inside a template", () => {
    const src = "f({a:`x}${g({b:`}`})}`,c:'}'})+1";
    expect(closingBracket(src, 1)).toBe(src.length - 3);
  });
});
