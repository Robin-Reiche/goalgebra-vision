import { cn } from "@/lib/utils";

/**
 * Skeleton-Baustein (UX-DR14): Fläche in Ziel-Geometrie, Puls über die
 * CSS-Animation animate-pulse. Der globale reduced-motion-Kill-Switch in
 * globals.css stoppt die Animation (animation-duration 0.01ms).
 */
export function Skeleton({ className }: { className?: string }) {
  return (
    <div aria-hidden className={cn("animate-pulse rounded-xs bg-recess", className)} />
  );
}
