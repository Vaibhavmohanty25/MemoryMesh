import { Maximize, Minus, Plus } from "lucide-react";
import { useEffect, useRef } from "react";
import type { Core, ElementDefinition } from "cytoscape";
import { claimStatus, type Claim, type Dependency, type Dispute } from "./api";

type Props = {
  claims: Claim[];
  disputes: Dispute[];
  dependencies?: Dependency[];
  selected?: string;
  onSelect: (claim: Claim) => void;
  compact?: boolean;
};
const noDependencies: Dependency[] = [];

export function ClaimGraph({
  claims,
  disputes,
  dependencies = noDependencies,
  selected,
  onSelect,
  compact,
}: Props) {
  const container = useRef<HTMLDivElement>(null);
  const graph = useRef<Core | null>(null);
  const handler = useRef(onSelect);
  handler.current = onSelect;
  const selectedRef = useRef(selected);
  selectedRef.current = selected;

  useEffect(() => {
    if (!container.current || !claims.length) return;
    let canceled = false;
    let observer: ResizeObserver | undefined;
    const visible = claims.slice(0, compact ? 5 : 12);
    const claimIds = new Set(visible.map((claim) => claim.claim_id));
    const entities = [...new Set(visible.map((claim) => claim.entity))];
    const nodes: ElementDefinition[] = [];
    const lane = (index: number, count: number) =>
      (index - (count - 1) / 2) * 92;
    const rowBySource = new Map<string, number>();
    for (const [index, entity] of entities.entries()) {
      nodes.push({
        data: {
          id: `entity:${entity}`,
          label: entity.replace("Demo · ", ""),
          kind: "entity",
        },
        position: { x: 0, y: lane(index, entities.length) },
      });
    }
    for (const [index, claim] of visible.entries()) {
      const row = lane(index, visible.length);
      const id = claim.claim_id;
      const source = `source:${claim.source.source_id}`;
      nodes.push({
        data: {
          id,
          label: claim.value,
          kind: claimStatus(claim) === "Historical" ? "historical" : "claim",
          claim,
        },
        position: { x: 180, y: row },
      });
      if (!rowBySource.has(source)) {
        rowBySource.set(source, row);
        nodes.push({
          data: { id: source, label: claim.source.name, kind: "source" },
          position: { x: 370, y: row },
        });
      }
      nodes.push({
        data: {
          id: `entity-edge:${id}`,
          source: `entity:${claim.entity}`,
          target: id,
        },
      });
      nodes.push({
        data: { id: `source-edge:${id}`, source: id, target: source },
      });
    }
    for (const dispute of disputes) {
      const [first, second] = dispute.claims;
      if (claimIds.has(first.claim_id) && claimIds.has(second.claim_id)) {
        nodes.push({
          data: {
            id: `dispute:${dispute.dispute_id}`,
            source: first.claim_id,
            target: second.claim_id,
            kind: dispute.resolution ? "resolved" : "disputed",
          },
        });
      }
    }
    for (const link of dependencies) {
      if (claimIds.has(link.claim_id) && claimIds.has(link.required_claim_id)) {
        nodes.push({
          data: {
            id: `dependency:${link.claim_id}:${link.required_claim_id}`,
            source: link.claim_id,
            target: link.required_claim_id,
            kind: "dependency",
          },
        });
      }
    }
    import("cytoscape").then(({ default: cytoscape }) => {
      if (canceled || !container.current) return;
      const cy = cytoscape({
        container: container.current,
        elements: nodes,
        layout: { name: "preset", fit: true, padding: 31 },
        minZoom: 0.25,
        maxZoom: 2.4,
        boxSelectionEnabled: false,
        style: [
          {
            selector: "node",
            style: {
              label: "data(label)",
              "font-family": "DM Sans Variable, sans-serif",
              "font-size": 12,
              "font-weight": 600,
              color: "#24423a",
              "background-color": "#daeddf",
              "border-width": 1,
              "border-color": "#b6d2bf",
              width: 38,
              height: 38,
              "text-valign": "bottom",
              "text-margin-y": 7,
              "text-wrap": "ellipsis",
              "text-max-width": "145px",
            },
          },
          {
            selector: 'node[kind = "entity"]',
            style: {
              "background-color": "#234b3d",
              "border-color": "#234b3d",
              width: 44,
              height: 44,
              "font-weight": 700,
            },
          },
          {
            selector: 'node[kind = "historical"]',
            style: { "background-color": "#f4e4c5", "border-color": "#ddc18d" },
          },
          {
            selector: 'node[kind = "source"]',
            style: {
              "background-color": "#eef0fa",
              "border-color": "#c9cee7",
              width: 28,
              height: 28,
              shape: "round-rectangle",
              color: "#526079",
            },
          },
          {
            selector: "edge",
            style: {
              "line-color": "#b8c7bc",
              width: 1.4,
              "curve-style": "bezier",
              "target-arrow-shape": "triangle",
              "target-arrow-color": "#b8c7bc",
              "arrow-scale": 0.65,
            },
          },
          {
            selector: 'edge[kind = "disputed"]',
            style: {
              "line-color": "#d98570",
              "target-arrow-shape": "none",
              "line-style": "dashed",
              width: 2.3,
            },
          },
          {
            selector: 'edge[kind = "resolved"]',
            style: {
              "line-color": "#c8aa70",
              "target-arrow-shape": "none",
              "line-style": "dashed",
              width: 1.6,
            },
          },
          {
            selector: 'edge[kind = "dependency"]',
            style: {
              "line-color": "#8174b7",
              "target-arrow-color": "#8174b7",
              "line-style": "dashed",
              width: 2,
            },
          },
          {
            selector: "node:selected",
            style: {
              "border-color": "#1c6049",
              "border-width": 3,
              "overlay-opacity": 0,
            },
          },
        ],
      });
      graph.current = cy;
      if (selectedRef.current) cy.getElementById(selectedRef.current).select();
      cy.on("tap", "node", (event) => {
        const claim = event.target.data("claim") as Claim | undefined;
        if (claim) handler.current(claim);
      });
      observer = new ResizeObserver(() => {
        cy.resize();
      });
      observer.observe(container.current);
    });
    return () => {
      canceled = true;
      observer?.disconnect();
      graph.current?.destroy();
      graph.current = null;
    };
  }, [claims, disputes, dependencies, compact]);

  useEffect(() => {
    const cy = graph.current;
    if (cy) {
      cy.nodes().unselect();
      if (selected) cy.getElementById(selected).select();
    }
  }, [selected]);

  const zoom = (ratio: number) => {
    const cy = graph.current;
    if (cy)
      cy.zoom({
        level: cy.zoom() * ratio,
        renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 },
      });
  };
  return (
    <div className={`graph-area${compact ? " compact" : ""}`}>
      <div
        ref={container}
        className="graph-canvas"
        role="img"
        aria-label="Network of claim, entity and source nodes. Use the claims list for keyboard access."
      />
      {claims.length > 0 && (
        <div className="map-controls" aria-label="Graph view controls">
          <button
            title="Zoom in"
            aria-label="Zoom in"
            onClick={() => zoom(1.2)}
          >
            <Plus size={16} />
          </button>
          <button
            title="Zoom out"
            aria-label="Zoom out"
            onClick={() => zoom(1 / 1.2)}
          >
            <Minus size={16} />
          </button>
          <button
            title="Fit graph"
            aria-label="Fit graph"
            onClick={() => graph.current?.fit(undefined, 31)}
          >
            <Maximize size={15} />
          </button>
        </div>
      )}
    </div>
  );
}
