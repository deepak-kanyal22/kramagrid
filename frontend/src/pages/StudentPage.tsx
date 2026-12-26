import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { getSchedule, listSchedules } from '../api';
import { Icon } from '../components/Icons';
import PageHeader from '../components/PageHeader';
import { SkeletonLine } from '../components/Skeleton';
import { filterAssignments, periodTime, profileTitle, statusInfo } from '../helpers';
import { useDataset } from '../hooks';
import type { Assignment, ScheduleSummary, Timetable } from '../types';

interface ElectiveOption {
  subject: string;
  room: string;
  faculty: string;
}

interface Entry {
  period: number;
  duration: number;
  title: string;
  batch?: string | null;
  faculty?: string | null;
  room?: string | null;
  options?: ElectiveOption[];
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
      const group = sorted.filter(
        (x) =>
          x.source === 'elective' &&
          x.basket_id === a.basket_id &&
          x.session_index === a.session_index &&
          x.day === a.day &&
          x.period === a.period,
      );
      entries.push({
        period: a.period,
        duration: a.duration,
        title: `Elective — ${a.basket_id}`,
        options: group.map((x) => ({
          subject: x.subject,
          room: x.room_id ?? '',
          faculty: x.faculty_name ?? '',
        })),
      });
    } else {
      entries.push({
        period: a.period,
        duration: a.duration,
        title: a.subject,
        batch: a.batch,
        faculty: a.faculty_name,
        room: a.room_id,
      });
    }
  }
  return entries.sort((a, b) => a.period - b.period);
}

function StudentSkeleton() {
  return (
    <div className="card" role="status" aria-live="polite">
      <span className="sr-only">Loading student timetable…</span>
      <SkeletonLine width={140} height={12} />
      <SkeletonLine width="58%" height={26} style={{ marginTop: 12 }} />
      <SkeletonLine width="86%" height={14} style={{ marginTop: 10 }} />
    </div>
  );
}

