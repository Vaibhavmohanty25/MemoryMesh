import {
  ArrowDown,
  ArrowRight,
  Boxes,
  Check,
  ChevronRight,
  Clock3,
  Database,
  FileText,
  Filter,
  GitFork,
  GitMerge,
  Layers3,
  Link2,
  ListFilter,
  Search,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import {
  useEffect,
  useMemo,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import {
  api,
  claimStatus,
  errorMessage,
  fieldLabel,
  shortDate,
  timestamp,
  type Answer,
  type Claim,
  type Comparison,
  type Dependency,
  type DependencyStatus,
  type Dispute,
  type Draft,
  type Extracted,
  type Filters,
  type Impact,
} from "./api";
import { ClaimGraph } from "./graph";

export function Pill({ label }: { label: string }) {
  return (
    <span className={`pill pill-${label.toLowerCase().replaceAll(" ", "-")}`}>
      <i />
      {label}
    </span>
  );
}

export function Empty({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty">
      <div className="empty-icon">
        <Layers3 size={22} />
      </div>
      <strong>{title}</strong>
      {children && <p>{children}</p>}
    </div>
  );
}

export function Notice({
  children,
  error,
}: {
  children: ReactNode;
  error?: boolean;
}) {
  return (
    <div
      className={`notice${error ? " error" : ""}`}
      role={error ? "alert" : "status"}
    >
      {children}
    </div>
  );
}

export function GraphLegend() {
  return (
    <div className="legend">
      <span>
        <i className="entity" /> Entity
      </span>
      <span>
        <i className="claim" /> Claim
      </span>
      <span>
        <i className="historical" /> Historical
      </span>
      <span>
        <i className="source" /> Source
      </span>
      <span>
        <b /> Open dispute
      </span>
      <span>
        <b className="dependency" /> Dependency
      </span>
    </div>
  );
}

export function ClaimTable({
  claims,
  onOpen,
  asOf,
}: {
  claims: Claim[];
  onOpen: (claim: Claim) => void;
  asOf?: string;
}) {
  if (!claims.length)
    return (
      <Empty title="No claims found">
        Try another filter or add a claim in the playground.
      </Empty>
    );
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Claim</th>
            <th>Context</th>
            <th>Source</th>
            <th>Valid from</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {claims.map((claim) => (
            <tr key={claim.claim_id}>
              <td>
                <button className="claim-link" onClick={() => onOpen(claim)}>
                  {claim.entity}
                  <small>
                    {fieldLabel(claim.predicate)} · {claim.value}
                  </small>
                </button>
              </td>
              <td>{claim.context ?? "Unspecified"}</td>
              <td>
                <span className="source-cell">
                  <FileText size={15} />
                  {claim.source.name}
                </span>
              </td>
              <td>{shortDate(claim.valid_from)}</td>
              <td>
                <Pill label={claimStatus(claim, asOf ? Date.parse(asOf) : undefined)} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ClaimCard({ claim }: { claim: Claim }) {
  return (
    <div className="claim-card">
      <div className="row between">
        <span className="muted">{fieldLabel(claim.predicate)}</span>
        <Pill label={claimStatus(claim)} />
      </div>
      <strong className="claim-value">{claim.value}</strong>
      <span>
        {claim.entity} · {claim.context ?? "Unspecified context"}
      </span>
      <div className="valid-range">
        <Clock3 size={15} />
        {shortDate(claim.valid_from)} <ArrowRight size={13} />{" "}
        {shortDate(claim.valid_to)}
      </div>
      <div className="evidence">
        <strong>
          <FileText size={15} /> {claim.source.name}
        </strong>
        {claim.source.evidence && <p>{claim.source.evidence}</p>}
      </div>
    </div>
  );
}

function claimIds(claims: Claim[]) {
  return [...new Map(claims.map((claim) => [claim.claim_id, claim])).values()];
}

export function Overview({
  claims,
  disputes,
  onNavigate,
  onOpen,
  onDispute,
}: {
  claims: Claim[];
  disputes: Dispute[];
  onNavigate: (view: "timeline" | "graph" | "disputes") => void;
  onOpen: (claim: Claim) => void;
  onDispute: (id: string) => void;
}) {
  const open = disputes.filter((dispute) => !dispute.resolution);
  const done = disputes.filter((dispute) => dispute.resolution);
  const focus =
    disputes.find((dispute) => dispute.claims[0].entity === "Demo · Orion API")
      ?.claims[0].entity ??
    disputes[0]?.claims[0].entity ??
    claims[0]?.entity;
  const graphClaims = useMemo(
    () =>
      claimIds([
        ...claims.filter((claim) => claim.entity === focus),
        ...disputes
          .filter((dispute) => dispute.claims[0].entity === focus)
          .flatMap((dispute) => dispute.claims),
      ]).slice(0, 5),
    [claims, disputes, focus],
  );
  const metrics = [
    {
      label: "Recent claims",
      value: claims.length,
      icon: Database,
      style: "green",
      note: "Up to 40 latest claims",
    },
    {
      label: "Entities in view",
      value: new Set(claims.map((claim) => claim.entity)).size,
      icon: Boxes,
      style: "violet",
      note: "Across recent claims",
    },
    {
      label: "Open disputes",
      value: open.length,
      icon: ShieldAlert,
      style: "orange",
      note: "In the latest 20 disputes",
    },
    {
      label: "Resolved disputes",
      value: done.length,
      icon: GitMerge,
      style: "mint",
      note: "In the latest 20 disputes",
    },
  ];
  return (
    <>
      <div className="metrics">
        {metrics.map(({ label, value, icon: Icon, style, note }) => (
          <article className="metric" key={label}>
            <div className="row between">
              <span>{label}</span>
              <i className={`metric-icon ${style}`}>
                <Icon size={18} strokeWidth={1.85} />
              </i>
            </div>
            <strong>{String(value).padStart(2, "0")}</strong>
            <small>{note}</small>
          </article>
        ))}
      </div>
      <div className="overview-grid">
        <section className="panel">
          <header className="panel-heading">
            <div>
              <h2>Knowledge graph</h2>
              <p>
                {focus
                  ? `Recent claims for ${focus}`
                  : "Explore claims and their evidence"}
              </p>
            </div>
            <button
              className="btn secondary small"
              onClick={() => onNavigate("graph")}
            >
              Explore graph <ArrowRight size={14} />
            </button>
          </header>
          {graphClaims.length ? (
            <ClaimGraph
              claims={graphClaims}
              disputes={disputes}
              onSelect={onOpen}
              compact
            />
          ) : (
            <Empty title="The graph is empty">
              Load the demo to explore claims, sources, and disputes.
            </Empty>
          )}
          <GraphLegend />
        </section>
        <section className="panel activity">
          <header className="panel-heading">
            <div>
              <h2>Dispute activity</h2>
              <p>Recent reviews and decisions</p>
            </div>
            <button
              className="icon-btn"
              title="Open disputes"
              aria-label="Open disputes"
              onClick={() => onNavigate("disputes")}
            >
              <ArrowRight size={18} />
            </button>
          </header>
          {!disputes.length && <Empty title="No recorded disputes" />}
          <div className="activity-list">
            {disputes.slice(0, 4).map((dispute) => (
              <button
                className="activity-item"
                key={dispute.dispute_id}
                onClick={() => onDispute(dispute.dispute_id)}
              >
                <i
                  className={`metric-icon ${dispute.resolution ? "mint" : "orange"}`}
                >
                  {dispute.resolution ? (
                    <GitMerge size={17} />
                  ) : (
                    <ShieldAlert size={17} />
                  )}
                </i>
                <span>
                  <strong>
                    {dispute.resolution
                      ? "Resolution recorded"
                      : "Dispute opened"}
                  </strong>
                  <small>
                    {dispute.claims[0].entity} ·{" "}
                    {dispute.claims.map((claim) => claim.value).join(" / ")}
                  </small>
                </span>
                <ChevronRight size={15} className="muted" />
              </button>
            ))}
          </div>
        </section>
      </div>
      <section className="panel claims-section">
        <header className="panel-heading">
          <div>
            <h2>Recent claims</h2>
            <p>Latest entries and their source evidence</p>
          </div>
          <button
            className="btn secondary small"
            onClick={() => onNavigate("timeline")}
          >
            Open timeline <ArrowRight size={14} />
          </button>
        </header>
        <ClaimTable claims={claims.slice(0, 5)} onOpen={onOpen} />
      </section>
    </>
  );
}

export function Timeline({
  onOpen,
  initialEntity,
}: {
  onOpen: (claim: Claim) => void;
  initialEntity: string;
}) {
  const [form, setForm] = useState({
    entity: initialEntity,
    context: "",
    date: "",
  });
  const [filter, setFilter] = useState<Filters>({ entity: initialEntity });
  const [page, setPage] = useState(0);
  const [claims, setClaims] = useState<Claim[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  useEffect(() => {
    let current = true;
    setBusy(true);
    setError("");
    api
      .claims({ ...filter, limit: 21, offset: page * 20 })
      .then((items) => {
        if (current) setClaims(items);
      })
      .catch((err) => {
        if (current) setError(errorMessage(err));
      })
      .finally(() => {
        if (current) setBusy(false);
      });
    return () => {
      current = false;
    };
  }, [filter, page]);
  const apply = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const entity = String(fields.get("entity") ?? "").trim();
    const context = String(fields.get("context") ?? "").trim();
    const date = String(fields.get("date") ?? "");
    setForm({ entity, context, date });
    setPage(0);
    setFilter({
      entity,
      context,
      as_of: date ? `${date}T00:00:00Z` : undefined,
    });
  };
  return (
    <>
      <form className="panel filter-bar" onSubmit={apply}>
        <label>
          Entity
          <input
            placeholder="Exact entity name"
            name="entity"
            value={form.entity}
            onChange={(e) => setForm({ ...form, entity: e.target.value })}
          />
        </label>
        <label>
          Context
          <input
            placeholder="Any context"
            name="context"
            value={form.context}
            onChange={(e) => setForm({ ...form, context: e.target.value })}
          />
        </label>
        <label>
          As of (UTC)
          <input
            type="date"
            name="date"
            value={form.date}
            onChange={(e) => setForm({ ...form, date: e.target.value })}
          />
        </label>
        <button className="btn primary">
          <Filter size={16} /> Apply filters
        </button>
        <button
          type="button"
          className="btn ghost"
          onClick={() => {
            setForm({ entity: "", context: "", date: "" });
            setFilter({});
            setPage(0);
          }}
        >
          Clear
        </button>
      </form>
      <section className="panel">
        <header className="panel-heading">
          <div>
            <h2>
              {filter.as_of
                ? `Claims as of ${shortDate(filter.as_of)}`
                : "Claim history"}
            </h2>
            <p>Ordered by when MemoryMesh recorded them</p>
          </div>
          <ListFilter size={21} className="muted" />
        </header>
        {error ? (
          <Notice error>{error}</Notice>
        ) : busy ? (
          <Empty title="Loading claim history…" />
        ) : (
          <ClaimTable claims={claims.slice(0, 20)} onOpen={onOpen} asOf={filter.as_of} />
        )}
        <footer className="pagination">
          <span>Page {page + 1}</span>
          <div>
            <button
              className="btn secondary small"
              disabled={busy || !page}
              onClick={() => setPage(page - 1)}
            >
              Previous
            </button>
            <button
              className="btn secondary small"
              disabled={busy || claims.length < 21}
              onClick={() => setPage(page + 1)}
            >
              Next
            </button>
          </div>
        </footer>
      </section>
    </>
  );
}

export function GraphView({
  claims,
  disputes,
  onOpen,
  initialEntity,
}: {
  claims: Claim[];
  disputes: Dispute[];
  onOpen: (claim: Claim) => void;
  initialEntity: string;
}) {
  const entities = [
    ...new Set(
      [...claims, ...disputes.flatMap((dispute) => dispute.claims)].map(
        (claim) => claim.entity,
      ),
    ),
  ].sort();
  const [form, setForm] = useState(initialEntity);
  const [entity, setEntity] = useState(initialEntity);
  const [filtered, setFiltered] = useState<Claim[]>([]);
  const [links, setLinks] = useState<Dependency[]>([]);
  const [graphDisputes, setGraphDisputes] = useState(disputes);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  useEffect(() => {
    let current = true;
    setBusy(true);
    setError("");
    const result = entity
      ? Promise.all([
          api.claims({ entity, limit: 12 }),
          api.disputes({ entity, limit: 20 }),
        ])
      : Promise.resolve([claims.slice(0, 12), disputes] as const);
    result
      .then(async ([items, itemsDisputes]) => {
        const statuses = await Promise.allSettled(
          items.map((claim) => api.dependencies(claim.claim_id)),
        );
        if (!current) return;
        setFiltered(items);
        setGraphDisputes(itemsDisputes);
        setLinks(
          statuses.flatMap((result) =>
            result.status === "fulfilled"
              ? result.value.direct_dependencies
              : [],
          ),
        );
        if (statuses.some((result) => result.status === "rejected"))
          setError("Some dependency links could not be loaded.");
      })
      .catch((err) => {
        if (current) {
          setFiltered([]);
          setError(errorMessage(err));
        }
      })
      .finally(() => {
        if (current) setBusy(false);
      });
    return () => {
      current = false;
    };
  }, [entity, claims, disputes]);
  return (
    <section className="panel">
      <header className="panel-heading">
        <div>
          <h2>Claim network</h2>
          <p>
            Up to 12 recent claims. Select a claim to inspect its evidence and
            dependencies.
          </p>
        </div>
        <form
          className="row graph-filter"
          onSubmit={(event) => {
            event.preventDefault();
            setEntity(form.trim());
          }}
        >
          <input
            aria-label="Graph entity"
            list="graph-entities"
            value={form}
            onChange={(event) => setForm(event.target.value)}
            placeholder="All recent entities"
          />
          <datalist id="graph-entities">
            {entities.map((value) => (
              <option key={value} value={value} />
            ))}
          </datalist>
          <button
            className="btn secondary small"
            aria-label="Apply graph filter"
          >
            <Search size={16} />
          </button>
        </form>
      </header>
      {error && <Notice error>{error}</Notice>}
      {busy ? (
        <Empty title="Loading graph…" />
      ) : filtered.length ? (
        <ClaimGraph
          claims={filtered}
          disputes={graphDisputes}
          dependencies={links}
          onSelect={onOpen}
        />
      ) : (
        <Empty title="No claims to display" />
      )}
      <GraphLegend />
      {filtered.length > 0 && (
        <div className="node-access">
          {filtered.map((claim) => (
            <button
              key={claim.claim_id}
              className="btn secondary small"
              onClick={() => onOpen(claim)}
            >
              {claim.entity} · {claim.value}
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

export function ClaimDetails({
  claim,
  statuses,
  lookup,
}: {
  claim: Claim;
  statuses: DependencyStatus | null;
  lookup: (id: string) => void;
}) {
  return (
    <>
      <ClaimCard claim={claim} />
      <div className="detail-meta">
        <span>Claim ID</span>
        <code>{claim.claim_id}</code>
        <span>Recorded</span>
        <span>{timestamp(claim.recorded_at)}</span>
        {claim.superseded_at && (
          <>
            <span>Superseded</span>
            <span>{timestamp(claim.superseded_at)}</span>
          </>
        )}
      </div>
      {statuses && (
        <div className="depends">
          <div className="row between">
            <h3>
              <Link2 size={16} /> Dependencies
            </h3>
            <Pill label={statuses.status.replaceAll("_", " ")} />
          </div>
          {!statuses.direct_dependencies.length && (
            <p className="muted">This claim has no recorded dependencies.</p>
          )}
          {statuses.direct_dependencies.map((link) => (
            <button
              className="dependency-link"
              key={link.required_claim_id}
              onClick={() => lookup(link.required_claim_id)}
            >
              {link.reason}
              <ArrowRight size={15} />
            </button>
          ))}
          {statuses.flags.map((flag) => (
            <Notice key={flag.resolution.dispute_id}>
              Upstream claim superseded on{" "}
              {shortDate(flag.resolution.effective_at)}.{" "}
              {flag.resolution.reason}
            </Notice>
          ))}
          {statuses.truncated && (
            <p className="muted">The dependency search reached its limit.</p>
          )}
        </div>
      )}
    </>
  );
}

export function DisputesView({
  disputes,
  selectedId,
  onSelect,
  onOpen,
  onRefresh,
}: {
  disputes: Dispute[];
  selectedId: string;
  onSelect: (id: string) => void;
  onOpen: (claim: Claim) => void;
  onRefresh: () => Promise<void>;
}) {
  const [status, setStatus] = useState("All");
  const [requested, setRequested] = useState<{
    id: string;
    result?: Dispute;
    error?: string;
  } | null>(null);
  const listed = disputes.find((item) => item.dispute_id === selectedId);
  useEffect(() => {
    if (!selectedId || listed) return;
    let current = true;
    api
      .dispute(selectedId)
      .then((result) => {
        if (current) setRequested({ id: selectedId, result });
      })
      .catch((error) => {
        if (current)
          setRequested({ id: selectedId, error: errorMessage(error) });
      });
    return () => {
      current = false;
    };
  }, [selectedId, listed, disputes]);
  const explicit =
    listed ?? (requested?.id === selectedId ? requested.result : undefined);
  const activeStatus =
    explicit && status !== "All"
      ? explicit.resolution
        ? "Resolved"
        : "Open"
      : status;
  const visible = disputes.filter(
    (item) =>
      activeStatus === "All" ||
      (activeStatus === "Resolved") === Boolean(item.resolution),
  );
  const selected = selectedId ? explicit : visible[0];
  return (
    <div className="split-view">
      <section className="panel list-panel">
        <header className="panel-heading">
          <div>
            <h2>Recent disputes</h2>
            <p>Showing up to 20 saved disputes</p>
          </div>
          <ShieldAlert size={19} className="muted" />
        </header>
        <div className="tabs small-tabs">
          {["All", "Open", "Resolved"].map((label) => (
            <button
              key={label}
              aria-pressed={activeStatus === label}
              className={activeStatus === label ? "active" : ""}
              onClick={() => {
                setStatus(label);
                onSelect("");
              }}
            >
              {label}
            </button>
          ))}
        </div>
        {visible.length ? (
          <div className="dispute-list">
            {visible.map((item) => (
              <button
                key={item.dispute_id}
                className={`dispute-item${selected?.dispute_id === item.dispute_id ? " selected" : ""}`}
                onClick={() => onSelect(item.dispute_id)}
              >
                <span className="row between">
                  <strong>{item.claims[0].entity}</strong>
                  <Pill label={item.resolution ? "Resolved" : "Open"} />
                </span>
                <small>
                  {item.claims.map((claim) => claim.value).join(" vs ")} ·{" "}
                  {shortDate(item.recorded_at)}
                </small>
              </button>
            ))}
          </div>
        ) : (
          <Empty title="No disputes in this view" />
        )}
      </section>
      {selected ? (
        <DisputeDetails
          key={selected.dispute_id}
          dispute={selected}
          onOpen={onOpen}
          onRefresh={onRefresh}
        />
      ) : (
        <section className="panel">
          {selectedId ? (
            requested?.id === selectedId && requested.error ? (
              <Notice error>{requested.error}</Notice>
            ) : (
              <Empty title="Loading dispute…" />
            )
          ) : (
            <Empty title="Choose a dispute">
              Load the demo or record a conflict from the playground.
            </Empty>
          )}
        </section>
      )}
    </div>
  );
}

function DisputeDetails({
  dispute,
  onOpen,
  onRefresh,
}: {
  dispute: Dispute;
  onOpen: (claim: Claim) => void;
  onRefresh: () => Promise<void>;
}) {
  const [winner, setWinner] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [impact, setImpact] = useState<Impact | null>(null);
  const possible = dispute.claims.filter((claim) => {
    const loser = dispute.claims.find(
      (other) => other.claim_id !== claim.claim_id,
    )!;
    return (
      claim.valid_from &&
      !loser.superseded_at &&
      (!loser.valid_from ||
        Date.parse(loser.valid_from) < Date.parse(claim.valid_from)) &&
      (!loser.valid_to ||
        Date.parse(loser.valid_to) > Date.parse(claim.valid_from))
    );
  });
  const candidate = possible.find((claim) => claim.claim_id === winner);
  useEffect(() => {
    if (!dispute.resolution) return;
    let current = true;
    api
      .impact(dispute.dispute_id)
      .then((value) => {
        if (current) setImpact(value);
      })
      .catch((err) => {
        if (current) setError(errorMessage(err));
      });
    return () => {
      current = false;
    };
  }, [dispute.dispute_id, dispute.resolution]);
  async function save(event: FormEvent) {
    event.preventDefault();
    if (!candidate?.valid_from) return;
    setBusy(true);
    setError("");
    try {
      await api.resolve(
        dispute.dispute_id,
        candidate.claim_id,
        candidate.valid_from,
        reason.trim(),
      );
      await onRefresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="panel">
      <header className="panel-heading">
        <div>
          <h2>{dispute.claims[0].entity}</h2>
          <p>
            {fieldLabel(dispute.claims[0].predicate)} ·{" "}
            {shortDate(dispute.recorded_at)}
          </p>
        </div>
        <Pill label={dispute.resolution ? "Resolved" : "Open"} />
      </header>
      <div className="panel-body">
        <p className="body-intro">{dispute.reason}</p>
        <div className="evidence-pair">
          {dispute.claims.map((claim) => (
            <ClaimCard claim={claim} key={claim.claim_id} />
          ))}
        </div>
        {error && <Notice error>{error}</Notice>}
        {dispute.resolution ? (
          <div className="resolution">
            <h3>
              <Check size={17} /> Resolution
            </h3>
            <p>{dispute.resolution.reason}</p>
            <div className="detail-meta">
              <span>Effective</span>
              <span>{timestamp(dispute.resolution.effective_at)}</span>
              <span>Recorded</span>
              <span>{timestamp(dispute.resolution.recorded_at)}</span>
              <span>Previous end</span>
              <span>{timestamp(dispute.resolution.previous_valid_to)}</span>
            </div>
            {impact && (
              <>
                <h3>
                  <GitFork size={17} /> Dependency impact
                </h3>
                <p>
                  {impact.affected.length
                    ? `${impact.affected.length} affected ${impact.affected.length === 1 ? "claim" : "claims"}${impact.truncated ? " in this view" : ""}`
                    : "No dependent claims in this search."}
                </p>
                {impact.affected.map((item) => (
                  <button
                    className="dependency-link"
                    key={item.claim_id}
                    onClick={async () => {
                      try {
                        onOpen(await api.claim(item.claim_id));
                      } catch (err) {
                        setError(errorMessage(err));
                      }
                    }}
                  >
                    {item.path.length - 1}{" "}
                    {item.path.length === 2 ? "hop" : "hops"} ·{" "}
                    {item.claim_id.slice(0, 8)}
                    <ArrowRight size={15} />
                  </button>
                ))}
              </>
            )}
          </div>
        ) : possible.length ? (
          <form className="stack resolution" onSubmit={save}>
            <h3>
              <GitMerge size={17} /> Record temporal resolution
            </h3>
            <label>
              Winning claim
              <select
                value={winner}
                required
                onChange={(event) => setWinner(event.target.value)}
              >
                <option value="">Choose a claim</option>
                {possible.map((claim) => (
                  <option value={claim.claim_id} key={claim.claim_id}>
                    {claim.value} · {shortDate(claim.valid_from)}
                  </option>
                ))}
              </select>
            </label>
            {candidate && (
              <span className="muted">
                Effective at {timestamp(candidate.valid_from)}
              </span>
            )}
            <label>
              Decision reason
              <input
                maxLength={2000}
                required
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                placeholder="What evidence supports this change?"
              />
            </label>
            <button
              disabled={busy || !winner || !reason.trim()}
              className="btn primary"
            >
              {busy ? "Recording…" : "Record resolution"}
            </button>
          </form>
        ) : (
          <Notice>
            A temporal resolution requires one claim to start within the other
            claim’s valid period.
          </Notice>
        )}
      </div>
    </section>
  );
}

export function Playground({
  onOpen,
  onRefresh,
  onDispute,
  demoEntity,
}: {
  onOpen: (claim: Claim) => void;
  onRefresh: () => Promise<void>;
  onDispute: (id: string) => void;
  demoEntity: string;
}) {
  const [mode, setMode] = useState<"extract" | "ask">("extract");
  return (
    <section className="panel">
      <header className="panel-heading">
        <div>
          <h2>Memory playground</h2>
          <p>Review a note or ask a question against recorded claims.</p>
        </div>
        <Sparkles size={21} className="muted" />
      </header>
      <div className="tabs workspace-tabs">
        <button
          aria-pressed={mode === "extract"}
          className={mode === "extract" ? "active" : ""}
          onClick={() => setMode("extract")}
        >
          <FileText size={16} /> Extract claims
        </button>
        <button
          aria-pressed={mode === "ask"}
          className={mode === "ask" ? "active" : ""}
          onClick={() => setMode("ask")}
        >
          <Search size={16} /> Ask a question
        </button>
      </div>
      {mode === "extract" ? (
        <Extractor onRefresh={onRefresh} onDispute={onDispute} />
      ) : (
        <Asker onOpen={onOpen} demoEntity={demoEntity} />
      )}
    </section>
  );
}

function Extractor({
  onRefresh,
  onDispute,
}: {
  onRefresh: () => Promise<void>;
  onDispute: (id: string) => void;
}) {
  const [text, setText] = useState("");
  const [source, setSource] = useState("");
  const [provider, setProvider] = useState("local");
  const [result, setResult] = useState<Extracted | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [key, setKey] = useState(0);
  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const data = await api.extract(
        text.trim(),
        {
          source_id: `dashboard-${crypto.randomUUID()}`,
          name: source.trim(),
          kind: "document",
        },
        provider,
      );
      setResult(data);
      setKey(key + 1);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="play-layout">
      <form className="stack" onSubmit={submit}>
        <div className="row between">
          <h3>Source note</h3>
          <button
            type="button"
            className="text-button"
            onClick={() => {
              setText(
                "On 2026-11-25, Sample API upgraded from Python 3.10 to Python 3.12 in production.",
              );
              setSource("Sample deployment note");
            }}
          >
            Use example
          </button>
        </div>
        <label>
          Note
          <textarea
            rows={6}
            placeholder="Paste a release note or fact here…"
            required
            maxLength={8000}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </label>
        <label>
          Source name
          <input
            value={source}
            required
            maxLength={2000}
            onChange={(event) => setSource(event.target.value)}
            placeholder="Deployment note"
          />
        </label>
        <label>
          Extractor
          <select
            value={provider}
            onChange={(event) => setProvider(event.target.value)}
          >
            <option value="local">Local Python-version parser</option>
            <option value="groq">Groq (sends the note to Groq)</option>
          </select>
        </label>
        <button
          className="btn primary"
          disabled={busy || !text.trim() || !source.trim()}
        >
          <Sparkles size={16} />
          {busy ? "Extracting…" : "Extract drafts"}
        </button>
        {error && <Notice error>{error}</Notice>}
      </form>
      <div className="result-column">
        <h3>Claim drafts</h3>
        {result ? (
          result.drafts.length ? (
            result.drafts.map((draft, index) => (
              <DraftCard
                key={`${key}-${index}`}
                draft={draft.claim}
                quote={draft.quote}
                onRefresh={onRefresh}
                onDispute={onDispute}
              />
            ))
          ) : (
            <Empty title="No supported claims found">
              Try the local example or select Groq for broader prose.
            </Empty>
          )
        ) : (
          <Empty title="Review before saving">
            Extracted claims and their supporting quotes will appear here.
          </Empty>
        )}
      </div>
    </div>
  );
}

function DraftCard({
  draft,
  quote,
  onRefresh,
  onDispute,
}: {
  draft: Draft;
  quote: string;
  onRefresh: () => Promise<void>;
  onDispute: (id: string) => void;
}) {
  const [value, setValue] = useState(draft.value);
  const [saved, setSaved] = useState<Claim | null>(null);
  const [comparison, setComparison] = useState<Comparison[] | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function perform(action: () => Promise<void>) {
    setError("");
    setBusy(true);
    try {
      await action();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <article className="draft-card stack">
      <div>
        <strong>{draft.entity}</strong>
        <small>
          {fieldLabel(draft.predicate)} ·{" "}
          {draft.context ?? "Unspecified context"}
        </small>
      </div>
      <label>
        Claim value
        <input
          aria-label={`Draft value ${draft.value}`}
          maxLength={2000}
          value={value}
          disabled={Boolean(saved)}
          onChange={(event) => {
            setValue(event.target.value);
            setComparison(null);
          }}
        />
      </label>
      <p className="muted">
        {shortDate(draft.valid_from)} → {shortDate(draft.valid_to)}
      </p>
      <blockquote>{quote}</blockquote>
      {error && <Notice error>{error}</Notice>}
      <div className="row wrap">
        <button
          className="btn secondary small"
          disabled={busy || !value.trim()}
          onClick={() =>
            perform(async () => {
              const result = await api.preview({ ...draft, value });
              setComparison(
                result.comparisons.filter(
                  (item) => item.existing.claim_id !== saved?.claim_id,
                ),
              );
              setHasMore(result.has_more);
            })
          }
        >
          Preview conflicts
        </button>
        <button
          className="btn primary small"
          disabled={busy || Boolean(saved) || !value.trim()}
          onClick={() =>
            perform(async () => {
              setSaved(await api.saveClaim({ ...draft, value }));
              await onRefresh();
            })
          }
        >
          {saved ? (
            <>
              <Check size={15} /> Saved
            </>
          ) : (
            "Save claim"
          )}
        </button>
      </div>
      {comparison && (
        <div className="comparisons">
          {!comparison.length && (
            <span className="muted">No matching claims on this page.</span>
          )}
          {comparison.map((item) => (
            <div key={item.existing.claim_id}>
              <strong>
                {item.existing.value} · {item.outcome.replaceAll("_", " ")}
              </strong>
              <p>{item.reason}</p>
              {saved && item.outcome === "disputed" && (
                <button
                  className="btn secondary small"
                  disabled={busy}
                  onClick={() =>
                    perform(async () => {
                      const dispute = await api.saveDispute(
                        saved.claim_id,
                        item.existing.claim_id,
                      );
                      await onRefresh();
                      onDispute(dispute.dispute_id);
                    })
                  }
                >
                  Record dispute
                </button>
              )}
            </div>
          ))}
          {hasMore && (
            <p className="muted">
              Additional comparisons are available in the API.
            </p>
          )}
        </div>
      )}
    </article>
  );
}

function Asker({
  onOpen,
  demoEntity,
}: {
  onOpen: (claim: Claim) => void;
  demoEntity: string;
}) {
  const [question, setQuestion] = useState("");
  const [entity, setEntity] = useState("");
  const [mode, setMode] = useState("semantic");
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setAnswer(null);
    try {
      setAnswer(
        await api.ask({
          question: question.trim(),
          mode,
          entity: entity.trim() || undefined,
        }),
      );
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="play-layout">
      <form className="stack" onSubmit={submit}>
        <div className="row between">
          <h3>Question</h3>
          {demoEntity && (
            <button
              type="button"
              className="text-button"
              onClick={() => {
                setQuestion(
                  `What Python version was ${demoEntity} running on 2026-11-24?`,
                );
                setEntity(demoEntity);
              }}
            >
              Use demo question
            </button>
          )}
        </div>
        <label>
          Ask MemoryMesh
          <textarea
            rows={5}
            required
            maxLength={2000}
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="What Python version was Server A running on 2026-11-24?"
          />
        </label>
        <label>
          Entity filter
          <input
            value={entity}
            onChange={(event) => setEntity(event.target.value)}
            placeholder="Optional exact entity name"
          />
        </label>
        <label>
          Retrieval method
          <select
            value={mode}
            onChange={(event) => setMode(event.target.value)}
          >
            <option value="semantic">Semantic</option>
            <option value="keyword">Keyword</option>
          </select>
        </label>
        <button className="btn primary" disabled={busy || !question.trim()}>
          <Search size={16} />
          {busy ? "Searching…" : "Ask MemoryMesh"}
        </button>
        {error && <Notice error>{error}</Notice>}
      </form>
      <div className="result-column">
        <h3>Answer and evidence</h3>
        {answer ? (
          <div className="stack">
            <div className="answer-box">
              <div className="row between">
                <Pill label={answer.status.replaceAll("_", " ")} />
                <small>As of {shortDate(answer.as_of)}</small>
              </div>
              <p>{answer.answer}</p>
              {answer.candidates_truncated && (
                <small>Search considered a limited candidate pool.</small>
              )}
            </div>
            {answer.evidence.map((claim) => (
              <div className="answer-evidence" key={claim.claim_id}>
                <ClaimCard claim={claim} />
                <button className="text-button" onClick={() => onOpen(claim)}>
                  Inspect claim <ArrowRight size={14} />
                </button>
              </div>
            ))}
          </div>
        ) : (
          <Empty title="Answers come with sources">
            Ask about a recorded claim or a specific date.
          </Empty>
        )}
      </div>
    </div>
  );
}
