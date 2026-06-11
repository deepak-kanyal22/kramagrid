// Domain types shared with the KramaGrid backend API.

export interface UnavailableSlot {
  day: string;
  period: number;
}

export interface Batch {
  id: string;
  size: number;
}

export interface Room {
  id: string;
  name: string;
  kind: 'classroom' | 'lab';
  capacity: number;
  tags: string[];
}

export interface Faculty {
  id: string;
  name: string;
  department: string;
  max_per_week: number;
  max_per_day: number;
  unavailable: UnavailableSlot[];
  tags: string[];
}

export interface Division {
  id: string;
  name: string;
  department: string;
  year: number;
  size: number;
  batches: Batch[];
}

export interface Course {
  id: string;
  subject: string;
  division_id: string;
  faculty_id: string;
  kind: 'lecture' | 'lab';
  duration: number;
  sessions_per_week: number;
  batch: string | null;
  room_kind: 'classroom' | 'lab';
  room_tag: string | null;
}

export interface BasketOption {
  id: string;
  subject: string;
  faculty_id: string;
  room_kind: 'classroom' | 'lab';
  room_tag: string | null;
}

export interface Basket {
  id: string;
  name: string;
  kind: 'MDC' | 'AEC' | 'VAC';
  sessions_per_week: number;
  duration: number;
  options: BasketOption[];
}

export interface FixedClass {
  id: string;
  title: string;
  division_id: string | null;
  faculty_id: string | null;
  day: string;
  period: number;
  duration: number;
  room_id: string | null;
}

export interface TimeGrid {
  days: string[];
  periods_per_day: number;
  lunch_after: number;
  period_labels: string[];
  lunch_label: string;
}

export interface Constraints {
  max_consecutive_periods: number;
  max_faculty_periods_per_day: number;
  elective_rooms_shared: boolean;
}

export interface Dataset {
  college: string;
  semester: string;
  grid: TimeGrid;
  rooms: Room[];
  faculty: Faculty[];
  divisions: Division[];
  courses: Course[];
  baskets: Basket[];
  fixed_classes: FixedClass[];
  constraints: Constraints;
}

export interface Issue {
  severity: 'error' | 'warning' | 'info';
  code: string;
  message: string;
  entity: string | null;
}

export interface FeasibilityReport {
  feasible: boolean;
  errors: Issue[];
  warnings: Issue[];
  demand: Record<string, unknown>;
  capacity: Record<string, unknown>;
}

export interface Assignment {
  id: string;
  source: 'core' | 'elective' | 'fixed';
  subject: string;
  kind: string;
  day: string;
  period: number;
  duration: number;
  division_id: string | null;
  batch: string | null;
  faculty_id: string | null;
  faculty_name: string | null;
  room_id: string | null;
  room_name: string | null;
  course_id: string | null;
  basket_id: string | null;
  option_id: string | null;
  session_index: number;
}

export interface Violation {
  severity: 'error' | 'warning' | 'info';
  code: string;
  message: string;
  assignment_id: string | null;
  day: string | null;
  period: number | null;
}

export interface ScheduleMetrics {
  total_blocks: number;
  teaching_periods: number;
  room_utilization_pct: number;
  campus_utilization_pct: number;
  classroom_utilization_pct: number;
  lab_utilization_pct: number;
  student_gaps: number;
  late_periods: number;
  faculty_gaps: number;
  rooms_used: number;
  active_days_avg: number;
  faculty_load_spread: number;
  consecutive_breaches: number;
  score: number;
}

export interface Timetable {
  id: string;
  name: string;
  profile: string;
  created_at: string;
  assignments: Assignment[];
  metrics: ScheduleMetrics | null;
  status: 'draft' | 'published' | 'archived';
  version: number;
}

export interface ScheduleSummary {
  id: string;
  name: string;
  profile: string;
  created_at: string;
  status: string;
  version: number;
  score: number | null;
  metrics: ScheduleMetrics | null;
}

export interface GenerateResponse {
  variants: Timetable[];
  diagnostics: FeasibilityReport;
}

export interface MoveResponse {
  valid: boolean;
  violations: Violation[];
  schedule: Timetable | null;
}

export interface ProfileMeta {
  id: string;
  label: string;
  description: string;
}

export interface MetaResponse {
  profiles: ProfileMeta[];
}

export interface VerifyResponse {
  valid: boolean;
  violations: Violation[];
}

export interface Placement {
  day: string;
  period: number;
  room_id: string;
  room_name: string | null;
}

export interface WhereCanThisGoResponse {
  assignment_id: string;
  placements: Placement[];
}

export interface SubstituteCandidate {
  faculty_id: string;
  name: string;
  department: string;
  reasons: string[];
  weekly_load: number;
  max_per_week: number;
  daily_load: number;
  daily_limit: number;
}

export interface SubstituteResponse {
  assignment_id: string;
  subject: string;
  day: string;
  period: number;
  faculty_id: string;
  faculty_name: string;
  candidates: SubstituteCandidate[];
}

export interface VersionSummary {
  schedule_id: string;
  version: number;
  name: string;
  profile: string;
  created_at: string;
  status: string;
  score: number | null;
  saved_at: string;
}
