export type Source = {
  source_id: string;
  name: string;
  kind: string;
  evidence?: string | null;
  observed_at?: string | null;
  uri?: string | null;
};
export type Draft = {
  entity: string;
  predicate: string;
  value: string;
  context?: string | null;
  valid_from?: string | null;
  valid_to?: string | null;
  source: Source;
};
export type Claim = Draft & {
  claim_id: string;
  recorded_at: string;
  superseded_at?: string | null;
};
export type Resolution = {
  dispute_id: string;
  winner_claim_id: string;
  superseded_claim_id: string;
  reason: string;
  effective_at: string;
  previous_valid_to: string | null;
  recorded_at: string;
};
export type Dispute = {
  dispute_id: string;
  recorded_at: string;
  reason: string;
  claims: [Claim, Claim];
  resolution?: Resolution | null;
};
export type Dependency = {
  claim_id: string;
  required_claim_id: string;
  reason: string;
};
export type DependencyStatus = {
  status: "clear" | "needs_review" | "incomplete";
  direct_dependencies: Dependency[];
  flags: { path: string[]; resolution: Resolution }[];
  truncated: boolean;
};
export type Impact = {
  affected: { claim_id: string; path: string[] }[];
  truncated: boolean;
};
export type Answer = {
  status: string;
  answer: string;
  as_of: string;
  evidence: Claim[];
  candidates_truncated: boolean;
};
export type Extracted = { drafts: { claim: Draft; quote: string }[] };
export type Comparison = { existing: Claim; outcome: string; reason: string };
export type Filters = {
  entity?: string;
  context?: string;
  as_of?: string;
  limit?: number;
  offset?: number;
};

class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function send<T>(
  path: string,
  method?: string,
  body?: unknown,
): Promise<T> {
  const response = await fetch(path, {
    method,
    headers:
      body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const info = await response.json().catch(() => null);
    const detail = info?.detail;
    const message = Array.isArray(detail)
      ? detail.map((item) => item.msg).join(" ")
      : detail;
    throw new ApiError(
      typeof message === "string"
        ? message
        : `Request failed (${response.status})`,
      response.status,
    );
  }
  return response.json();
}

function query(filters: Filters) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  return params.toString();
}

const memories = "/api/v1/memories";
const disputes = "/api/v1/conflicts/disputes";

export const api = {
  ready: () => send<{ status: string }>("/health/ready"),
  claims: (filters: Filters) => send<Claim[]>(`${memories}?${query(filters)}`),
  claim: (id: string) => send<Claim>(`${memories}/${id}`),
  saveClaim: (claim: Draft) => send<Claim>(memories, "POST", claim),
  extract: (text: string, source: Source, mode: string) =>
    send<Extracted>(`${memories}/extract`, "POST", { text, source, mode }),
  ask: (body: {
    question: string;
    mode: string;
    entity?: string;
    as_of?: string;
  }) => send<Answer>(`${memories}/ask`, "POST", body),
  preview: (claim: Draft) =>
    send<{ comparisons: Comparison[]; has_more: boolean }>(
      "/api/v1/conflicts/preview",
      "POST",
      claim,
    ),
  disputes: (filters: Filters) =>
    send<Dispute[]>(`${disputes}?${query(filters)}`),
  dispute: async (id: string) => {
    const [dispute, resolution] = await Promise.all([
      send<Dispute>(`${disputes}/${id}`),
      send<Resolution>(`${disputes}/${id}/resolution`).catch(
        (error: unknown) => {
          if (error instanceof ApiError && error.status === 404) return null;
          throw error;
        },
      ),
    ]);
    return { ...dispute, resolution };
  },
  saveDispute: (a: string, b: string) =>
    send<Dispute>(disputes, "POST", { claim_ids: [a, b] }),
  resolve: (
    id: string,
    winner_claim_id: string,
    effective_at: string,
    reason: string,
  ) =>
    send<Resolution>(`${disputes}/${id}/resolution`, "PUT", {
      winner_claim_id,
      effective_at,
      reason,
    }),
  dependencies: (id: string) =>
    send<DependencyStatus>(`${memories}/${id}/dependencies`),
  link: (id: string, required: string, reason: string) =>
    send<Dependency>(`${memories}/${id}/dependencies/${required}`, "PUT", {
      reason,
    }),
  impact: (id: string) => send<Impact>(`${disputes}/${id}/impact`),
};

