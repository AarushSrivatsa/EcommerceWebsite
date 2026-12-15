"""Section listing, editing, rendering and deletion routes."""
import asyncio
import mimetypes
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update

import deps
import database.storage as storage
import media.video_service as video_service
from media.section_visuals import source_visual_assets
from config import IMAGES_BUCKET, AUDIOS_BUCKET, VIDEOS_BUCKET
from database.initialization import SessionLocal
from database.models import Section, State

router = APIRouter(prefix="/scripts/{script_id}/sections", tags=["sections"])


class SectionOut(BaseModel):
    position: int
    text: str
    title: str | None
    word_count: int
    image_prompt: str | None
    image_metadata: dict | None
    image_url: str | None
    image_is_override: bool = False
    audio_url: str | None
    video_url: str | None
    credits_url: str | None
    subtitle_url: str | None
    video_status: str
    video_error: str | None
    updated_at: datetime | None
    sources: list[dict] = Field(default_factory=list)
    visual_plan: list[dict] = Field(default_factory=list)
    similarity_score: float | None = None
    similarity_threshold: float | None = None
    grounding_score: float | None = None
    grounding_feedback: str | None = None


async def section_out(section: Section) -> SectionOut:
    visual_plan = section.visual_plan or []
    beat_urls, beat_video_urls, character_urls, foreground_urls = await asyncio.gather(
        asyncio.gather(*[
            storage.url(IMAGES_BUCKET, beat.get("image_path"))
            for beat in visual_plan
        ]),
        asyncio.gather(*[
            storage.url(VIDEOS_BUCKET, beat.get("video_clip_path"))
            for beat in visual_plan
        ]),
        asyncio.gather(*[
            storage.url(IMAGES_BUCKET, beat.get("character_path"))
            for beat in visual_plan
        ]),
        asyncio.gather(*[
            storage.url(IMAGES_BUCKET, beat.get("foreground_path"))
            for beat in visual_plan
        ]),
    )
    visual_plan = [
        {
            **{
                key: value for key, value in beat.items()
                if key not in {"image_path", "video_clip_path", "character_path", "foreground_path"}
            },
            "image_url": image_url,
            "video_clip_url": video_url,
            "character_url": character_url,
            "foreground_url": foreground_url,
        }
        for beat, image_url, video_url, character_url, foreground_url
        in zip(visual_plan, beat_urls, beat_video_urls, character_urls, foreground_urls)
    ]
    image_url, audio_url, video_url, credits_url, subtitle_url = await asyncio.gather(
        storage.url(IMAGES_BUCKET, section.image_path),
        storage.url(AUDIOS_BUCKET, section.audio_path),
        storage.url(VIDEOS_BUCKET, section.video_path),
        storage.url(VIDEOS_BUCKET, section.credits_path),
        storage.url(VIDEOS_BUCKET, section.subtitle_path),
    )
    # Display the user-facing lead-image override on storyboard beat one. The
    # database still retains the underlying beat image as a fallback when the
    # override is removed, so the storyboard never loses its sourced asset.
    if visual_plan and image_url:
        visual_plan[0]["image_url"] = image_url

    return SectionOut(
        position=section.position,
        text=section.text,
        title=section.title,
        word_count=section.word_count,
        image_prompt=section.image_prompt,
        image_metadata=section.image_metadata,
        image_url=image_url,
        image_is_override=bool(
            section.image_path and (
                (section.image_metadata or {}).get("origin") == "user"
                or not (section.visual_plan or [])
                or section.image_path != (section.visual_plan or [{}])[0].get("image_path")
            )
        ),
        audio_url=audio_url,
        video_url=video_url,
        credits_url=credits_url,
        subtitle_url=subtitle_url,
        video_status=section.video_status,
        video_error=section.video_error,
        updated_at=section.updated_at,
        sources=section.sources or [],
        visual_plan=visual_plan,
        similarity_score=section.similarity_score,
        similarity_threshold=section.similarity_threshold,
        grounding_score=section.grounding_score,
        grounding_feedback=section.grounding_feedback,
    )


@router.get("", response_model=list[SectionOut])
async def list_sections(script_id: uuid.UUID):
    await deps.script_or_404(script_id)
    async with SessionLocal() as session:
        sections = list((
            await session.execute(
                select(Section)
                .where(Section.state_id == script_id)
                .order_by(Section.position)
            )
        ).scalars())
    return [await section_out(section) for section in sections]


@router.get("/{position}", response_model=SectionOut)
async def get_section(script_id: uuid.UUID, position: int):
    return await section_out(await deps.section_or_404(script_id, position))


