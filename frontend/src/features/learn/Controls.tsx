import { Pause, Play, RotateCcw, SkipBack, SkipForward } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Playback } from "./usePlayback";

export function Controls({ playback }: { playback: Playback }) {
  const { step, last, playing } = playback;
  return (
    <div role="group" aria-label="Playback" className="flex flex-wrap items-center gap-2">
      <Button size="sm" onClick={playing ? playback.pause : playback.play}>
        {playing ? <Pause aria-hidden className="size-3.5" /> : <Play aria-hidden className="size-3.5" />}
        {playing ? "Pause" : "Play"}
      </Button>
      <Button size="sm" variant="secondary" disabled={step === 0} onClick={() => playback.seek(step - 1)}>
        <SkipBack aria-hidden className="size-3.5" />
        Previous step
      </Button>
      <Button size="sm" variant="secondary" disabled={step === last} onClick={() => playback.seek(step + 1)}>
        Next step
        <SkipForward aria-hidden className="size-3.5" />
      </Button>
      <Button size="sm" variant="secondary" disabled={step === 0} onClick={() => playback.seek(0)}>
        <RotateCcw aria-hidden className="size-3.5" />
        Reset
      </Button>
      <label className="flex min-w-40 flex-1 items-center gap-2 text-xs text-muted">
        <span className="whitespace-nowrap font-mono">
          Step {step + 1} / {last + 1}
        </span>
        <input type="range" aria-label="Step" min={0} max={last} value={step} onChange={(e) => playback.seek(Number(e.target.value))} className="w-full accent-violet" />
      </label>
    </div>
  );
}