export const fieldLabel = (field: string) => field.replaceAll("_", " ");
export const shortDate = (value?: string | null) =>
  value
    ? new Intl.DateTimeFormat("en", {
        month: "short",
        day: "numeric",
        year: "numeric",
        timeZone: "UTC",
      }).format(new Date(value))
    : "Open";
export const timestamp = (value?: string | null) =>
  value
    ? new Date(value).toISOString().replace("T", " ").replace(".000Z", " UTC")
    : "Open";

export function claimStatus(claim: Claim, instant = Date.now()) {
  if (claim.valid_from && Date.parse(claim.valid_from) > instant)
    return "Scheduled";
  if (claim.valid_to && Date.parse(claim.valid_to) <= instant)
    return "Historical";
  return claim.valid_from || claim.valid_to ? "Active" : "Undated";
}

export function errorMessage(error: unknown) {
  return error instanceof Error
    ? error.message
    : "The operation could not be completed.";
}

export async function loadDemo() {
  const topic = "Demo · Orion API";
  const common = {
    entity: topic,
    predicate: "uses_python_version",
    context: "production",
  };
  const migration = "2026-11-25T00:00:00Z";
  async function ensure(draft: Draft) {
    const current = await api.claims({ entity: draft.entity, limit: 100 });
    const existing = current.find(
      (claim) =>
        claim.source.source_id === draft.source.source_id &&
        claim.value === draft.value,
    );
    return existing ?? api.saveClaim(draft);
  }
  const inventory = await ensure({
    ...common,
    value: "3.10",
    valid_from: "2026-11-01T00:00:00Z",
    source: {
      source_id: "memorymesh-dashboard-inventory",
      name: "Runtime inventory",
      kind: "document",
      evidence: "The November 1 production inventory lists Python 3.10.",
    },
  });
  const release = await ensure({
    ...common,
    value: "3.12",
    valid_from: migration,
    source: {
      source_id: "memorymesh-dashboard-release",
      name: "Deployment log",
      kind: "log",
      evidence: "The November 25 deployment upgraded Orion API to Python 3.12.",
    },
  });
  const migrationDispute = await api.saveDispute(
    inventory.claim_id,
    release.claim_id,
  );
  const saved = await api.disputes({ entity: topic });
  if (
    !saved.some(
      (dispute) =>
        dispute.dispute_id === migrationDispute.dispute_id &&
        dispute.resolution,
    )
  ) {
    await api.resolve(
      migrationDispute.dispute_id,
      release.claim_id,
      migration,
      "The verified deployment log confirms the migration.",
    );
  }
  const report = await ensure({
    ...common,
    value: "3.11",
    valid_from: "2026-11-27T00:00:00Z",
    source: {
      source_id: "memorymesh-dashboard-report",
      name: "Support handoff",
      kind: "user",
      evidence:
        "The support handoff reports Python 3.11 in production on November 27.",
    },
  });
  await api.saveDispute(release.claim_id, report.claim_id);
  const dependent = await ensure({
    entity: "Demo · Orion Dashboard",
    predicate: "runtime_compatibility",
    value: "verified for Python 3.10",
    context: "production",
    source: {
      source_id: "memorymesh-dashboard-compatibility",
      name: "Compatibility check",
      kind: "document",
      evidence: "The dashboard smoke test used Python 3.10.",
    },
  });
  await api.link(
    dependent.claim_id,
    inventory.claim_id,
    "The compatibility check assumes the older runtime.",
  );
  return topic;
}
