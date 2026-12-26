import { useCallback, useEffect, useRef, useState } from "react";

export function useForecastPlayer(maxHour: number) {
  const [hour, setHour] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const lastTickRef = useRef<number>(0);

  const reset = useCallback(() => {
    setIsPlaying(false);
    setHour(0);
  }, []);

  const togglePlay = useCallback(() => {
    setIsPlaying((prev) => {
      if (!prev && hour >= maxHour) {
        setHour(0);
      }
      return !prev;
    });
  }, [hour, maxHour]);

  useEffect(() => {
    if (!isPlaying || maxHour <= 0) return;

    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const stepMs = prefersReduced ? 650 : 280;

    let rafId = 0;
    lastTickRef.current = performance.now();

    const tick = (now: number) => {
      if (now - lastTickRef.current >= stepMs) {
        lastTickRef.current = now;
        setHour((prev) => {
          if (prev >= maxHour) {
            setIsPlaying(false);
            return maxHour;
          }
          return prev + 1;
        });
      }
      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [isPlaying, maxHour]);

  return { hour, setHour, isPlaying, setIsPlaying, togglePlay, reset };
}
