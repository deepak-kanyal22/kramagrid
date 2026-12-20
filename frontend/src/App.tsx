import { useEffect, useState } from 'react';
import { Link, NavLink, Route, Routes } from 'react-router-dom';
import { AUTH_REQUIRED_EVENT, getApiToken, setApiToken } from './api';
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
  const [token, setToken] = useState(() => getApiToken() ?? '');
  const [tokenDraft, setTokenDraft] = useState('');
  const [tokenOpen, setTokenOpen] = useState(false);

  useEffect(() => {
    const onAuthRequired = () => {
      setTokenDraft(token);
      setTokenOpen(true);
    };
    window.addEventListener(AUTH_REQUIRED_EVENT, onAuthRequired);
    return () => window.removeEventListener(AUTH_REQUIRED_EVENT, onAuthRequired);
  }, [token]);

  function openTokenDialog() {
    setTokenDraft(token);
    setTokenOpen(true);
  }

  function saveToken() {
    const next = tokenDraft.trim();
    setApiToken(next || null);
    setToken(next);
    setTokenOpen(false);
  }

  function clearToken() {
    setApiToken(null);
    setToken('');
    setTokenDraft('');
    setTokenOpen(false);
  }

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
            <button
              type="button"
              className={`token-btn ${token ? 'token-set' : ''}`}
              onClick={openTokenDialog}
              title={
                token
                  ? 'API token is set for this browser tab'
                  : 'Set X-API-Key if the server requires an API token'
              }
            >
              {token ? 'API token ✓' : 'API token'}
            </button>
          </div>
        </div>
      </nav>

      {tokenOpen && (
        <div
          className="modal-backdrop"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setTokenOpen(false);
          }}
        >
          <div
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="api-token-title"
          >
            <h3 id="api-token-title">API token</h3>
            <p className="muted" style={{ fontSize: '0.86rem' }}>
              If the server runs with <code>KRAMAGRID_API_TOKEN</code>, enter it here. It stays
              in this browser tab and is sent as the <code>X-API-Key</code> header.
            </p>
            <input
              type="password"
              autoFocus
              value={tokenDraft}
              onChange={(e) => setTokenDraft(e.target.value)}
              placeholder="Enter API token"
              aria-label="API token"
              onKeyDown={(e) => {
                if (e.key === 'Enter') saveToken();
                if (e.key === 'Escape') setTokenOpen(false);
              }}
            />
            <div className="row mt-16">
              <button type="button" className="btn btn-primary btn-sm" onClick={saveToken}>
                Save token
              </button>
              <button type="button" className="btn btn-sm" onClick={clearToken}>
                Clear
              </button>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setTokenOpen(false)}
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}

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
