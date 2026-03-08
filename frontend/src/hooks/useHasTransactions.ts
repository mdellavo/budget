import { useState, useEffect } from "react";
import { listTransactions } from "../api/client";

let _promise: Promise<boolean> | null = null;

function fetchHasTransactions(): Promise<boolean> {
  if (!_promise) {
    _promise = listTransactions({ limit: 1 })
      .then((res) => res.total_count > 0)
      .catch(() => true); // on error assume true (don't show CTA erroneously)
  }
  return _promise;
}

export function useHasTransactions(): boolean {
  const [has, setHas] = useState(true); // optimistic default
  useEffect(() => {
    fetchHasTransactions().then(setHas);
  }, []);
  return has;
}

/** Reset the module-level cache (for tests only). */
export function _resetHasTransactionsCache() {
  _promise = null;
}
