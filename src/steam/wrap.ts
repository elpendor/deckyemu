/**
 * Wrapping one of Steam's methods, so that it can be undone safely.
 *
 * Other plugins wrap the same methods (appDetailsStore's getters are a common
 * target). Restoring the original on stop would drop a wrapper somebody added
 * after ours, so the undo restores only while ours is still the one installed;
 * otherwise ours stays in the chain and just passes calls through.
 */

type Method = (...args: any[]) => any;

/**
 * Put `make(original)` in place of `target[name]`. Returns the undo, or null
 * when there is no such method to wrap. `optional` wraps a method that may not
 * exist yet (a lifecycle hook), with a no-op standing in for the original.
 */
export function wrapMethod(
  target: any,
  name: string,
  make: (original: Method) => Method,
  optional = false,
): (() => void) | null {
  if (!target) return null;
  const had = Object.prototype.hasOwnProperty.call(target, name);
  const existing = target[name];
  if (typeof existing !== "function" && !optional) return null;
  const original: Method = typeof existing === "function" ? existing : function () {};
  const wrapped = make(original);
  let live = true;
  const ours = function (this: unknown, ...args: any[]) {
    return (live ? wrapped : original).apply(this, args);
  };
  target[name] = ours;
  return () => {
    live = false;
    if (target[name] !== ours) return;
    if (had) target[name] = existing;
    else delete target[name];
  };
}
