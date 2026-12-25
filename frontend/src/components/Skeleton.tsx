import type { CSSProperties } from 'react';

interface LineProps {
  width?: string | number;
  height?: number;
  radius?: number;
  className?: string;
  style?: CSSProperties;
}

export function SkeletonLine({ width = '100%', height = 14, radius = 6, className, style }: LineProps) {
  return (
    <span
      className={`skeleton ${className ?? ''}`}
      style={{ width, height, borderRadius: radius, ...style }}
      aria-hidden
    />
  );
}

export function SkeletonBlock({ height = 120 }: { height?: number }) {
  return <div className="skeleton skeleton-block" style={{ height }} aria-hidden />;
}

export function LoadingPanel({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="card skeleton-card" role="status" aria-live="polite">
      <span className="sr-only">{label}</span>
      <SkeletonLine width="32%" height={12} />
      <SkeletonLine width="64%" height={26} style={{ marginTop: 12 }} />
      <SkeletonLine width="86%" height={14} style={{ marginTop: 12 }} />
      <SkeletonLine width="72%" height={14} style={{ marginTop: 8 }} />
    </div>
  );
}

export function SkeletonStats({ count = 4 }: { count?: number }) {
  return (
    <div className="grid cols-4" aria-hidden>
      {Array.from({ length: count }, (_, i) => (
        <div className="stat-card skeleton-stat" key={i}>
          <span className="skeleton skeleton-dot" />
          <div className="stat-body">
            <SkeletonLine width="46%" height={24} />
            <SkeletonLine width="68%" height={11} style={{ marginTop: 10 }} />
          </div>
        </div>
      ))}
    </div>
  );
}
