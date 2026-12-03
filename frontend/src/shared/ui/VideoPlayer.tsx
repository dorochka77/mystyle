"use client";
import { useEffect, useRef, useState } from "react";
import { cx } from "@/shared/ui/styles";

/**
 * Свой плеер вместо системных контролов: большая кнопка «Смотреть»,
 * полоса прогресса, громкость и полный экран. Звук по умолчанию включён.
 * Автозапуск сначала пробуем со звуком; если браузер запретил — ждём нажатия,
 * чтобы ролик начался уже со звуком. Загрузка — свой индикатор, не системный.
 */
export function VideoPlayer({
  src,
  poster,
  label,
  autoPlay = false,
  loop = false,
  className,
}: {
  src: string;
  poster?: string;
  label: string;
  autoPlay?: boolean;
  loop?: boolean;
  className?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);
  const [muted, setMuted] = useState(false);
  const [volume, setVolume] = useState(1);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [loading, setLoading] = useState(true);
  const [buffering, setBuffering] = useState(false);
  const [bar, setBar] = useState(true);
  const hideBar = useRef<number>(0);

  function revealBar(keep = false) {
    setBar(true);
    window.clearTimeout(hideBar.current);
    if (!keep) hideBar.current = window.setTimeout(() => setBar(false), 2000);
  }

  useEffect(() => {
    const v = video.current;
    if (!v) return;
    v.muted = false;
    v.volume = 1;
    setMuted(false);
    setVolume(1);
    setLoading(true);
    setBuffering(false);
    setPlaying(false);
    setTime(0);
    setBar(true);
    if (!autoPlay) return;
    void v.play()?.then(() => setPlaying(true)).catch(() => setPlaying(false));
  }, [autoPlay, src]);

  useEffect(() => {
    if (playing) revealBar();
    else {
      window.clearTimeout(hideBar.current);
      setBar(true);
    }
    return () => window.clearTimeout(hideBar.current);
  }, [playing]);

  function toggle() {
    const v = video.current;
    if (!v) return;
    if (v.paused || v.ended) {
      if (v.ended) v.currentTime = 0;
      v.muted = false;
      setMuted(false);
      void v.play()?.catch(() => setPlaying(false));
    } else v.pause();
  }
  function toggleMute() {
    const v = video.current;
    if (!v) return;
    v.muted = !v.muted;
    setMuted(v.muted);
    if (!v.muted && v.volume === 0) {
      v.volume = 0.5;
      setVolume(0.5);
    }
  }
  function changeVolume(value: number) {
    const v = video.current;
    if (!v) return;
    v.volume = value;
    setVolume(value);
    v.muted = value === 0;
    setMuted(value === 0);
  }
  function seek(value: number) {
    const v = video.current;
    if (!v || !duration) return;
    v.currentTime = value;
    setTime(value);
  }
  function fullscreen() {
    const v = video.current as (HTMLVideoElement & { webkitEnterFullscreen?: () => void }) | null;
    if (document.fullscreenElement) return void document.exitFullscreen();
    if (box.current?.requestFullscreen) return void box.current.requestFullscreen().catch(() => {});
    v?.webkitEnterFullscreen?.(); // iPhone: полный экран есть только у самого видео
  }

  const busy = loading || (buffering && playing);

  return (
    <div
      ref={box}
      className={cx("group relative overflow-hidden rounded-media bg-media", className)}
      onMouseMove={() => playing && revealBar()}
      onMouseLeave={() => playing && revealBar()}
    >
      <video
        ref={video}
        src={src}
        poster={poster}
        aria-label={label}
        playsInline
        loop={loop}
        preload="metadata"
        className="h-full w-full object-contain"
        onClick={toggle}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onVolumeChange={(e) => {
          setMuted(e.currentTarget.muted);
          setVolume(e.currentTarget.volume);
        }}
        onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
        onLoadedMetadata={(e) => setDuration(e.currentTarget.duration || 0)}
        onLoadStart={() => setLoading(true)}
        onWaiting={() => setBuffering(true)}
        onCanPlay={() => {
          setLoading(false);
          setBuffering(false);
        }}
        onPlaying={() => {
          setLoading(false);
          setBuffering(false);
        }}
        onError={() => {
          setLoading(false);
          setBuffering(false);
        }}
      />
      {busy && (
        <div className="absolute inset-0 flex flex-col items-center justify-center bg-media/70">
          <span className="size-12 animate-spin rounded-pill border-4 border-stone border-t-accent" aria-hidden />
          <span className="mt-3 text-sm text-muted">Загружаем видео…</span>
        </div>
      )}
      {!playing && !busy && (
        <button
          type="button"
          onClick={toggle}
          aria-label={`Смотреть: ${label}`}
          className="absolute inset-0 m-auto flex size-16 items-center justify-center rounded-pill bg-accent text-on-accent shadow-glow"
        >
          <PlayIcon />
        </button>
      )}
      <div
        className={cx(
          "absolute inset-x-0 bottom-0 flex items-center gap-3 bg-media/70 px-3 py-2 text-ink transition-opacity",
          bar || !playing ? "opacity-100" : "pointer-events-none opacity-0",
        )}
      >
        <button type="button" onClick={toggle} aria-label={playing ? "Пауза" : "Смотреть"}>
          {playing ? <PauseIcon /> : <PlayIcon />}
        </button>
        <input
          type="range"
          min={0}
          max={duration || 0}
          step={0.1}
          value={Math.min(time, duration || 0)}
          onChange={(e) => seek(Number(e.target.value))}
          aria-label="Перемотка"
          className="min-w-0 flex-1 accent-accent"
        />
        <span className="text-caption tabular-nums">{clock(time)}</span>
        <button type="button" onClick={toggleMute} aria-label={muted || volume === 0 ? "Включить звук" : "Выключить звук"}>
          {muted || volume === 0 ? <MutedIcon /> : <SoundIcon />}
        </button>
        <input
          type="range"
          min={0}
          max={1}
          step={0.05}
          value={muted ? 0 : volume}
          onChange={(e) => changeVolume(Number(e.target.value))}
          aria-label="Громкость"
          className="w-16 flex-none accent-accent"
        />
        <button type="button" onClick={fullscreen} aria-label="Во весь экран">
          <FullIcon />
        </button>
      </div>
    </div>
  );
}

function clock(s: number): string {
  const t = Math.floor(s);
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
}

const icon = { width: 20, height: 20, viewBox: "0 0 24 24", fill: "currentColor", "aria-hidden": true } as const;
const PlayIcon = () => (
  <svg {...icon}>
    <path d="M8 5v14l11-7z" />
  </svg>
);
const PauseIcon = () => (
  <svg {...icon}>
    <path d="M6 5h4v14H6zM14 5h4v14h-4z" />
  </svg>
);
const SoundIcon = () => (
  <svg {...icon}>
    <path d="M4 9v6h4l5 4V5L8 9zm12.5 3a4.5 4.5 0 0 0-2.5-4v8a4.5 4.5 0 0 0 2.5-4z" />
  </svg>
);
const MutedIcon = () => (
  <svg {...icon}>
    <path d="M4 9v6h4l5 4V5L8 9zm12.6 3 2.4-2.4-1.1-1.1-2.4 2.4-2.4-2.4L12 9.6l2.4 2.4L12 14.4l1.1 1.1 2.4-2.4 2.4 2.4 1.1-1.1z" />
  </svg>
);
const FullIcon = () => (
  <svg {...icon}>
    <path d="M4 4h6v2H6v4H4zm10 0h6v6h-2V6h-4zM4 14h2v4h4v2H4zm14 0h2v6h-6v-2h4z" />
  </svg>
);
