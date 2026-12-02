"""Parameterized Cypher with atomic claim/provenance writes."""

from contextlib import contextmanager
from uuid import UUID

from neo4j import GraphDatabase
from neo4j.exceptions import DriverError, Neo4jError

from backend.config import Settings
from backend.core.errors import SourceConflict, StorageUnavailable
from backend.models.conflict import Dispute
from backend.models.memory import Memory, MemoryQuery, Source


def native_properties(node) -> dict:
    return {
        key: value.to_native() if hasattr(value, "to_native") else value
        for key, value in dict(node).items()
    }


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


class Neo4jRepository:
    def __init__(self, settings: Settings):
        self.database = settings.neo4j_database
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
            ]:
                session.run(
                    f"CREATE CONSTRAINT {label.lower()}_{field}_unique IF NOT EXISTS "
                    f"FOR (n:{label}) REQUIRE n.{field} IS UNIQUE"
                ).consume()
            session.run(
                "CREATE INDEX claim_lookup IF NOT EXISTS FOR (c:Claim) ON (c.entity, c.predicate)"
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
        # No filter means history is returned; as_of applies only caller-supplied bounds.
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

    def save_dispute(self, dispute: Dispute) -> Dispute | None:
        cypher = """
            MATCH (a:Claim {claim_id: $first})-[:SUPPORTED_BY]->(sa:Source)
            MATCH (b:Claim {claim_id: $second})-[:SUPPORTED_BY]->(sb:Source)
            MERGE (d:Dispute {dispute_id: $id})
            ON CREATE SET d.recorded_at = $recorded_at, d.reason = $reason
            MERGE (d)-[:INVOLVES {slot: 1}]->(a)
            MERGE (d)-[:INVOLVES {slot: 2}]->(b)
            RETURN d, a, b, sa, sb
        """
        with self.session() as session:
            return session.execute_write(
                lambda tx: read_dispute(
                    tx.run(
                        cypher,
                        id=str(dispute.dispute_id),
                        first=str(dispute.claims[0].claim_id),
                        second=str(dispute.claims[1].claim_id),
                        recorded_at=dispute.recorded_at,
                        reason=dispute.reason,
                    ).single()
                )
            )

    def get_dispute(self, dispute_id: UUID) -> Dispute | None:
        cypher = """
            MATCH (d:Dispute {dispute_id: $id})-[:INVOLVES {slot: 1}]->(a:Claim)
                  -[:SUPPORTED_BY]->(sa:Source)
            MATCH (d)-[:INVOLVES {slot: 2}]->(b:Claim)-[:SUPPORTED_BY]->(sb:Source)
            RETURN d, a, b, sa, sb
        """
        with self.session() as session:
            return session.execute_read(
                lambda tx: read_dispute(tx.run(cypher, id=str(dispute_id)).single())
            )
