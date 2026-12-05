/**
 * Typing the sending device's address, for when the search can't find it.
 * Apart from LiveFind so it is tested without React.
 */

/** "192.168.0.5:41234" as an address and a port, or null. */
export function parseAddress(
  text: string,
): { address: string; port: number } | null {
  const match = /^\s*([0-9]{1,3}(?:\.[0-9]{1,3}){3}):([0-9]{1,5})\s*$/.exec(
    text,
  );
  if (!match) return null;
  const port = Number(match[2]);
  return port > 0 && port < 65536 ? { address: match[1], port } : null;
}
