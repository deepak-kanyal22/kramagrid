import { Link, NavLink, Route, Routes } from 'react-router-dom';
import DashboardPage from './pages/DashboardPage';
import DataPage from './pages/DataPage';
import GeneratePage from './pages/GeneratePage';
import SchedulePage from './pages/SchedulePage';
import SchedulesPage from './pages/SchedulesPage';
import StudentPage from './pages/StudentPage';

function NotFound() {
  return (
    <div className="empty">
      <h2>404 — page not found</h2>
      <p className="mt-8">
        <Link to="/">Back to dashboard</Link>
      </p>
    </div>
  );
}

export default function App() {
  return (
    <div className="app-shell">
      <nav className="nav">
        <div className="container nav-inner">
          <Link to="/" className="brand">
            <span className="brand-mark" aria-hidden>
              ▦
            </span>
            <span>
              Krama<span>Grid</span>
            </span>
          </Link>
          <div className="nav-links">
            <NavLink to="/" end>
              Dashboard
            </NavLink>
            <NavLink to="/generate">Generate</NavLink>
            <NavLink to="/schedules">Schedules</NavLink>
            <NavLink to="/data">Dataset</NavLink>
            <NavLink to="/student">Student</NavLink>
          </div>
        </div>
      </nav>

      <main className="container main">
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/generate" element={<GeneratePage />} />
          <Route path="/schedules" element={<SchedulesPage />} />
          <Route path="/schedule/:id" element={<SchedulePage />} />
          <Route path="/data" element={<DataPage />} />
          <Route path="/student" element={<StudentPage />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>

      <footer className="footer">
        <div className="container footer-inner">
          <span>KramaGrid — NEP 2020 aligned smart classroom &amp; timetable scheduler</span>
          <span>SIH25028 / SIH25091 · OR-Tools CP-SAT · FastAPI · React</span>
        </div>
      </footer>
    </div>
  );
}
