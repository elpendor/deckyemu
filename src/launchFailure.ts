import type { LaunchEnded } from "./backend";

/**
 * The failure dialog's heading, by how long the game ran. A pure module so
 * the wording can be tested: `LaunchFailedModal` imports Steam's components.
 */
export function failedHeading(title: string, kind: LaunchEnded["kind"]): string {
  return kind === "crash" ? `${title} crashed` : `${title} closed right after starting`;
}