class SectionCreate(BaseModel):
    text: str = Field(min_length=1)
    title: str | None = Field(default=None, max_length=100)
    position: int | None = Field(default=None, ge=1)


@router.post("", response_model=SectionOut, status_code=201)
async def add_section(script_id: uuid.UUID, body: SectionCreate):
    from aiagent.nodes import embed, make_visual_plan, similarity_limit

    state = await deps.script_or_404(script_id)
    deps.require_idle(state)
    text = body.text.strip()
    embedding, visual_plan = await asyncio.gather(
        embed(text), make_visual_plan(text, state.render_mode, state.video_type)
    )
    first = visual_plan[0] if visual_plan else {}
    title = (
        body.title.strip()
        if body.title and body.title.strip()
        else " ".join(str(first.get("section_title") or "").split())[:100]
        or " ".join(text.split()[:9])[:100]
    )
    image_prompt = (
        " ".join(str(first.get("image_search_query") or first.get("visual") or "").split())[:500]
        or text[:180]
    )
    enriched_plan, image_path, image_metadata, obsolete_paths, new_paths = (
        await source_visual_assets(
            script_id,
            0,
            visual_plan,
        )
    )

    try:
        async with SessionLocal() as session:
            count = await session.scalar(
                select(func.count()).select_from(Section).where(Section.state_id == script_id)
            )
            position = body.position or count + 1
            if position > count + 1:
                raise HTTPException(422, f"position must be between 1 and {count + 1}")

            # Shift through negative positions to avoid the unique (state_id, position) constraint.
            await session.execute(
                update(Section)
                .where(Section.state_id == script_id, Section.position >= position)
                .values(position=-(Section.position + 1))
            )
            await session.execute(
                update(Section)
                .where(Section.state_id == script_id, Section.position < 0)
                .values(position=-Section.position)
            )

            distance = Section.embedding.cosine_distance(embedding)
            nearest = await session.scalar(
                select(func.min(distance)).where(Section.state_id == script_id)
            )
            section = Section(
                state_id=script_id,
                position=position,
                text=text,
                title=title,
                word_count=len(text.split()),
                embedding=embedding,
                image_prompt=image_prompt,
                image_path=image_path,
                image_metadata=image_metadata,
                render_mode=state.render_mode,
                similarity_score=None if nearest is None else max(0.0, min(1.0, float(1 - nearest))),
                similarity_threshold=similarity_limit(deps.state_from_row(state)),
                sources=[],
                visual_plan=enriched_plan,
                video_status="pending",
                content_rev=1,
            )
            session.add(section)
            await session.flush()
            new_count = count + 1
            await session.execute(
                update(State)
                .where(State.id == script_id)
                .values(total_sections=new_count, sections_completed=new_count)
            )
            await session.execute(
                update(State)
                .where(State.id == script_id, State.final_video_status == "ready")
                .values(final_video_status="outdated")
            )
            await session.commit()
            await session.refresh(section)
    except Exception:
        if new_paths:
            await storage.delete_quiet(IMAGES_BUCKET, new_paths)
        raise

    if obsolete_paths:
        await storage.delete_quiet(IMAGES_BUCKET, obsolete_paths)
    return await section_out(section)


class SectionUpdate(BaseModel):
    text: str | None = Field(default=None, min_length=1)
    title: str | None = Field(default=None, max_length=100)


