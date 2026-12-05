/**
 * The failure dialog's heading. Only a game that ended within half a minute
 * gets the dialog (`launchdiag`). A pure module so the wording can be tested:
 * `LaunchFailedModal` imports Steam's components.
 */
export function failedHeading(title: string): string {
  return `${title} closed right after starting`;
}