export default function StudentPage() {
  const { dataset, loading: datasetLoading, error: datasetError } = useDataset();
  const [schedules, setSchedules] = useState<ScheduleSummary[]>([]);
  const [schedulesLoading, setSchedulesLoading] = useState(true);
  const [scheduleId, setScheduleId] = useState('');
  const [schedule, setSchedule] = useState<Timetable | null>(null);
  const [scheduleLoading, setScheduleLoading] = useState(false);
  const [divisionId, setDivisionId] = useState('CSE-3A');
  const [dayFilter, setDayFilter] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setSchedulesLoading(true);
    listSchedules()
      .then((d) => {
        setSchedules(d.schedules);
        const published = d.schedules.find((s) => s.status === 'published');
        const pick = published ?? d.schedules[0];
        if (pick) setScheduleId(pick.id);
        setError(null);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Failed to load schedules'))
      .finally(() => setSchedulesLoading(false));
  }, []);

  useEffect(() => {
    if (!scheduleId) {
      setSchedule(null);
      return;
    }
    let cancelled = false;
    setScheduleLoading(true);
    getSchedule(scheduleId)
      .then((s) => {
        if (!cancelled) {
          setSchedule(s);
          setError(null);
        }
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(e instanceof Error ? e.message : 'Failed to load schedule');
      })
      .finally(() => {
        if (!cancelled) setScheduleLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [scheduleId]);

  useEffect(() => {
    if (dataset && !dataset.divisions.some((d) => d.id === divisionId)) {
      setDivisionId(dataset.divisions[0]?.id ?? '');
    }
  }, [dataset, divisionId]);

  useEffect(() => {
    setDayFilter(null);
  }, [scheduleId, divisionId]);

  const days = dataset?.grid.days ?? [];
  const daysKey = days.join('|');
  const entriesByDay = useMemo(() => {
    if (!schedule || !dataset) return new Map<string, Entry[]>();
    const filtered = filterAssignments(schedule.assignments, 'division', divisionId);
    const map = new Map<string, Entry[]>();
    for (const day of daysKey.split('|').filter(Boolean)) {
      const entries = buildEntries(filtered.filter((a) => a.day === day));
      if (entries.length > 0) map.set(day, entries);
    }
    return map;
  }, [schedule, dataset, divisionId, daysKey]);

  if (error) {
    return (
      <div className="alert alert-error">
        <div className="alert-title">
          <Icon name="alert" size={16} /> {error}
        </div>
      </div>
    );
  }

  if (datasetLoading || !dataset) {
    return (
      <div className="student-wrap">
        <PageHeader
          eyebrow="Student view"
          icon="cap"
          title="My timetable"
          description="The published timetable for your division — optimised for phones."
        />
        {datasetError ? (
          <div className="alert alert-error">
            <div className="alert-title">
              <Icon name="alert" size={16} /> {datasetError}
            </div>
          </div>
        ) : (
          <StudentSkeleton />
        )}
      </div>
    );
  }

  const selectedSummary = schedules.find((s) => s.id === scheduleId);
  const selectedDay = dayFilter;
  const visibleDays = selectedDay ? days.filter((d) => d === selectedDay) : days;

  return (
    <div className="student-wrap">
      <PageHeader
        eyebrow="Student view"
        icon="cap"
        title="My timetable"
        description="The published timetable for your division — optimised for phones."
      />

      <div className="card mb-16 student-controls">
        <div className="student-controls-grid">
          <label className="field">
            <span className="field-label">
              <Icon name="building" size={13} /> Division
            </span>
            <select value={divisionId} onChange={(e) => setDivisionId(e.target.value)}>
              {dataset.divisions.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.id} — {d.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span className="field-label">
              <Icon name="calendar" size={13} /> Timetable
            </span>
            {schedulesLoading ? (
              <SkeletonLine width="100%" height={40} radius={9} />
            ) : schedules.length === 0 ? (
              <span className="muted student-no-sched">
                No timetable published yet. <Link to="/generate">Generate one →</Link>
              </span>
            ) : (
              <select value={scheduleId} onChange={(e) => setScheduleId(e.target.value)}>
                {schedules.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} · {statusInfo(s.status).label} (v{s.version})
                  </option>
                ))}
              </select>
            )}
          </label>
        </div>
        {selectedSummary && (
          <div className="student-status-row">
            <span className={`badge ${statusInfo(selectedSummary.status).cls}`}>
              {statusInfo(selectedSummary.status).label}
            </span>
            <span className="badge badge-purple">{profileTitle(selectedSummary.profile)}</span>
            <span className="badge">v{selectedSummary.version}</span>
            {selectedSummary.score !== null && (
              <span className="badge badge-blue">
                <Icon name="trendingUp" size={12} /> score {selectedSummary.score}
              </span>
            )}
          </div>
        )}
      </div>

      {selectedSummary && selectedSummary.status !== 'published' && (
        <div className="alert alert-warning mb-16 student-preview-note">
          <Icon name="info" size={16} />
          <span>
            You are previewing a <b>draft</b> timetable — students only see the published version.
          </span>
        </div>
      )}

      {!schedulesLoading && schedules.length === 0 ? (
        <div className="card empty-state">
          <span className="empty-icon">
            <Icon name="calendar" size={26} />
          </span>
          <h3>No timetable published yet</h3>
          <p>Once an admin generates and publishes a timetable, it will appear here.</p>
          <Link to="/generate" className="btn btn-primary mt-16">
            <Icon name="sparkles" size={15} /> Generate a timetable
          </Link>
        </div>
      ) : scheduleLoading || !schedule ? (
        <div className="card">
          <SkeletonLine width="100%" height={84} />
          <SkeletonLine width="100%" height={84} style={{ marginTop: 10 }} />
          <SkeletonLine width="100%" height={84} style={{ marginTop: 10 }} />
        </div>
      ) : (
        <>
          {entriesByDay.size > 0 && (
            <div className="student-day-chips" role="group" aria-label="Filter by day">
              <button
                type="button"
                className={`day-chip ${dayFilter === null ? 'active' : ''}`}
                aria-pressed={dayFilter === null}
                onClick={() => setDayFilter(null)}
              >
                All days
                <span className="chip-count">
                  {Array.from(entriesByDay.values()).reduce((n, e) => n + e.length, 0)}
                </span>
              </button>
              {days.map((day) => {
                const count = entriesByDay.get(day)?.length ?? 0;
                return (
                  <button
                    key={day}
                    type="button"
                    className={`day-chip ${dayFilter === day ? 'active' : ''} ${
                      count === 0 ? 'is-free' : ''
                    }`}
                    aria-pressed={dayFilter === day}
                    onClick={() => setDayFilter(day)}
                  >
                    {day}
                    <span className="chip-count">{count}</span>
                  </button>
                );
              })}
            </div>
          )}

          {entriesByDay.size === 0 && (
            <div className="alert">
              <div className="alert-title">
                <Icon name="info" size={16} /> No classes found
              </div>
              No classes found for this division in the selected timetable.
            </div>
          )}

          {entriesByDay.size > 0 && selectedDay && !entriesByDay.has(selectedDay) && (
            <div className="card empty-state">
              <span className="empty-icon">
                <Icon name="cap" size={24} />
              </span>
              <h3>No classes on {selectedDay}</h3>
              <p>Enjoy the free day — pick another day or view all days.</p>
              <button type="button" className="btn btn-sm mt-16" onClick={() => setDayFilter(null)}>
                Show all days
              </button>
            </div>
          )}

          {visibleDays.map((day) => {
            const entries = entriesByDay.get(day);
            if (!entries) return null;
            return (
              <div className="day-card" key={day}>
                <div className="day-card-head">
                  <h3>
                    <span className="day-pill">{day}</span>
                    <span>{entries.length} class{entries.length === 1 ? '' : 'es'}</span>
                  </h3>
                  <span className="faint">Periods {entries[0]?.period}–{entries[entries.length - 1]?.period}</span>
                </div>
                {entries.map((e) => (
                  <div className="student-row" key={`${day}-${e.period}-${e.title}`}>
                    <div className="time">
                      <b>
                        P{e.period}
                        {e.duration > 1 ? `–${e.period + e.duration - 1}` : ''}
                      </b>
                      <small>{periodTime(dataset, e.period)}</small>
                    </div>
                    <div className="what">
                      <b>{e.title}</b>
                      {e.batch && (
                        <span className="badge student-batch">Batch {e.batch}</span>
                      )}
                      {(e.faculty || e.room) && (
                        <div className="student-meta">
                          {e.faculty && (
                            <span>
                              <Icon name="user" size={13} /> {e.faculty}
                            </span>
                          )}
                          {e.room && (
                            <span>
                              <Icon name="mapPin" size={13} /> {e.room}
                            </span>
                          )}
                        </div>
                      )}
                      {e.options && (
                        <>
                          <span className="badge badge-amber student-batch">Choose one</span>
                          <ul className="student-options">
                            {e.options.map((o, i) => (
                              <li key={i}>
                                <b>{o.subject}</b>
                                <span>
                                  {o.room}
                                  {o.faculty ? ` · ${o.faculty}` : ''}
                                </span>
                              </li>
                            ))}
                          </ul>
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            );
          })}
        </>
      )}
    </div>
  );
}
