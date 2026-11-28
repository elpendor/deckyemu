/**
 * One hook on Steam's React Query client, shared by every patch that needs it.
 *
 * Every query's options, and every setQueryData, pass through
 * QueryClient.defaultQueryOptions. A `before` rewrites the options going in
 * (so a changed queryKey gets its own hash); an `after` adjusts the defaulted
 * result (a queryFn of our own, a staleTime).
 */

import { wrapMethod } from "./wrap";
import { findModuleExport } from "../steamui/webpack";

export interface QueryRewrite {
  before?: (options: any) => any;
  after?: (result: any) => void;
}

const rewrites = new Set<QueryRewrite>();
/** Steam's query client, as last seen passing through. */
let client: any = null;
let restore: (() => void) | null = null;

function install(): boolean {
  if (restore) return true;
  const clientClass = findModuleExport<{ prototype: any }>(
    "Query client",
    ["defaultQueryOptions", "setQueryDefaults", "getQueryCache"],
    (value) => typeof value === "function" && typeof (value as any).prototype?.defaultQueryOptions === "function",
  );
  const undo = wrapMethod(clientClass?.prototype, "defaultQueryOptions", (original) =>
    function (this: unknown, options: any) {
      client = this;
      // Every query in Steam passes here: a rewrite that throws is skipped,
      // never allowed to take a query down with it.
      let given = options;
      for (const rewrite of rewrites) {
        try {
          if (rewrite.before) given = rewrite.before(given) ?? given;
        } catch (error) {
          console.error("[deckyemu] a query rewrite failed", error);
        }
      }
      const result = original.call(this, given);
      for (const rewrite of rewrites) {
        try {
          rewrite.after?.(result);
        } catch (error) {
          console.error("[deckyemu] a query rewrite failed", error);
        }
      }
      return result;
    },
  );
  if (!undo) {
    console.error("[deckyemu] Steam's query client has moved; its patches are off");
    return false;
  }
  restore = () => {
    undo();
    restore = null;
  };
  return true;
}

/** Mark matching queries stale and refetch the ones on screen. */
export function invalidateQueries(predicate: (key: unknown[]) => boolean): void {
  try {
    void client?.invalidateQueries?.({
      predicate: (query: { queryKey: unknown[] }) => Array.isArray(query.queryKey) && predicate(query.queryKey),
    });
  } catch (error) {
    console.error("[deckyemu] could not refresh Steam's queries", error);
  }
}

/** Add a rewrite until the returned function is called. */
export function rewriteQueries(rewrite: QueryRewrite): () => void {
  if (!install()) return () => undefined;
  rewrites.add(rewrite);
  return () => {
    rewrites.delete(rewrite);
    if (rewrites.size === 0) restore?.();
  };
}
