"use client";

import { useEffect, useState, useSyncExternalStore } from "react";

const VOICE_KEY = "imagina.narration.voice";
const RATE_KEY = "imagina.narration.rate";

function subscribeSpeech() {
  return () => {};
}

function speechSupported() {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

export default function NarrationPlayer({ text }: { text: string }) {
  const supported = useSyncExternalStore(subscribeSpeech, speechSupported, () => false);
  const [mode, setMode] = useState<"idle" | "speaking" | "paused">("idle");
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [voiceUri, setVoiceUri] = useState(() =>
    typeof window === "undefined" ? "" : window.localStorage.getItem(VOICE_KEY) ?? "",
  );
  const [rate, setRate] = useState(() => {
    if (typeof window === "undefined") return 0.9;
    const stored = Number(window.localStorage.getItem(RATE_KEY));
    return Number.isFinite(stored) && stored >= 0.7 && stored <= 1.1 ? stored : 0.9;
  });

  useEffect(() => {
    if (!supported) return;
    const load = () => {
      const available = window.speechSynthesis
        .getVoices()
        .filter((voice) => voice.localService)
        .slice()
        .sort((a, b) => a.name.localeCompare(b.name));
      setVoices(available);
    };
    queueMicrotask(load);
    window.speechSynthesis.addEventListener("voiceschanged", load);
    return () => window.speechSynthesis.removeEventListener("voiceschanged", load);
  }, [supported]);

  useEffect(() => {
    return () => window.speechSynthesis?.cancel();
  }, []);

  if (!supported) {
    return (
      <p className="mt-3 rounded-lg border border-surface-border bg-background/30 p-3 text-[11px] leading-5 text-foreground/40">
        Audio narration is unavailable in this browser. The script above remains readable, and
        no voice or playback control is offered here.
      </p>
    );
  }

  function speak() {
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = rate;
    const chosen = voices.find((voice) => voice.voiceURI === voiceUri);
    if (chosen) utterance.voice = chosen;
    utterance.onend = () => setMode("idle");
    utterance.onerror = () => setMode("idle");
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utterance);
    setMode("speaking");
  }

  return (
    <div className="mt-3 rounded-lg border border-surface-border bg-background/30 p-3">
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-[11px] text-foreground/45">
          Voice
          <select
            aria-label="Narration voice"
            value={voiceUri}
            onChange={(event) => {
              setVoiceUri(event.target.value);
              window.localStorage.setItem(VOICE_KEY, event.target.value);
            }}
            className="mt-1 block min-h-8 rounded-md border border-surface-border bg-background px-2 text-xs text-foreground/70"
          >
            <option value="">System default</option>
            {voices.map((voice) => (
              <option key={voice.voiceURI} value={voice.voiceURI}>
                {voice.name} ({voice.lang})
              </option>
            ))}
          </select>
        </label>
        <label className="text-[11px] text-foreground/45">
          Speed {rate.toFixed(2)}×
          <input
            type="range"
            aria-label="Narration speed"
            min={0.7}
            max={1.1}
            step={0.05}
            value={rate}
            onChange={(event) => {
              const next = Number(event.target.value);
              setRate(next);
              window.localStorage.setItem(RATE_KEY, String(next));
            }}
            className="mt-2 block w-28 accent-accent"
          />
        </label>
        <button
          type="button"
          onClick={() => {
            if (mode === "idle") {
              speak();
            } else if (mode === "speaking") {
              window.speechSynthesis.pause();
              setMode("paused");
            } else {
              window.speechSynthesis.resume();
              setMode("speaking");
            }
          }}
          className="min-h-9 rounded-lg border border-surface-border px-3 text-xs text-foreground/70"
        >
          {mode === "idle" ? "Read step aloud" : mode === "speaking" ? "Pause narration" : "Resume narration"}
        </button>
        {mode !== "idle" ? (
          <button
            type="button"
            onClick={() => {
              window.speechSynthesis.cancel();
              setMode("idle");
            }}
            className="min-h-9 rounded-lg border border-danger/30 px-3 text-xs text-danger/80"
          >
            Stop narration
          </button>
        ) : null}
      </div>
      <p role="status" className="mt-2 text-[11px] text-foreground/35">
        {mode === "speaking"
          ? "Reading the current step."
          : mode === "paused"
            ? "Narration paused."
            : "Device speech · optional · no audio leaves this machine"}
      </p>
    </div>
  );
}
