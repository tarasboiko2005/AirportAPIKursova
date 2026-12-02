import { useEffect, useState } from "react";

// Seconds left until the given moment (never below 0), updated every second.
// Pass null to switch the timer off.
export function useCountdown(deadlineIso: string | null): number | null {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (deadlineIso === null) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [deadlineIso]);

  if (deadlineIso === null) return null;
  return Math.max(0, Math.ceil((new Date(deadlineIso).getTime() - now) / 1000));
}
