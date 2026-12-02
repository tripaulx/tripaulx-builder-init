/** A seconds countdown that re-renders once per second until zero. */

import { useEffect, useMemo, useState } from "react";

/**
 * Seconds left until `target`.
 *
 * - a number: that many seconds from now, restarted whenever the number changes;
 * - a `Date` or epoch milliseconds wrapped in `new Date(...)`: until that moment;
 * - `null`/`undefined`: 0.
 */
export function useCountdown(target: number | Date | null | undefined): number {
  const deadline = useMemo(() => {
    if (target instanceof Date) return target.getTime();
    if (typeof target === "number" && target > 0) return Date.now() + target * 1000;
    return 0;
    // A Date is compared by its time so a new object for the same moment does not restart.
  }, [target instanceof Date ? target.getTime() : target]);
  const left = () => Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
  const [seconds, setSeconds] = useState(left);

  useEffect(() => {
    setSeconds(left());
    if (deadline <= Date.now()) return;
    const timer = setInterval(() => {
      const next = left();
      setSeconds(next);
      if (next <= 0) clearInterval(timer);
    }, 1000);
    return () => clearInterval(timer);
    // `left` only reads `deadline`.
  }, [deadline]);

  return seconds;
}
