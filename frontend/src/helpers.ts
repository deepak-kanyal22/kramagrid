import type { Assignment, Dataset, Room } from './types';

export type ViewBy = 'division' | 'faculty' | 'room' | 'basket';

export function filterAssignments(
  assignments: Assignment[],
  by: ViewBy,
  target: string,
): Assignment[] {
  if (by === 'division') {
    return assignments.filter(
      (a) =>
        (a.source === 'core' && a.division_id === target) ||
        (a.source === 'fixed' && a.division_id === target) ||
        a.source === 'elective',
    );
  }
  if (by === 'faculty') return assignments.filter((a) => a.faculty_id === target);
  if (by === 'room') return assignments.filter((a) => a.room_id === target);
  if (by === 'basket') return assignments.filter((a) => a.basket_id === target);
  return [];
}

export function periodTime(dataset: Dataset, period: number): string {
  const labels = dataset.grid.period_labels ?? [];
  return labels[period - 1] ?? `P${period}`;
}

export function formatDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function statusInfo(status: string): { label: string; cls: string } {
  if (status === 'published') return { label: 'Published', cls: 'badge-green' };
  if (status === 'archived') return { label: 'Archived', cls: 'badge' };
  return { label: 'Draft', cls: 'badge-amber' };
}

export function profileTitle(profile: string): string {
  const map: Record<string, string> = {
    balanced: 'Balanced',
    'student-comfort': 'Student comfort',
    utilization: 'Utilization',
  };
  return map[profile] ?? profile;
}

export function kindLabel(kind: string): string {
  if (kind === 'lecture') return 'Lecture';
  if (kind === 'lab') return 'Lab';
  if (kind === 'elective') return 'Elective';
  if (kind === 'fixed') return 'Fixed';
  return kind;
}

/** Rooms that could host this assignment (kind, capacity, tag). */
export function eligibleRoomsForAssignment(ds: Dataset, a: Assignment): Room[] {
  if (a.source === 'fixed') return [];
  let kind: 'classroom' | 'lab' = 'classroom';
  let tag: string | null = null;
  let headcount = 0;

  if (a.source === 'core' && a.course_id) {
    const course = ds.courses.find((c) => c.id === a.course_id);
    if (!course) return [];
    kind = course.room_kind;
    tag = course.room_tag;
    const div = ds.divisions.find((d) => d.id === course.division_id);
    if (div) {
      if (course.batch) {
        const b = div.batches.find((x) => x.id === course.batch);
        headcount = b ? b.size : div.size;
      } else {
        headcount = div.size;
      }
    }
  } else if (a.source === 'elective' && a.basket_id && a.option_id) {
    const basket = ds.baskets.find((b) => b.id === a.basket_id);
    const opt = basket?.options.find((o) => o.id === a.option_id);
    if (!basket || !opt) return [];
    kind = opt.room_kind;
    tag = opt.room_tag;
    headcount = Math.max(0, ...ds.divisions.map((d) => d.size));
  }

  return ds.rooms.filter(
    (r) =>
      r.kind === kind &&
      r.capacity >= headcount &&
      (!tag || r.tags.includes(tag)),
  );
}

export function weeklySessionCount(ds: Dataset): number {
  const core = ds.courses.reduce((n, c) => n + c.sessions_per_week, 0);
  const elective = ds.baskets.reduce((n, b) => n + b.sessions_per_week * b.options.length, 0);
  return core + elective + ds.fixed_classes.length;
}
