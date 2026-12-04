/**
 * Steam's own UI pieces, as the loader's library finds them, plus DeckyEmu's
 * own copies of the ones Steam updates break most (src/ui). The service build
 * has its own; the rest of src/ imports from here on both.
 *
 * Named, never `export *`: the build turns imports of the library into reads
 * of the loader's global, and it cannot rewrite an `export *`, which then
 * reaches Steam as a bare import it fails to resolve.
 */

export {
  afterPatch,
  DialogButton,
  DialogButtonPrimary,
  DialogButtonSecondary,
  fakeRenderComponent,
  findInReactTree,
  findInTree,
  findModuleByExport,
  Focusable,
  GamepadButton,
  getReactRoot,
  MenuGroup,
  MenuItem,
  Navigation,
  QuickAccessTab,
  showModal,
  TextField,
  ToggleField,
} from "@decky/ui";
export type { GamepadEvent, Patch, ShowModalResult } from "@decky/ui";

import { quickAccessMenuClasses as loaderQuickAccessMenuClasses } from "@decky/ui";
import { quickAccessMenuClasses as ownQuickAccessMenuClasses } from "../../src/steamui/quickAccessClasses";

/**
 * The Quick Access menu's class names: the loader's map, else our own lookup.
 *
 * Not the loader's export as it is. On a Steam built with Vite the class names
 * are inlined and there is no map to find, and an older loader then exports
 * `undefined`: reading `.Title` off it threw in the title row on every render
 * (seen with loader 3.2.9). Ours reads the Title class off Steam's own
 * component, and is an empty string at worst. Read on each access, not copied
 * once, so whichever has an answer when the title renders gives it.
 */
export const quickAccessMenuClasses = new Proxy({} as Record<string, string>, {
  get(_target, key: string) {
    const loader = loaderQuickAccessMenuClasses as Record<string, string> | undefined;
    return loader?.[key] ?? ownQuickAccessMenuClasses[key];
  },
});
export { playNavSound, type NavSound } from "../../src/steamui/sound";

// DeckyEmu's own copies of the controls Steam updates break most: src/ui.
export {
  ButtonItem,
  ConfirmModal,
  DialogBody,
  DialogBodyText,
  DialogFooter,
  DialogHeader,
  Dropdown,
  DropdownItem,
  Field,
  ModalRoot,
  PanelSection,
  PanelSectionRow,
  SidebarNavigation,
  Spinner,
  Tabs,
} from "../../src/ui";
export type { DropdownOption, SingleDropdownOption } from "../../src/ui";
