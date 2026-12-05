from datetime import UTC, datetime
from uuid import UUID

from backend.core.errors import DependencyConflict, DependencyNotFound
from backend.database.neo4j_values import native_properties
from backend.models.conflict import Resolution
from backend.models.dependency import (
    AffectedClaim,
    Dependency,
    DependencyCreate,
    DependencyStatus,
    ResolutionImpact,
    ReviewFlag,
)

MAX_NODES = 200
REQUIRED = "(parent)-[:DEPENDS_ON]->(other:Claim)"
DEPENDENTS = "(parent)<-[:DEPENDS_ON]-(other:Claim)"


def neighbors(tx, pattern: str, frontier: list[str], seen: list[str], limit: int):
    # pattern is selected from the two static direction constants above.
    return tx.run(
        f"MATCH (parent:Claim) WHERE parent.claim_id IN $frontier MATCH {pattern} "
        "WHERE NOT other.claim_id IN $seen "
        "RETURN other.claim_id AS id, min(parent.claim_id) AS parent ORDER BY id LIMIT $limit",
        frontier=frontier,
        seen=seen,
        limit=limit,
    ).data()


def walk(tx, root: str, pattern: str, max_depth: int) -> tuple[dict[str, list[str]], bool]:
    paths = {root: [root]}
    frontier = [root]
    truncated = False
    for _ in range(max_depth):
        room = MAX_NODES + 1 - len(paths)
        levels = neighbors(tx, pattern, frontier, list(paths), room + 1)
        frontier = []
        for row in levels[:room]:
            claim_id = row["id"]
            paths[claim_id] = [*paths[row["parent"]], claim_id]
            frontier.append(claim_id)
        if len(levels) > room:
            truncated = True
            break
        if not frontier:
            break
    if frontier and not truncated:
        truncated = bool(neighbors(tx, pattern, frontier, list(paths), 1))
    paths.pop(root)
    return paths, truncated


class Neo4jDependencies:
    def __init__(self, session):
        self.session = session

    def link(
        self, claim_id: UUID, required_claim_id: UUID, request: DependencyCreate
    ) -> Dependency:
        if claim_id == required_claim_id:
            raise DependencyConflict("A claim cannot depend on itself")
        first, second = str(claim_id), str(required_claim_id)
        recorded_at = datetime.now(UTC)

        def write(tx):
            # Serialize check-and-add so concurrent requests cannot introduce a cycle.
            tx.run(
                "MERGE (g:DependencyTopology {name: 'claims'}) "
                "SET g._write_lock = true REMOVE g._write_lock"
            ).consume()
            pair = tx.run(
                "MATCH (a:Claim {claim_id: $first}), (b:Claim {claim_id: $second}) "
                "OPTIONAL MATCH (a)-[link:DEPENDS_ON]->(b) RETURN link",
                first=first,
                second=second,
            ).single()
            if pair is None:
                raise DependencyNotFound("One or both dependency claims were not found")
            link = pair["link"]
            if link is not None:
                if link["reason"] != request.reason:
                    raise DependencyConflict("This dependency already has a different reason")
            else:
                cycle = tx.run(
                    "MATCH (a:Claim {claim_id: $first}), (b:Claim {claim_id: $second}) "
                    "MATCH path = shortestPath((b)-[:DEPENDS_ON*1..]->(a)) RETURN length(path)",
                    first=first,
                    second=second,
                ).single()
                if cycle is not None:
                    raise DependencyConflict("This dependency would introduce a cycle")
                link = tx.run(
                    "MATCH (a:Claim {claim_id: $first}), (b:Claim {claim_id: $second}) "
                    "CREATE (a)-[link:DEPENDS_ON {reason: $reason, recorded_at: $recorded}]->(b) "
                    "RETURN link",
                    first=first,
                    second=second,
                    reason=request.reason,
                    recorded=recorded_at,
                ).single(strict=True)["link"]
            return Dependency(
                claim_id=claim_id, required_claim_id=required_claim_id, **native_properties(link)
            )

        with self.session() as session:
            return session.execute_write(write)

    def status(self, claim_id: UUID, max_depth: int) -> DependencyStatus:
        root = str(claim_id)

        def read(tx):
            exists = tx.run("MATCH (c:Claim {claim_id: $id}) RETURN c.claim_id", id=root).single()
            if exists is None:
                raise DependencyNotFound("Claim not found")
            paths, truncated = walk(tx, root, REQUIRED, max_depth)
            direct = tx.run(
                "MATCH (:Claim {claim_id: $id})-[link:DEPENDS_ON]->(c:Claim) "
                "RETURN c.claim_id AS id, link ORDER BY id LIMIT $limit",
                id=root,
                limit=MAX_NODES,
            )
            dependencies = [
                Dependency(
                    claim_id=claim_id, required_claim_id=row["id"], **native_properties(row["link"])
                )
                for row in direct
            ]
            records = tx.run(
                "MATCH (r:Resolution) WHERE r.superseded_claim_id IN $claims "
                "RETURN r ORDER BY r.effective_at, r.superseded_claim_id",
                claims=list(paths),
            )
            flags = [
                ReviewFlag(
                    path=paths[row["r"]["superseded_claim_id"]],
                    resolution=Resolution(**native_properties(row["r"])),
                )
                for row in records
            ]
            status = "needs_review" if flags else "incomplete" if truncated else "clear"
            return DependencyStatus(
                claim_id=claim_id,
                status=status,
                direct_dependencies=dependencies,
                flags=flags,
                truncated=truncated,
            )

        with self.session() as session:
            return session.execute_read(read)

    def impact(self, dispute_id: UUID, max_depth: int) -> ResolutionImpact:
        def read(tx):
            row = tx.run(
                "MATCH (:Dispute {dispute_id: $id})-[:RESOLVED_BY]->(r:Resolution) RETURN r",
                id=str(dispute_id),
            ).single()
            if row is None:
                raise DependencyNotFound("Resolution not found")
            resolution = Resolution(**native_properties(row["r"]))
            paths, truncated = walk(tx, str(resolution.superseded_claim_id), DEPENDENTS, max_depth)
            affected = [
                AffectedClaim(claim_id=claim_id, path=list(reversed(path)))
                for claim_id, path in paths.items()
            ]
            return ResolutionImpact(resolution=resolution, affected=affected, truncated=truncated)

        with self.session() as session:
            return session.execute_read(read)
