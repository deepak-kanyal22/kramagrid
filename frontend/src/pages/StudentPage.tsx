import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { getSchedule, listSchedules } from '../api';
import { filterAssignments, periodTime, profileTitle, statusInfo } from '../helpers';
import { useDataset } from '../hooks';
import type { Assignment, ScheduleSummary, Timetable } from '../types';

interface Entry {
  period: number;
  duration: number;
  title: string;
  meta: string;
  options?: string[];
}

function buildEntries(dayAssigns: Assignment[]): Entry[] {
  const sorted = [...dayAssigns].sort((a, b) => a.period - b.period);
  const entries: Entry[] = [];
  const seenElective = new Set<string>();
  for (const a of sorted) {
    if (a.source === 'elective') {
      const key = `${a.basket_id}|${a.session_index}|${a.day}|${a.period}`;
      if (seenElective.has(key)) continue;
      seenElective.add(key);
      const opts = sorted
        .filter(
          (x) =>
            x.source === 'elective' &&
            x.basket_id === a.basket_id &&
            x.session_index === a.session_index &&
            x.day === a.day &&
            x.period === a.period,
        )
        .map((x) => `${x.subject} (${x.room_id}, ${x.faculty_name})`);
      entries.push({
        period: a.period,
        duration: a.duration,
        title: `Elective — ${a.basket_id}`,
        meta: 'Choose one option',
        options: opts,
      });
    } else {
      entries.push({
        period: a.period,
        duration: a.duration,
        title: a.subject + (a.batch ? ` · Batch ${a.batch}` : ''),
        meta: `${a.faculty_name ?? ''} · ${a.room_id ?? ''}`,
      });
    }
  }
  return entries.sort((a, b) => a.period - b.period);
}

export default function StudentPage() {
  const { dataset } = useDataset();
  const [schedules, setSchedules] = useState<ScheduleSummary[]>([]);
  const [scheduleId, setScheduleId] = useState('');
  const [schedule, setSchedule] = useState<Timetable | null>(null);
  const [divisionId, setDivisionId] = useState('CSE-3A');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listSchedules()
      .then((d) => {
        setSchedules(d.schedules);
        const published = d.schedules.find((s) => s.status === 'published');
        const pick = published ?? d.schedules[0];
        if (pick) setScheduleId(pick.id);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Failed to load schedules'));
  }, []);

  useEffect(() => {
    if (!scheduleId) {
      setSchedule(null);
      return;
    }
    getSchedule(scheduleId)
      .then(setSchedule)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Failed to load schedule'));
  }, [scheduleId]);

  useEffect(() => {
    if (dataset && !dataset.divisions.some((d) => d.id === divisionId)) {
      setDivisionId(dataset.divisions[0]?.id ?? '');
    }
  }, [dataset, divisionId]);

  const days = dataset?.grid.days ?? [];
  const entriesByDay = useMemo(() => {
    if (!schedule || !dataset) return new Map<string, Entry[]>();
    const filtered = filterAssignments(schedule.assignments, 'division', divisionId);
    const map = new Map<string, Entry[]>();
    for (const day of days) {
      const entries = buildEntries(filtered.filter((a) => a.day === day));
      if (entries.length > 0) map.set(day, entries);
    }
    return map;
  }, [schedule, dataset, divisionId, days]);

  if (error) return <div className="alert alert-error">{error}</div>;
  if (!dataset) return <div className="alert">Loading…</div>;

  const selectedSummary = schedules.find((s) => s.id === scheduleId);

  return (
    <div className="student-wrap">
      <div className="page-head" style={{ marginBottom: 14 }}>
        <div>
          <div className="eyebrow">Student view</div>
          <h1 style={{ fontSize: '1.5rem' }}>My timetable</h1>
        </div>
      </div>

      <div className="card mb-16">
        <div className="field mb-8">
          <span>Division</span>
          <select value={divisionId} onChange={(e) => setDivisionId(e.target.value)}>
            {dataset.divisions.map((d) => (
              <option key={d.id} value={d.id}>
                {d.id} — {d.name}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <span>Timetable</span>
          {schedules.length === 0 ? (
            <span className="muted">
              No timetable published yet. <Link to="/generate">Generate one →</Link>
            </span>
          ) : (
            <select value={scheduleId} onChange={(e) => setScheduleId(e.target.value)}>
              {schedules.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} · {profileTitle(s.profile)} · {statusInfo(s.status).label} (v{s.version})
                </option>
              ))}
            </select>
          )}
        </div>
        {selectedSummary && (
          <div className="row mt-8">
            <span className={`badge ${statusInfo(selectedSummary.status).cls}`}>
              {statusInfo(selectedSummary.status).label}
            </span>
            <span className="badge">v{selectedSummary.version}</span>
          </div>
        )}
      </div>

      {schedule && entriesByDay.size === 0 && (
        <div className="alert">No classes found for this division.</div>
      )}

      {days.map((day) => {
        const entries = entriesByDay.get(day);
        if (!entries) return null;
        return (
          <div className="day-card" key={day}>
            <h3>{day}</h3>
            {entries.map((e) => (
              <div className="student-row" key={`${day}-${e.period}-${e.title}`}>
                <div className="time">
                  P{e.period}
                  {e.duration > 1 ? `–${e.period + e.duration - 1}` : ''}
                  <br />
                  {periodTime(dataset, e.period)}
                </div>
                <div className="what">
                  <b>{e.title}</b>
                  <span>{e.meta}</span>
                  {e.options && (
                    <ul className="opt-list">
                      {e.options.map((o, i) => (
                        <li key={i}>{o}</li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            ))}
          </div>
        );
      })}
    </div>
  );
}
