import type { ScheduleMetrics } from '../types';

interface Props {
  metrics: ScheduleMetrics;
  compact?: boolean;
}

export default function MetricsGrid({ metrics, compact = false }: Props) {
  const items: { label: string; value: string; hint?: string }[] = compact
    ? [
        { label: 'Room util', value: `${metrics.room_utilization_pct}%` },
        { label: 'Rooms used', value: `${metrics.rooms_used}` },
        { label: 'Student gaps', value: `${metrics.student_gaps}` },
        { label: 'Late periods', value: `${metrics.late_periods}` },
      ]
    : [
        { label: 'Room utilization', value: `${metrics.room_utilization_pct}%`, hint: `${metrics.rooms_used} rooms used` },
        { label: 'Room-hours used', value: `${metrics.teaching_periods}`, hint: 'teaching periods / week' },
        { label: 'Student gaps', value: `${metrics.student_gaps}`, hint: 'idle periods inside blocks' },
        { label: 'Late periods', value: `${metrics.late_periods}`, hint: 'classes in last two periods' },
        { label: 'Faculty gaps', value: `${metrics.faculty_gaps}` },
        { label: 'Consecutive breaches', value: `${metrics.consecutive_breaches}` },
        { label: 'Faculty load spread', value: `${metrics.faculty_load_spread}`, hint: 'max − min periods' },
        { label: 'Campus utilization', value: `${metrics.campus_utilization_pct}%` },
      ];

  return (
    <div className="metrics-grid">
      {items.map((it) => (
        <div className="metric" key={it.label}>
          <div className="metric-value">{it.value}</div>
          <div className="metric-label">{it.label}</div>
          {it.hint && <div className="faint" style={{ fontSize: '0.72rem' }}>{it.hint}</div>}
        </div>
      ))}
    </div>
  );
}
