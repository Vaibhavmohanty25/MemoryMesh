import "@fontsource-variable/dm-sans";
import "@fontsource-variable/manrope";
import {
  Activity,
  ArrowUpRight,
  BookOpen,
  CircleHelp,
  Clock3,
  GitFork,
  LayoutDashboard,
  Menu,
  Network,
  Plus,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  X,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  api,
  errorMessage,
  loadDemo,
  type Claim,
  type DependencyStatus,
  type Dispute,
} from "./api";
import {
  ClaimDetails,
  DisputesView,
  GraphView,
  Notice,
  Overview,
  Playground,
  Timeline,
} from "./views";
import "./styles.css";

const nav = [
  {
    id: "overview",
    label: "Overview",
    title: "Memory overview",
    desc: "Trace what your agents know, where it came from, and what changed.",
    icon: LayoutDashboard,
  },
  {
    id: "timeline",
    label: "Timeline",
    title: "Memory timeline",
    desc: "See what applied on a specific date and inspect the original evidence.",
    icon: Clock3,
  },
  {
    id: "graph",
    label: "Knowledge graph",
    title: "Knowledge graph",
    desc: "Follow relationships between entities, claims, evidence, and dependencies.",
    icon: Network,
  },
  {
    id: "disputes",
    label: "Disputes",
    title: "Dispute inspector",
    desc: "Compare conflicting claims and review the decisions behind their history.",
    icon: ShieldAlert,
  },
  {
    id: "playground",
    label: "Playground",
    title: "Playground",
    desc: "Turn notes into claim drafts or ask a question with cited evidence.",
    icon: Sparkles,
  },
] as const;
type View = (typeof nav)[number]["id"];
const currentView = (): View =>
  nav.find((item) => item.id === location.hash.replace(/^#\/?/, ""))?.id ??
  "overview";

function App() {
  const [view, setView] = useState<View>(currentView);
  const [claims, setClaims] = useState<Claim[]>([]);
  const [disputes, setDisputes] = useState<Dispute[]>([]);
  const [selectedDispute, setSelectedDispute] = useState("");
  const [connected, setConnected] = useState<boolean | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [demoBusy, setDemoBusy] = useState(false);
  const [demoFocus, setDemoFocus] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [drawer, setDrawer] = useState<Claim | null>(null);
  const [drawerStatus, setDrawerStatus] = useState<DependencyStatus | null>(
    null,
  );
  const [drawerError, setDrawerError] = useState("");
  const [mobile, setMobile] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = nav.find((item) => item.id === view)!;
  const demoEntity =
    demoFocus ||
    (claims.some((claim) => claim.entity === "Demo · Orion API")
      ? "Demo · Orion API"
      : "");

  const refresh = useCallback(async () => {
    setRefreshing(true);
    setError("");
    try {
      const [, data, recorded] = await Promise.all([
        api.ready(),
        api.claims({ limit: 40 }),
        api.disputes({ limit: 20 }),
      ]);
      setConnected(true);
      setClaims(data);
      setDisputes(recorded);
    } catch (err) {
      setConnected(false);
      setError(errorMessage(err));
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    const update = () => {
      setView(currentView());
      setMobile(false);
    };
    window.addEventListener("hashchange", update);
    void refresh();
    return () => window.removeEventListener("hashchange", update);
  }, [refresh]);

  const navigate = (next: View) => {
    location.hash = `/${next}`;
    setView(next);
    setMobile(false);
    window.scrollTo(0, 0);
  };
  const inspectDispute = (id: string) => {
    setSelectedDispute(id);
    navigate("disputes");
  };

  async function demo() {
    setDemoBusy(true);
    setMessage("");
    setError("");
    try {
      const entity = await loadDemo();
      setDemoFocus(entity);
      await refresh();
      setMessage(
        "Orion demo is ready. Explore the migration and its unresolved report.",
      );
      navigate("overview");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDemoBusy(false);
    }
  }

  useEffect(() => {
    if (!drawer) return;
    if (dialog.current && !dialog.current.open) dialog.current.showModal();
    let current = true;
    setDrawerStatus(null);
    setDrawerError("");
    api
      .dependencies(drawer.claim_id)
      .then((value) => {
        if (current) setDrawerStatus(value);
      })
      .catch((err) => {
        if (current) setDrawerError(errorMessage(err));
      });
    return () => {
      current = false;
    };
  }, [drawer]);

  const closeDrawer = () => {
    dialog.current?.close();
    setDrawer(null);
  };
  const followDependency = async (id: string) => {
    try {
      setDrawer(await api.claim(id));
    } catch (err) {
      setDrawerError(errorMessage(err));
    }
  };

  return (
    <div className="app-shell">
      {mobile && (
        <button
          className="sidebar-overlay"
          aria-label="Close navigation"
          onClick={() => setMobile(false)}
        />
      )}
      <aside className={`sidebar${mobile ? " show" : ""}`}>
        <a
          className="brand"
          href="#/overview"
          onClick={() => navigate("overview")}
        >
          <div className="brand-icon">
            <GitFork size={23} strokeWidth={2.2} />
          </div>
          <div>
            <strong>MemoryMesh</strong>
            <span>Knowledge workspace</span>
          </div>
        </a>
        <div className="side-nav">
          <span className="nav-label">Workspace</span>
          <nav aria-label="Workspace">
            {nav.map(({ id, label, icon: Icon }) => (
              <a
                key={id}
                href={`#/${id}`}
                onClick={() => navigate(id)}
                aria-current={view === id ? "page" : undefined}
              >
                <Icon size={18} strokeWidth={1.85} />
                {label}
                {view === id && <i />}
              </a>
            ))}
          </nav>
        </div>
        <div className="side-footer">
          <a href="/docs" target="_blank" rel="noreferrer">
            <BookOpen size={17} /> API reference{" "}
            <ArrowUpRight size={13} className="external" />
          </a>
          <div className="workspace-status">
            <div>
              <Activity size={15} />
            </div>
            <span>
              <strong>Local workspace</strong>
              <small>MemoryMesh dashboard</small>
            </span>
          </div>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <div className="row">
            <button
              className="icon-btn mobile-toggle"
              aria-label="Open navigation"
              onClick={() => setMobile(!mobile)}
            >
              <Menu size={21} />
            </button>
            <div className="breadcrumbs">
              <span>Workspace</span>
              <b>/</b>
              <strong>{heading.label}</strong>
            </div>
          </div>
          <div className="row top-actions">
            <span className={`live${connected === false ? " offline" : ""}`}>
              <i />
              {connected === null
                ? "Connecting"
                : connected
                  ? "API connected"
                  : "API unavailable"}
            </span>
            <button
              className="icon-btn"
              aria-label="Refresh workspace"
              title="Refresh workspace"
              onClick={() => void refresh()}
              disabled={refreshing}
            >
              <RefreshCw size={17} className={refreshing ? "spin" : ""} />
            </button>
            <a
              className="icon-btn help"
              href="/docs"
              title="Open API documentation"
              aria-label="Open API documentation"
              target="_blank"
              rel="noreferrer"
            >
              <CircleHelp size={19} />
            </a>
          </div>
        </header>

        <main className="content">
          <div className="page-heading">
            <div>
              <h1>{heading.title}</h1>
              <p>{heading.desc}</p>
            </div>
            <div className="heading-actions">
              <button
                className="btn secondary"
                disabled={demoBusy || connected === false}
                onClick={() => void demo()}
              >
                <Sparkles size={16} /> {demoBusy ? "Loading demo…" : "Run demo"}
              </button>
              {view !== "playground" && (
                <button
                  className="btn primary"
                  onClick={() => navigate("playground")}
                >
                  <Plus size={18} /> Open playground
                </button>
              )}
            </div>
          </div>
          {error && <Notice error>{error}</Notice>}
          {message && (
            <div className="announcement">
              <Notice>{message}</Notice>
              <button
                className="icon-btn"
                aria-label="Dismiss message"
                onClick={() => setMessage("")}
              >
                <X size={16} />
              </button>
            </div>
          )}
          {view === "overview" && (
            <Overview
              claims={claims}
              disputes={disputes}
              onNavigate={navigate}
              onOpen={setDrawer}
              onDispute={inspectDispute}
            />
          )}
          {view === "timeline" && (
            <Timeline onOpen={setDrawer} initialEntity={demoFocus} />
          )}
          {view === "graph" && (
            <GraphView
              claims={claims}
              disputes={disputes}
              onOpen={setDrawer}
              initialEntity={demoFocus}
            />
          )}
          {view === "disputes" && (
            <DisputesView
              disputes={disputes}
              selectedId={selectedDispute}
              onSelect={setSelectedDispute}
              onOpen={setDrawer}
              onRefresh={refresh}
            />
          )}
          {view === "playground" && (
            <Playground
              onOpen={setDrawer}
              onRefresh={refresh}
              onDispute={inspectDispute}
              demoEntity={demoEntity}
            />
          )}
        </main>
      </div>

      <dialog
        ref={dialog}
        className="claim-dialog"
        aria-labelledby="claim-dialog-title"
        onClose={() => setDrawer(null)}
        onClick={(event) => {
          if (
            event.target === event.currentTarget &&
            event.clientX < event.currentTarget.getBoundingClientRect().left
          )
            closeDrawer();
        }}
      >
        {drawer && (
          <>
            <header className="panel-heading">
              <div>
                <h2 id="claim-dialog-title">{drawer.entity}</h2>
                <p>Claim details</p>
              </div>
              <button
                className="icon-btn"
                onClick={closeDrawer}
                aria-label="Close claim details"
              >
                <X size={21} />
              </button>
            </header>
            <div className="panel-body">
              <ClaimDetails
                claim={drawer}
                statuses={drawerStatus}
                lookup={(id) => void followDependency(id)}
              />
              {drawerError && <Notice error>{drawerError}</Notice>}
            </div>
          </>
        )}
      </dialog>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