@router.patch("/{position}", response_model=SectionOut)
async def edit_section(script_id: uuid.UUID, position: int, body: SectionUpdate):
    from aiagent.nodes import embed, make_visual_plan, similarity_limit

    state = await deps.script_or_404(script_id)
    deps.require_idle(state)
    existing = await deps.section_or_404(script_id, position)
    if existing.video_status == "processing":
        raise HTTPException(409, "wait for the current section preview to finish before editing")
    if body.text is None and body.title is None:
        raise HTTPException(422, "provide a title or narration change")

    text = (body.text if body.text is not None else existing.text).strip()
    title = (body.title if body.title is not None else (existing.title or "")).strip()
    if not title:
        raise HTTPException(422, "section title cannot be empty")
    text_changed = text != existing.text

    new_paths: list[str] = []
    obsolete_paths: list[str] = []
    obsolete_clip_paths = [
        str(beat.get("video_clip_path"))
        for beat in (existing.visual_plan or [])
        if text_changed and beat.get("video_clip_path")
    ]
    obsolete_overlay_paths = [
        str(beat.get(field))
        for beat in (existing.visual_plan or [])
        for field in ("character_path", "foreground_path")
        if text_changed and beat.get(field)
    ]
    if text_changed:
        embedding, visual_plan = await asyncio.gather(
            embed(text), make_visual_plan(text, existing.render_mode or state.render_mode, state.video_type)
        )
        first = visual_plan[0] if visual_plan else {}
        image_prompt = (
            " ".join(str(first.get("image_search_query") or first.get("visual") or "").split())[:500]
            or text[:180]
        )
        enriched_plan, image_path, image_metadata, obsolete_paths, new_paths = (
            await source_visual_assets(
                script_id,
                position,
                visual_plan,
                previous_section=existing,
            )
        )
        sources = []
        grounding_score = None
        grounding_feedback = None
    else:
        embedding = existing.embedding
        image_prompt = existing.image_prompt
        enriched_plan = [dict(beat) for beat in (existing.visual_plan or [])]
        if enriched_plan:
            enriched_plan[0]["section_title"] = title
        image_path = existing.image_path
        image_metadata = existing.image_metadata
        sources = existing.sources or []
        grounding_score = existing.grounding_score
        grounding_feedback = existing.grounding_feedback

    try:
        async with SessionLocal() as session:
            if text_changed:
                distance = Section.embedding.cosine_distance(embedding)
                nearest = await session.scalar(
                    select(func.min(distance)).where(
                        Section.state_id == script_id,
                        Section.position != position,
                    )
                )
                similarity_score = None if nearest is None else max(0.0, min(1.0, float(1 - nearest)))
            else:
                similarity_score = existing.similarity_score

            await session.execute(
                update(Section)
                .where(Section.state_id == script_id, Section.position == position)
                .values(
                    text=text,
                    title=title,
                    word_count=len(text.split()),
                    embedding=embedding,
                    image_prompt=image_prompt,
                    image_path=image_path,
                    image_metadata=image_metadata,
                    sources=sources,
                    visual_plan=enriched_plan,
                    render_mode=existing.render_mode or state.render_mode,
                    similarity_score=similarity_score,
                    similarity_threshold=similarity_limit(deps.state_from_row(state)),
                    grounding_score=grounding_score,
                    grounding_feedback=grounding_feedback,
                    content_rev=Section.content_rev + 1,
                    video_status="pending",
                    video_error=None,
                )
            )
            await session.execute(
                update(State)
                .where(State.id == script_id, State.final_video_status == "ready")
                .values(final_video_status="outdated")
            )
            await session.commit()
            section = (
                await session.execute(
                    select(Section).where(
                        Section.state_id == script_id,
                        Section.position == position,
                    )
                )
            ).scalar_one_or_none()
    except Exception:
        if new_paths:
            await storage.delete_quiet(IMAGES_BUCKET, new_paths)
        raise

    if section is None:
        raise HTTPException(404, f"section {position} not found")
    if obsolete_paths:
        await storage.delete_quiet(IMAGES_BUCKET, obsolete_paths)
    if obsolete_clip_paths:
        await storage.delete_quiet(VIDEOS_BUCKET, obsolete_clip_paths)
    if obsolete_overlay_paths:
        await storage.delete_quiet(IMAGES_BUCKET, obsolete_overlay_paths)
    return await section_out(section)

class RewriteIn(BaseModel):
    instruction: str = Field(min_length=1)


