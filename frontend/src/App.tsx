import { useEffect, useState } from 'react';
import { Link, NavLink, Route, Routes, useLocation } from 'react-router-dom';
import { AUTH_REQUIRED_EVENT, getApiToken, setApiToken } from './api';
import { Icon, type IconName } from './components/Icons';
import { ToastProvider } from './components/Toast';
import DashboardPage from './pages/DashboardPage';
import DataPage from './pages/DataPage';
import GeneratePage from './pages/GeneratePage';
import SchedulePage from './pages/SchedulePage';
import SchedulesPage from './pages/SchedulesPage';
import StudentPage from './pages/StudentPage';

const NAV_ITEMS: { to: string; label: string; icon: IconName; end?: boolean }[] = [
  { to: '/', label: 'Dashboard', icon: 'dashboard', end: true },
  { to: '/generate', label: 'Generate', icon: 'sparkles' },
  { to: '/schedules', label: 'Schedules', icon: 'calendar' },
  { to: '/data', label: 'Dataset', icon: 'database' },
  { to: '/student', label: 'Student', icon: 'cap' },
];

function NotFound() {
  return (
    <div className="empty empty-state">
      <span className="empty-icon">
        <Icon name="inbox" size={26} />
      </span>
      <h2>404 — page not found</h2>
      <p className="mt-8">The page you are looking for does not exist or has moved.</p>
      <Link to="/" className="btn btn-primary mt-16">
        <Icon name="arrowLeft" size={16} /> Back to dashboard
      </Link>
    </div>
  );
}

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'auto' });
  }, [pathname]);
  return null;
}

function AppShell() {
  const location = useLocation();
  const [token, setToken] = useState(() => getApiToken() ?? '');
  const [tokenDraft, setTokenDraft] = useState('');
  const [tokenOpen, setTokenOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    setMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    const onAuthRequired = () => {
      setTokenDraft(token);
      setTokenOpen(true);
    };
    window.addEventListener(AUTH_REQUIRED_EVENT, onAuthRequired);
    return () => window.removeEventListener(AUTH_REQUIRED_EVENT, onAuthRequired);
  }, [token]);

  useEffect(() => {
    if (!tokenOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setTokenOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [tokenOpen]);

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
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <nav className="nav" aria-label="Primary">
        <div className="container nav-inner">
          <Link to="/" className="brand">
            <span className="brand-mark" aria-hidden>
              ▦
            </span>
            <span>
              Krama<span>Grid</span>
            </span>
          </Link>
          <div className="nav-right">
            <div className={`nav-links ${menuOpen ? 'open' : ''}`} id="primary-nav">
              {NAV_ITEMS.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  onClick={() => setMenuOpen(false)}
                >
                  <Icon name={item.icon} size={16} />
                  <span>{item.label}</span>
                </NavLink>
              ))}
            </div>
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
              <Icon name={token ? 'shield' : 'key'} size={15} />
              <span className="token-label">{token ? 'API token set' : 'API token'}</span>
            </button>
            <button
              type="button"
              className="nav-toggle"
              aria-label={menuOpen ? 'Close navigation menu' : 'Open navigation menu'}
              aria-expanded={menuOpen}
              aria-controls="primary-nav"
              onClick={() => setMenuOpen((v) => !v)}
            >
              <Icon name={menuOpen ? 'x' : 'menu'} size={20} />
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
            <div className="modal-head">
              <span className="modal-icon" aria-hidden>
                <Icon name="key" size={18} />
              </span>
              <div>
                <h3 id="api-token-title">API token</h3>
                <p className="muted modal-sub">
                  Optional — only needed when the server runs with an API token enabled.
                </p>
              </div>
            </div>
            <p className="muted modal-copy">
              Enter the token configured in <code>KRAMAGRID_API_TOKEN</code>. It stays in this
              browser tab and is sent as the <code>X-API-Key</code> header.
            </p>
            <label className="modal-field">
              <span>Token</span>
              <input
                type="password"
                autoFocus
                value={tokenDraft}
                onChange={(e) => setTokenDraft(e.target.value)}
                placeholder="Enter API token"
                aria-label="API token"
                onKeyDown={(e) => {
                  if (e.key === 'Enter') saveToken();
                }}
              />
            </label>
            <div className="row mt-16 modal-actions">
              <button type="button" className="btn btn-primary btn-sm" onClick={saveToken}>
                <Icon name="check" size={15} /> Save token
              </button>
              {token && (
                <button type="button" className="btn btn-sm" onClick={clearToken}>
                  Clear
                </button>
              )}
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

      <main id="main-content" className="container main">
        <div key={location.pathname} className="page-enter">
          <Routes>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/generate" element={<GeneratePage />} />
            <Route path="/schedules" element={<SchedulesPage />} />
            <Route path="/schedule/:id" element={<SchedulePage />} />
            <Route path="/data" element={<DataPage />} />
            <Route path="/student" element={<StudentPage />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        </div>
      </main>

      <footer className="footer">
        <div className="container footer-inner">
          <span className="footer-brand">
            <span className="brand-mark brand-mark-sm" aria-hidden>
              ▦
            </span>
            KramaGrid — NEP 2020 aligned smart classroom &amp; timetable scheduler
          </span>
          <span className="footer-tech">SIH25028 / SIH25091 · OR-Tools CP-SAT · FastAPI · React</span>
        </div>
      </footer>
    </div>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <ScrollToTop />
      <AppShell />
    </ToastProvider>
  );
}
