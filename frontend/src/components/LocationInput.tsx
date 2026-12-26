import { useEffect, useId, useRef, useState } from "react";
import { Loader2, MapPin, X } from "lucide-react";
import { useGeocode } from "../hooks/useGeocode";
import type { LocationPoint } from "../types/api";

interface LocationInputProps {
  label: string;
  placeholder: string;
  value: LocationPoint | null;
  dotColor: string;
  onChange: (point: LocationPoint | null) => void;
}

export function LocationInput({
  label,
  placeholder,
  value,
  dotColor,
  onChange,
}: LocationInputProps) {
  const inputId = useId();
  const listboxId = useId();
  const containerRef = useRef<HTMLDivElement>(null);

  const [text, setText] = useState(value?.label ?? "");
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [isTyping, setIsTyping] = useState(false);

  // Sync external updates (presets, swap)
  useEffect(() => {
    setText(value?.label ?? "");
    setIsTyping(false);
  }, [value?.label, value?.lat, value?.lon]);

  const { results, loading, error, clearResults } = useGeocode(text, isTyping && open);

  useEffect(() => {
    function handleOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, []);

  const selectItem = (item: LocationPoint) => {
    setText(item.label);
    setIsTyping(false);
    setOpen(false);
    setActiveIndex(-1);
    clearResults();
    onChange(item);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (!open || results.length === 0) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((prev) => (prev + 1) % results.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((prev) => (prev <= 0 ? results.length - 1 : prev - 1));
    } else if (e.key === "Enter" && activeIndex >= 0 && results[activeIndex]) {
      e.preventDefault();
      const chosen = results[activeIndex];
      selectItem({ lat: chosen.lat, lon: chosen.lon, label: chosen.label });
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  return (
    <div ref={containerRef} className="relative">
      <label
        htmlFor={inputId}
        className="mb-1 block text-xs font-medium text-ink-secondary"
      >
        {label}
      </label>
      <div className="relative flex items-center">
        <span
          aria-hidden="true"
          className="pointer-events-none absolute left-3 h-2.5 w-2.5 rounded-full ring-2 ring-white"
          style={{ backgroundColor: dotColor }}
        />
        <input
          id={inputId}
          type="text"
          role="combobox"
          aria-expanded={open && (results.length > 0 || loading)}
          aria-controls={listboxId}
          aria-autocomplete="list"
          value={text}
          placeholder={placeholder}
          onFocus={() => setOpen(true)}
          onChange={(e) => {
            const next = e.target.value;
            setText(next);
            setIsTyping(true);
            setOpen(true);
            setActiveIndex(-1);
            if (value) onChange(null);
          }}
          onKeyDown={handleKeyDown}
          className="w-full rounded-lg border border-line bg-surface py-2 pl-8 pr-8 text-sm text-ink placeholder:text-ink-tertiary transition-colors focus:border-brand focus:outline-none"
        />
        {loading ? (
          <Loader2
            aria-label="Searching locations"
            className="pointer-events-none absolute right-2.5 h-4 w-4 animate-spin text-ink-tertiary"
          />
        ) : text ? (
          <button
            type="button"
            aria-label={`Clear ${label.toLowerCase()}`}
            onClick={() => {
              setText("");
              setIsTyping(false);
              clearResults();
              onChange(null);
            }}
            className="absolute right-2 rounded p-0.5 text-ink-tertiary hover:bg-surface-muted hover:text-ink"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        ) : null}
      </div>

      {open && isTyping && (results.length > 0 || error) && (
        <ul
          id={listboxId}
          role="listbox"
          className="absolute z-40 mt-1 max-h-56 w-full overflow-y-auto rounded-lg border border-line bg-surface py-1 shadow-lg"
        >
          {error ? (
            <li className="px-3 py-2 text-xs text-risk-severe">{error}</li>
          ) : (
            results.map((item, idx) => {
              const active = idx === activeIndex;
              return (
                <li
                  key={`${item.lat}-${item.lon}-${idx}`}
                  role="option"
                  aria-selected={active}
                  onMouseDown={(e) => {
                    e.preventDefault();
                    selectItem({
                      lat: item.lat,
                      lon: item.lon,
                      label: item.label,
                    });
                  }}
                  onMouseEnter={() => setActiveIndex(idx)}
                  className={`flex cursor-pointer items-start gap-2 px-3 py-2 text-xs transition-colors ${
                    active ? "bg-brand-soft text-ink" : "text-ink hover:bg-surface-muted"
                  }`}
                >
                  <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ink-tertiary" />
                  <span className="leading-snug">{item.label}</span>
                </li>
              );
            })
          )}
        </ul>
      )}
    </div>
  );
}
