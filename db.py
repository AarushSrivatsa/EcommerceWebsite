from sqlalchemy import create_engine, text, select
from sqlalchemy.orm import sessionmaker
from config import DATABASE_URL
from models import Base, Job, Project
import uuid

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is required")

url = DATABASE_URL
if url.startswith("postgres://"):
    url = "postgresql+psycopg://" + url[len("postgres://"):]
elif url.startswith("postgresql://"):
    url = "postgresql+psycopg://" + url[len("postgresql://"):]
engine = create_engine(
    url,
    pool_size=2,
    max_overflow=0,
    pool_recycle=1800,
    pool_pre_ping=True,
    connect_args={"sslmode": "require"},
)
Session = sessionmaker(bind=engine, expire_on_commit=False)

def initialize_database():
    # One-time reset of tables owned by the retired application. Storage buckets
    # and their objects are deliberately not touched.
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE IF NOT EXISTS studio_schema_migrations "
            "(version VARCHAR(80) PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
        )
        done = conn.execute(
            text("SELECT 1 FROM studio_schema_migrations WHERE version = 'studio_v1'")
        ).first()
        if not done:
            conn.exec_driver_sql(
                "DROP TABLE IF EXISTS youtube_channels, research_chunks, sections, states CASCADE"
            )
            Base.metadata.create_all(bind=conn)
            conn.execute(
                text("INSERT INTO studio_schema_migrations(version) VALUES ('studio_v1')")
            )
        else:
            Base.metadata.create_all(bind=conn)

def enqueue(session, project_id: str, kind: str):
    # Persist pending parent rows before inserting a job with a project_id FK.
    # This matters when enqueue() is called in the same transaction that creates
    # a project: without this flush, PostgreSQL can receive the job INSERT first.
    session.flush()
    session.add(Job(id=str(uuid.uuid4()), project_id=project_id, kind=kind, status="queued"))
    project = session.get(Project, project_id)
    if project:
        project.status = "queued"
        project.stage = kind
        project.error = None
        project.message = "Queued: " + kind

def recover_jobs():
    with Session.begin() as session:
        session.execute(text("UPDATE studio_jobs SET status='queued' WHERE status='processing'"))
        session.execute(text("UPDATE studio_scenes SET status='planned' WHERE status='rendering'"))
        session.execute(text("UPDATE studio_projects SET status='queued', error=NULL WHERE status='processing'"))
