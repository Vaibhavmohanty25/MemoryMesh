"""Parameterized Cypher with atomic claim/provenance writes."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
from uuid import UUID

from neo4j import GraphDatabase
from neo4j.exceptions import DriverError, Neo4jError

from backend.config import Settings
from backend.core.conflicts import compare_claims, superseded_claim
from backend.core.errors import (
    DisputeNotFound,
    IneligibleDispute,
    SourceConflict,
    StorageUnavailable,
)
from backend.database.dependencies import Neo4jDependencies
from backend.database.neo4j_values import native_properties
from backend.models.conflict import (
    ConflictOutcome,
    Dispute,
    DisputeSummary,
    Resolution,
    ResolutionCreate,
)
from backend.models.memory import Memory, MemoryQuery, Source

DISPUTE_CLAIMS = """
    MATCH (d:Dispute {dispute_id: $id})-[:INVOLVES {slot: 1}]->(a:Claim)
          -[:SUPPORTED_BY]->(sa:Source)
    MATCH (d)-[:INVOLVES {slot: 2}]->(b:Claim)-[:SUPPORTED_BY]->(sb:Source)
    RETURN d, a, b, sa, sb
"""
READ_RESOLUTION = """
    MATCH (:Dispute {dispute_id: $id})-[:RESOLVED_BY]->(r:Resolution) RETURN r
"""
READ_CLAIM_PAIR = """
    MATCH (a:Claim {claim_id: $first})-[:SUPPORTED_BY]->(sa:Source)
    MATCH (b:Claim {claim_id: $second})-[:SUPPORTED_BY]->(sb:Source)
