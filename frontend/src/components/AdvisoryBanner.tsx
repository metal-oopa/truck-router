import { AlertOctagon, Info } from "lucide-react";

interface AdvisoryBannerProps {
  allNoTravel: boolean;
  fallbackUsed: boolean;
  routeCount: number;
  routingProvider: string;
}

export function AdvisoryBanner({
  allNoTravel,
  fallbackUsed,
  routeCount,
  routingProvider,
}: AdvisoryBannerProps) {
  if (!allNoTravel && !fallbackUsed && routeCount >= 3) return null;

  return (
    <div className="space-y-2 border-b border-line px-4 py-2.5">
      {allNoTravel && (
        <div
          role="alert"
          className="flex gap-2 rounded-lg border border-purple-300 bg-risk-no-travel-bg px-3 py-2 text-xs text-risk-no-travel"
        >
          <AlertOctagon className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            <p className="font-semibold">No safe travel window on these routes</p>
            <p className="mt-0.5 text-purple-900/90">
              All returned options contain No Travel conditions. Check the 48-hour slider to
              delay departure or reduce load weight.
            </p>
          </div>
        </div>
      )}
      {(fallbackUsed || routeCount < 3) && (
        <div className="flex gap-2 rounded-lg border border-line bg-surface-muted px-3 py-2 text-[11px] text-ink-secondary">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand" />
          <p>
            {routeCount < 3
              ? `Found ${routeCount} physically distinct drivable route${routeCount === 1 ? "" : "s"} via ${routingProvider}.`
              : `Supplemented alternatives via detour waypoints to provide 3 distinct routes (${routingProvider}).`}
          </p>
        </div>
      )}
    </div>
  );
}
