import { useEffect, useState } from "react";

/** Steps through recorded states. Nothing is interpolated between them. */
export function usePlayback(length: number, intervalMs = 900) {
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const last = Math.max(0, length - 1);
  const current = Math.min(step, last);
  const finished = current >= last;

  useEffect(() => {
    if (!playing || finished) return;
    const timer = setTimeout(() => setStep(current + 1), intervalMs);
    return () => clearTimeout(timer);
  }, [playing, finished, current, intervalMs]);

  return {
    step: current,
    last,
    playing: playing && !finished,
    play: () => {
      if (finished) setStep(0);
      setPlaying(true);
    },
    pause: () => setPlaying(false),
    seek: (to: number) => {
      setPlaying(false);
      setStep(Math.max(0, Math.min(last, to)));
    },
  };
}

export type Playback = ReturnType<typeof usePlayback>;