"""


def lock_claims(tx, claim_ids: list[str]) -> None:
    # A temporary property write holds a Neo4j write lock until the transaction ends.
    tx.run(
        "MATCH (c:Claim) WHERE c.claim_id IN $ids WITH c ORDER BY c.claim_id "
        "SET c._resolution_lock = true REMOVE c._resolution_lock",
        ids=claim_ids,
    ).consume()


def read_memory(record) -> Memory:
    return Memory(**native_properties(record["c"]), source=native_properties(record["s"]))


def read_dispute(record) -> Dispute | None:
    if record is None:
        return None
    return Dispute(
        **native_properties(record["d"]),
        claims=(
            read_memory({"c": record["a"], "s": record["sa"]}),
            read_memory({"c": record["b"], "s": record["sb"]}),
        ),
    )


def read_resolution(record) -> Resolution | None:
    return Resolution(**native_properties(record["r"])) if record else None


class Neo4jRepository:
    def __init__(self, settings: Settings):
        self.database = settings.neo4j_database
        self.dependencies = Neo4jDependencies(self.session)
        self.driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_username, settings.neo4j_password.get_secret_value()),
            connection_timeout=5,
            connection_acquisition_timeout=5,
            max_transaction_retry_time=5,
        )

    @contextmanager
    def session(self):
        try:
            with self.driver.session(database=self.database) as session:
                yield session
        except (Neo4jError, DriverError, OSError) as exc:
            raise StorageUnavailable() from exc

    def initialize(self) -> None:
        self.check()
        with self.session() as session:
            for label, field in [
                ("Entity", "name"),
                ("Claim", "claim_id"),
                ("Source", "source_id"),
                ("Dispute", "dispute_id"),
                ("Resolution", "dispute_id"),
                ("DependencyTopology", "name"),
            ]:
                session.run(
                    f"CREATE CONSTRAINT {label.lower()}_{field}_unique IF NOT EXISTS "
                    f"FOR (n:{label}) REQUIRE n.{field} IS UNIQUE"
                ).consume()
            session.run(
                "CREATE INDEX claim_lookup IF NOT EXISTS FOR (c:Claim) ON (c.entity, c.predicate)"
            ).consume()
            session.run(
                "CREATE INDEX resolution_superseded_lookup IF NOT EXISTS "
                "FOR (r:Resolution) ON (r.superseded_claim_id)"
            ).consume()

    def close(self) -> None:
        self.driver.close()

    def check(self) -> None:
        with self.session() as session:
            session.run("RETURN 1 AS ok").consume()

    def create(self, memory: Memory) -> Memory:
        source = memory.source.model_dump()
        claim = memory.model_dump(exclude={"source"})
        claim["claim_id"] = str(memory.claim_id)

        def write(tx):
            record = tx.run(
                "MERGE (s:Source {source_id: $source_id}) ON CREATE SET s = $source RETURN s",
                source_id=source["source_id"],
                source=source,
            ).single(strict=True)
            if Source(**native_properties(record["s"])) != memory.source:
                raise SourceConflict()
            record = tx.run(
                "MATCH (s:Source {source_id: $source_id}) "
                "MERGE (e:Entity {name: $entity}) "
                "CREATE (c:Claim) SET c = $claim "
                "CREATE (e)-[:HAS_CLAIM]->(c)-[:SUPPORTED_BY]->(s) "
                "RETURN c, s",
                source_id=source["source_id"],
                entity=memory.entity,
                claim=claim,
            ).single(strict=True)
            return read_memory(record)

        with self.session() as session:
            return session.execute_write(write)

    def get(self, claim_id: UUID) -> Memory | None:
        with self.session() as session:
            record = session.execute_read(
                lambda tx: tx.run(
                    "MATCH (c:Claim {claim_id: $claim_id})-[:SUPPORTED_BY]->(s:Source) RETURN c, s",
                    claim_id=str(claim_id),
                ).single()
            )
            return read_memory(record) if record else None

    def list(self, query: MemoryQuery) -> list[Memory]:
        # Without a date filter, return history; as_of uses the current validity bounds.
        cypher = """
            MATCH (c:Claim)-[:SUPPORTED_BY]->(s:Source)
            WHERE ($entity IS NULL OR c.entity = $entity)
              AND ($predicate IS NULL OR c.predicate = $predicate)
              AND ($context IS NULL OR c.context = $context)
              AND ($as_of IS NULL OR (
                (c.valid_from IS NULL OR c.valid_from <= $as_of)
                AND (c.valid_to IS NULL OR $as_of < c.valid_to)))
            RETURN c, s ORDER BY c.recorded_at DESC, c.claim_id DESC
            SKIP $offset LIMIT $limit
        """
        with self.session() as session:
            return session.execute_read(
                lambda tx: [read_memory(record) for record in tx.run(cypher, **query.parameters())]
            )

    def save_dispute(
        self, dispute_id: UUID, claim_ids: tuple[UUID, UUID], recorded_at: datetime
    ) -> Dispute:
        first_id, second_id = map(str, claim_ids)
        key = str(dispute_id)
        cypher = (
            READ_CLAIM_PAIR
            + """
            MERGE (d:Dispute {dispute_id: $id})
            ON CREATE SET d.recorded_at = $recorded_at, d.reason = $reason
            MERGE (d)-[:INVOLVES {slot: 1}]->(a)
            MERGE (d)-[:INVOLVES {slot: 2}]->(b)
            RETURN d, a, b, sa, sb
        """
        )

        def write(tx):
            lock_claims(tx, [first_id, second_id])
            existing = read_dispute(tx.run(DISPUTE_CLAIMS, id=key).single())
            if existing is not None:
                return existing
            pair = tx.run(
                READ_CLAIM_PAIR + " RETURN a, b, sa, sb", first=first_id, second=second_id
            ).single()
            if pair is None:
                raise DisputeNotFound("One or both claims were not found")
            first = read_memory({"c": pair["a"], "s": pair["sa"]})
            second = read_memory({"c": pair["b"], "s": pair["sb"]})
            if (first.entity, first.predicate) != (second.entity, second.predicate):
                raise IneligibleDispute("Claims must have the same entity and predicate")
            outcome, reason = compare_claims(first, second)
            if outcome != ConflictOutcome.DISPUTED:
                raise IneligibleDispute(f"{outcome.value}: {reason}")
            record = tx.run(
                cypher,
                id=key,
                first=first_id,
                second=second_id,
                recorded_at=recorded_at,
                reason=reason,
            ).single(strict=True)
            return read_dispute(record)

        with self.session() as session:
            return session.execute_write(write)

    def get_dispute(self, dispute_id: UUID) -> Dispute | None:
        with self.session() as session:
            return session.execute_read(
                lambda tx: read_dispute(tx.run(DISPUTE_CLAIMS, id=str(dispute_id)).single())
            )

    def get_resolution(self, dispute_id: UUID) -> Resolution | None:
        with self.session() as session:
            return session.execute_read(
                lambda tx: read_resolution(tx.run(READ_RESOLUTION, id=str(dispute_id)).single())
            )

    def list_disputes(self, entity: str | None, limit: int, offset: int) -> list[DisputeSummary]:
        query = """
            MATCH (d:Dispute)
            WHERE $entity IS NULL OR EXISTS {
                MATCH (d)-[:INVOLVES]->(:Claim {entity: $entity})
            }
            WITH d ORDER BY d.recorded_at DESC, d.dispute_id DESC SKIP $offset LIMIT $limit
            MATCH (d)-[:INVOLVES {slot: 1}]->(a:Claim)-[:SUPPORTED_BY]->(sa:Source)
            MATCH (d)-[:INVOLVES {slot: 2}]->(b:Claim)-[:SUPPORTED_BY]->(sb:Source)
            OPTIONAL MATCH (d)-[:RESOLVED_BY]->(r:Resolution)
            RETURN d, a, b, sa, sb, r ORDER BY d.recorded_at DESC, d.dispute_id DESC
        """

        def read(tx):
            return [
                DisputeSummary(
                    **read_dispute(row).model_dump(),
                    resolution=Resolution(**native_properties(row["r"])) if row["r"] else None,
                )
                for row in tx.run(query, entity=entity, limit=limit, offset=offset)
            ]

        with self.session() as session:
            return session.execute_read(read)

    def resolve_dispute(
        self, dispute_id: UUID, decision: ResolutionCreate, recorded_at: datetime
    ) -> Resolution:
        key = str(dispute_id)

        def write(tx):
            # Neo4j holds these property write locks until the transaction ends.
            # Lock claims in ID order to serialize writes across overlapping disputes.
            lock = tx.run(
                "MATCH (d:Dispute {dispute_id: $id}) "
                "SET d._resolution_lock = true REMOVE d._resolution_lock RETURN d.dispute_id",
                id=key,
            ).single()
            if lock is None:
                raise DisputeNotFound("Dispute not found")

            previous = read_resolution(tx.run(READ_RESOLUTION, id=key).single())
            if previous is not None:
                if (
                    previous.model_dump(include=set(ResolutionCreate.model_fields))
                    == decision.model_dump()
                ):
                    return previous
                raise IneligibleDispute("This dispute already has a different resolution")

            claims = tx.run(
                "MATCH (:Dispute {dispute_id: $id})-[:INVOLVES]->(c:Claim) RETURN c.claim_id AS id",
                id=key,
            ).value("id")
            lock_claims(tx, claims)
            dispute = read_dispute(tx.run(DISPUTE_CLAIMS, id=key).single())
            if dispute is None:
                raise DisputeNotFound("One or both dispute claims were not found")
            loser = superseded_claim(dispute, decision)
            result = Resolution(
                **decision.model_dump(),
                dispute_id=dispute_id,
                superseded_claim_id=loser.claim_id,
                previous_valid_to=loser.valid_to,
                recorded_at=recorded_at,
            )
            fields = result.model_dump()
            for name in ("dispute_id", "winner_claim_id", "superseded_claim_id"):
                fields[name] = str(fields[name])
            tx.run(
                "MATCH (d:Dispute {dispute_id: $id})-[:INVOLVES]->(c:Claim {claim_id: $loser}) "
                "SET c.valid_to = $effective, c.superseded_at = $recorded "
                "CREATE (d)-[:RESOLVED_BY]->(r:Resolution) SET r = $fields RETURN r",
                id=key,
                loser=str(loser.claim_id),
                effective=decision.effective_at,
                recorded=recorded_at,
                fields=fields,
            ).single(strict=True)
            return result

        with self.session() as session:
            return session.execute_write(write)
