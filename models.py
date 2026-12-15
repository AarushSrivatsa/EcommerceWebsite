from __future__ import annotations
import uuid
from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, JSON, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

class Base(DeclarativeBase):
    pass

def uuid_column():
    return mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))

class Project(Base):
    __tablename__ = "studio_projects"
    id: Mapped[str] = uuid_column()
    topic: Mapped[str] = mapped_column(Text)
    video_type: Mapped[str] = mapped_column(String(20), default="facts")
    style: Mapped[str] = mapped_column(String(30), default="sleep")
    target_minutes: Mapped[int] = mapped_column(Integer, default=5)
    words_per_minute: Mapped[int] = mapped_column(Integer, default=110)
    voice: Mapped[str] = mapped_column(String(80), default="Zoey")
    status: Mapped[str] = mapped_column(String(40), default="queued")
    stage: Mapped[str] = mapped_column(String(40), default="research")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str] = mapped_column(Text, default="Queued for research")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    outline: Mapped[list | None] = mapped_column(JSON, nullable=True)
    working_title: Mapped[str | None] = mapped_column(String(180), nullable=True)
    creative_direction: Mapped[str | None] = mapped_column(Text, nullable=True)
    outline_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    script_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    storyboard_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    final_cut_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    final_video_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    captions_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    thumbnail_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    publish_kit: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    chapters: Mapped[list["Chapter"]] = relationship(back_populates="project", cascade="all, delete-orphan", order_by="Chapter.position")
    scenes: Mapped[list["Scene"]] = relationship(back_populates="project", cascade="all, delete-orphan", order_by="Scene.position")
    sources: Mapped[list["Source"]] = relationship(back_populates="project", cascade="all, delete-orphan")

class Chapter(Base):
    __tablename__ = "studio_chapters"
    id: Mapped[str] = uuid_column()
    project_id: Mapped[str] = mapped_column(ForeignKey("studio_projects.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(180))
    brief: Mapped[str] = mapped_column(Text)
    narration: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    sources: Mapped[list] = mapped_column(JSON, default=list)
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(24), default="draft")
    project: Mapped[Project] = relationship(back_populates="chapters")

class Scene(Base):
    __tablename__ = "studio_scenes"
    id: Mapped[str] = uuid_column()
    project_id: Mapped[str] = mapped_column(ForeignKey("studio_projects.id", ondelete="CASCADE"), index=True)
    chapter_id: Mapped[str] = mapped_column(ForeignKey("studio_chapters.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, index=True)
    chapter_position: Mapped[int] = mapped_column(Integer)
    narration: Mapped[str] = mapped_column(Text)
    visual_direction: Mapped[str] = mapped_column(Text, default="")
    image_query: Mapped[str] = mapped_column(Text, default="")
    image_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_credit: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    audio_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    video_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration: Mapped[float] = mapped_column(Float, default=0)
    status: Mapped[str] = mapped_column(String(24), default="planned")
    project: Mapped[Project] = relationship(back_populates="scenes")

class Source(Base):
    __tablename__ = "studio_sources"
    id: Mapped[str] = uuid_column()
    project_id: Mapped[str] = mapped_column(ForeignKey("studio_projects.id", ondelete="CASCADE"), index=True)
    chapter_id: Mapped[str | None] = mapped_column(ForeignKey("studio_chapters.id", ondelete="CASCADE"), nullable=True)
    title: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    domain: Mapped[str] = mapped_column(String(180), default="")
    excerpt: Mapped[str] = mapped_column(Text, default="")
    project: Mapped[Project] = relationship(back_populates="sources")

class Job(Base):
    __tablename__ = "studio_jobs"
    id: Mapped[str] = uuid_column()
    project_id: Mapped[str] = mapped_column(ForeignKey("studio_projects.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