@router.post("/{position}/rewrite", response_model=SectionOut)
async def rewrite_section(script_id: uuid.UUID, position: int, body: RewriteIn):
    state = await deps.script_or_404(script_id)
    section_before = await deps.section_or_404(script_id, position)
    old_clip_paths = {
        str(beat.get("video_clip_path"))
        for beat in (section_before.visual_plan or [])
        if beat.get("video_clip_path")
    }
    old_overlay_paths = {
        str(beat.get(field))
        for beat in (section_before.visual_plan or [])
        for field in ("character_path", "foreground_path")
        if beat.get(field)
    }

    async with SessionLocal() as session:
        count = await session.scalar(
            select(func.count()).select_from(Section).where(Section.state_id == script_id)
        )
        claimed = (
            await session.execute(
                update(State)
                .where(State.id == script_id, State.generation_status != "generating")
                .values(generation_status="generating", generation_error=None)
                .returning(State.id)
            )
        ).scalar_one_or_none()
        await session.commit()

    if claimed is None:
        raise HTTPException(409, "the script is being generated, try again when it is done")

    try:
        base = deps.state_from_row(
            state,
            user_prompted_sectional_changes={position: body.instruction.strip()},
            sections_completed=count,
            total_sections=count,
            generator_response=None,
            generated_response_title=None,
            generated_response_word_count=None,
            similarity_score=None,
            current_section=None,
            next_step=None,
            rewrite_attempts=0,
        )
        await deps.run_graph(base)
    except Exception as exc:
        deps.log.exception("rewrite failed for %s section %s", script_id, position)
        async with SessionLocal() as session:
            await session.execute(
                update(State)
                .where(State.id == script_id)
                .values(generation_status="ready")
            )
            await session.commit()
        raise HTTPException(502, f"rewrite failed: {type(exc).__name__}: {exc}")

    async with SessionLocal() as session:
        await session.execute(
            update(State)
            .where(State.id == script_id)
            .values(generation_status="ready")
        )
        await session.execute(
            update(State)
            .where(State.id == script_id, State.final_video_status == "ready")
            .values(final_video_status="outdated")
        )
        await session.commit()
        section = (
            await session.execute(
                select(Section).where(
                    Section.state_id == script_id,
                    Section.position == position,
                )
            )
        ).scalar_one_or_none()

    if section is None:
        raise HTTPException(404, f"section {position} not found")
    current_clip_paths = {
        str(beat.get("video_clip_path"))
        for beat in (section.visual_plan or [])
        if beat.get("video_clip_path")
    }
    stale_clip_paths = sorted(old_clip_paths - current_clip_paths)
    if stale_clip_paths:
        await storage.delete_quiet(VIDEOS_BUCKET, stale_clip_paths)
    current_overlay_paths = {
        str(beat.get(field))
        for beat in (section.visual_plan or [])
        for field in ("character_path", "foreground_path")
        if beat.get(field)
    }
    stale_overlay_paths = sorted(old_overlay_paths - current_overlay_paths)
    if stale_overlay_paths:
        await storage.delete_quiet(IMAGES_BUCKET, stale_overlay_paths)
    return await section_out(section)


@router.post("/{position}/render", response_model=SectionOut, status_code=202)
async def render_section(script_id: uuid.UUID, position: int):
    state = await deps.script_or_404(script_id)
    deps.require_idle(state)
    section = await deps.section_or_404(script_id, position)
    if section.video_status == "processing":
        raise HTTPException(409, "this section's video is already being built")

    async with SessionLocal() as session:
        await session.execute(
            update(Section)
            .where(Section.id == section.id)
            .values(
                content_rev=Section.content_rev + 1,
                video_status="pending",
                video_error=None,
            )
        )
        await session.execute(
            update(State)
            .where(State.id == script_id, State.final_video_status == "ready")
            .values(final_video_status="outdated")
        )
        await session.commit()
        updated = await session.get(Section, section.id)

    deps.spawn(video_service.render_section_video(section.id))
    return await section_out(updated)


@router.delete("/{position}", status_code=204)
async def delete_section(script_id: uuid.UUID, position: int):
    state = await deps.script_or_404(script_id)
    deps.require_idle(state)

    async with SessionLocal() as session:
        section = (
            await session.execute(
                select(Section)
                .where(
                    Section.state_id == script_id,
                    Section.position == position,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if section is None:
            raise HTTPException(404, f"section {position} not found")

        image_path, audio_path, video_path, credits_path, subtitle_path = (
            section.image_path, section.audio_path, section.video_path,
            section.credits_path, section.subtitle_path,
        )
        beat_image_paths = [
            beat.get("image_path") for beat in (section.visual_plan or [])
            if beat.get("image_path")
        ]
        beat_video_paths = [
            beat.get("video_clip_path") for beat in (section.visual_plan or [])
            if beat.get("video_clip_path")
        ]
        beat_overlay_paths = [
            beat.get(field) for beat in (section.visual_plan or [])
            for field in ("character_path", "foreground_path")
            if beat.get(field)
        ]
        await session.delete(section)
        await session.flush()

        # Close the position gap without colliding with the unique constraint.
        await session.execute(
            update(Section)
            .where(Section.state_id == script_id, Section.position >= position + 1)
            .values(position=-(Section.position - 1))
        )
        await session.execute(
            update(Section)
            .where(Section.state_id == script_id, Section.position < 0)
            .values(position=-Section.position)
        )

        count = await session.scalar(
            select(func.count()).select_from(Section).where(Section.state_id == script_id)
        )
        await session.execute(
            update(State)
            .where(State.id == script_id)
            .values(
                total_sections=count,
                sections_completed=count,
                final_video_status=(
                    "outdated" if state.final_video_status == "ready"
                    else state.final_video_status
                ),
            )
        )
        await session.commit()

    await storage.delete_quiet(IMAGES_BUCKET, [image_path, *beat_image_paths, *beat_overlay_paths])
    await storage.delete_quiet(AUDIOS_BUCKET, [audio_path])
    await storage.delete_quiet(VIDEOS_BUCKET, [video_path, credits_path, subtitle_path, *beat_video_paths])
