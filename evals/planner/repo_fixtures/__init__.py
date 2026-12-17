"""Synthetic planner "scan dossier" fixtures with KNOWN source paths (T-EVAL-2).

Every fixture is a :class:`RepoFixture`: a ``scan_dossier`` string the planner is
fed, plus the self-consistent ``known_paths`` set (every repo_file / readme path
that genuinely appears in that scan). Because we author both the dossier text and
its known-path set, source verification is actually checkable: a plan citing a
``source.path`` absent from ``known_paths`` is a real grounding failure (FR-A3),
not an artefact of fuzzy matching.

These fixtures invent NO external facts. They describe made-up-but-internally-
consistent repositories; nothing here is attributed to a real person, employer,
or project. ``readme`` sources use a README path; ``repo_file`` sources use a
source-file path. ``role_fundamental`` and ``resume`` sources are NOT verified
against ``known_paths`` (the first has no scan path, the second is checked by a
separate resume-grounding path, out of scope here).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class RepoFixture:
    """One synthetic repo scan + its known, self-consistent source paths."""

    name: str
    scan_dossier: str
    known_paths: frozenset[str]
    #: Short note on what a well-grounded plan for this scan should cite.
    expectation: str = ""
    role: str | None = None


def _fx(name: str, dossier: str, paths: list[str], *, expectation: str = "",
        role: str | None = None) -> RepoFixture:
    return RepoFixture(
        name=name,
        scan_dossier=dossier.strip(),
        known_paths=frozenset(paths),
        expectation=expectation,
        role=role,
    )


# --- 12 synthetic repo scan fixtures --------------------------------------
# Each dossier lists files the planner can ground on; known_paths mirrors the
# repo_file/readme paths named in the text (NOT role_fundamental, NOT resume).

REPO_FIXTURES: list[RepoFixture] = [
    _fx(
        "rag-search",
        """
        REPO: doc-search (Python)
        README.md: A retrieval-augmented search over PDF manuals using FAISS.
        FILES:
          - src/ingest.py        chunk + embed PDFs (sentence-transformers)
          - src/index.py         builds and persists the FAISS index
          - src/query.py         top-k retrieval + reranking
          - tests/test_query.py  recall@k unit tests
        LANGS: Python 92%, Shell 8%
        """,
        ["README.md", "src/ingest.py", "src/index.py", "src/query.py",
         "tests/test_query.py"],
        expectation="ground topics on src/index.py, src/query.py, src/ingest.py",
        role="ml engineer",
    ),
    _fx(
        "react-dashboard",
        """
        REPO: ops-dashboard (TypeScript)
        README.md: Real-time ops dashboard with WebSocket metrics + charts.
        FILES:
          - web/src/App.tsx           router + layout shell
          - web/src/useSocket.ts      WebSocket hook with reconnect/backoff
          - web/src/charts/Line.tsx   streaming line chart
          - web/src/api/client.ts     typed fetch wrapper
        LANGS: TypeScript 88%, CSS 12%
        """,
        ["README.md", "web/src/App.tsx", "web/src/useSocket.ts",
         "web/src/charts/Line.tsx", "web/src/api/client.ts"],
        expectation="ground on useSocket.ts (reconnect) + charts/Line.tsx",
        role="frontend engineer",
    ),
    _fx(
        "go-ratelimiter",
        """
        REPO: throttle (Go)
        README.md: A token-bucket rate limiter library with Redis backing.
        FILES:
          - limiter/bucket.go    in-memory token bucket
          - limiter/redis.go     distributed bucket backed by Redis Lua
          - limiter/bucket_test.go
          - cmd/bench/main.go    throughput benchmark
        LANGS: Go 100%
        """,
        ["README.md", "limiter/bucket.go", "limiter/redis.go",
         "limiter/bucket_test.go", "cmd/bench/main.go"],
        expectation="ground on limiter/redis.go (Lua atomicity) + bucket.go",
        role="backend engineer",
    ),
    _fx(
        "data-pipeline",
        """
        REPO: etl-nightly (Python)
        README.md: Nightly ETL moving events from Kafka to a star schema.
        FILES:
          - dags/nightly.py          Airflow DAG definition
          - etl/extract_kafka.py     consumer with offset checkpointing
          - etl/transform.py         dedupe + windowed aggregation
          - etl/load_warehouse.py    upsert into fact/dim tables
        LANGS: Python 97%, SQL 3%
        """,
        ["README.md", "dags/nightly.py", "etl/extract_kafka.py",
         "etl/transform.py", "etl/load_warehouse.py"],
        expectation="ground on extract_kafka.py checkpointing + transform dedupe",
        role="data engineer",
    ),
    _fx(
        "auth-service",
        """
        REPO: authn (Python / FastAPI)
        README.md: Stateless JWT auth service with refresh-token rotation.
        FILES:
          - app/tokens.py        issue/verify JWT, rotation logic
          - app/routes/login.py  login + refresh endpoints
          - app/deps.py          current-user dependency
          - migrations/0001.sql  users + refresh_tokens tables
        LANGS: Python 95%, SQL 5%
        """,
        ["README.md", "app/tokens.py", "app/routes/login.py", "app/deps.py",
         "migrations/0001.sql"],
        expectation="ground on tokens.py rotation + deps.py current-user",
        role="backend engineer",
    ),
    _fx(
        "mobile-notes",
        """
        REPO: quicknotes (Kotlin / Android)
        README.md: Offline-first notes app with background sync.
        FILES:
          - app/src/main/java/notes/NoteDao.kt     Room DAO
          - app/src/main/java/notes/SyncWorker.kt  WorkManager sync job
          - app/src/main/java/notes/NoteRepo.kt    offline-first repository
        LANGS: Kotlin 100%
        """,
        ["README.md",
         "app/src/main/java/notes/NoteDao.kt",
         "app/src/main/java/notes/SyncWorker.kt",
         "app/src/main/java/notes/NoteRepo.kt"],
        expectation="ground on SyncWorker.kt conflict resolution + NoteRepo.kt",
        role="mobile engineer",
    ),
    _fx(
        "cv-detector",
        """
        REPO: leaf-disease (Python)
        README.md: CNN classifier for crop-leaf disease from phone photos.
        FILES:
          - model/train.py        training loop + augmentation
          - model/net.py          small CNN architecture
          - serve/infer.py        ONNX inference server
          - data/README.md        dataset licensing + split policy
        LANGS: Python 100%
        """,
        ["README.md", "model/train.py", "model/net.py", "serve/infer.py",
         "data/README.md"],
        expectation="ground on model/net.py architecture + serve/infer.py ONNX",
        role="ml engineer",
    ),
    _fx(
        "cli-tool",
        """
        REPO: dirstat (Rust)
        README.md: Fast parallel directory size analyser.
        FILES:
          - src/main.rs        CLI arg parsing
          - src/walk.rs        parallel directory walk (rayon)
          - src/format.rs      human-readable size formatting
          - benches/walk.rs    criterion benchmark
        LANGS: Rust 100%
        """,
        ["README.md", "src/main.rs", "src/walk.rs", "src/format.rs",
         "benches/walk.rs"],
        expectation="ground on src/walk.rs parallelism + benches/walk.rs",
        role="systems engineer",
    ),
    _fx(
        "graphql-api",
        """
        REPO: catalog-gql (TypeScript / Node)
        README.md: GraphQL product catalog with DataLoader batching.
        FILES:
          - src/schema.graphql       type definitions
          - src/resolvers/product.ts product resolver + DataLoader
          - src/loaders.ts           per-request DataLoader factory
          - src/server.ts            Apollo server bootstrap
        LANGS: TypeScript 100%
        """,
        ["README.md", "src/schema.graphql", "src/resolvers/product.ts",
         "src/loaders.ts", "src/server.ts"],
        expectation="ground on loaders.ts N+1 batching + resolvers/product.ts",
        role="backend engineer",
    ),
    _fx(
        "infra-terraform",
        """
        REPO: cloud-infra (HCL / Terraform)
        README.md: Terraform modules for a VPC + autoscaling web tier.
        FILES:
          - modules/vpc/main.tf       subnets + routing
          - modules/asg/main.tf       launch template + autoscaling group
          - envs/prod/main.tf         prod composition
          - README.md                 module usage
        LANGS: HCL 100%
        """,
        ["README.md", "modules/vpc/main.tf", "modules/asg/main.tf",
         "envs/prod/main.tf"],
        expectation="ground on modules/asg/main.tf scaling policy + vpc routing",
        role="devops engineer",
    ),
    _fx(
        "game-pathfinding",
        """
        REPO: grid-ai (C++)
        README.md: A* and JPS pathfinding on tile grids with visual debugger.
        FILES:
          - src/astar.cpp       A* with binary-heap open set
          - src/jps.cpp         jump-point search optimisation
          - src/grid.hpp        grid + neighbour iteration
          - tools/viz.cpp       SDL visual debugger
        LANGS: C++ 100%
        """,
        ["README.md", "src/astar.cpp", "src/jps.cpp", "src/grid.hpp",
         "tools/viz.cpp"],
        expectation="ground on src/jps.cpp optimisation vs src/astar.cpp",
        role="game engineer",
    ),
    _fx(
        "streaming-ingest",
        """
        REPO: clickstream (Scala / Spark)
        README.md: Structured-streaming clickstream aggregation to Delta Lake.
        FILES:
          - src/main/scala/Ingest.scala      Kafka structured stream
          - src/main/scala/Sessionize.scala  sessionization window
          - src/main/scala/Sink.scala        Delta Lake sink + checkpoint
        LANGS: Scala 100%
        """,
        ["README.md", "src/main/scala/Ingest.scala",
         "src/main/scala/Sessionize.scala", "src/main/scala/Sink.scala"],
        expectation="ground on Sessionize.scala watermarking + Sink checkpoint",
        role="data engineer",
    ),
]


def fixture_by_name(name: str) -> RepoFixture:
    """Return the fixture with ``name`` (raises KeyError if absent)."""
    for fx in REPO_FIXTURES:
        if fx.name == name:
            return fx
    raise KeyError(name)
