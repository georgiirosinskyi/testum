import { useCallback, useEffect, useRef, useState } from "react";
import { remainingSeconds } from "./logic";

// Countdown to a local deadline: `remaining` is null without a time limit
export function useTimer() {
  const [remaining, setRemaining] = useState<number | null>(null);
  const interval = useRef<number | undefined>(undefined);

  const stop = useCallback(() => window.clearInterval(interval.current), []);

  const start = useCallback(
    (deadline: number | null, onTimeUp: () => void) => {
      stop();
      if (!deadline) {
        setRemaining(null);
        return;
      }
      // Recomputed from the deadline each tick, so throttled background timers do not add time
      const tick = () => {
        const seconds = remainingSeconds(deadline, Date.now());
        setRemaining(seconds);
        if (seconds <= 0) {
          stop();
          onTimeUp();
        }
      };
      interval.current = window.setInterval(tick, 1000);
      tick();
    },
    [stop],
  );

  useEffect(() => stop, [stop]);

  return { remaining, start, stop };
}
