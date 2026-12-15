<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AddSectionModal from '@/components/AddSectionModal.vue'
import AppIcon from '@/components/AppIcon.vue'
import BaseModal from '@/components/BaseModal.vue'
import ConfirmModal from '@/components/ConfirmModal.vue'
import RewriteModal from '@/components/RewriteModal.vue'
import SectionImage from '@/components/SectionImage.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import YoutubeUploadPanel from '@/components/YoutubeUploadPanel.vue'
import { voices } from '@/data/options'
import { countWords, formatDate, formatDuration, speakingSeconds } from '@/lib/format'
import { useToast } from '@/lib/toast'
import { usePolling } from '@/lib/usePolling'
import { errorMessage } from '@/services/api'
import { projectsStore } from '@/stores/projectsStore'
import type { Project } from '@/types'

const route = useRoute()
const router = useRouter()
const { push } = useToast()

const id = computed(() => String(route.params.id))
const project = computed(() => projectsStore.getProject(id.value))
const sections = computed(() => projectsStore.getSections(id.value))
const totalWords = computed(() => projectsStore.totalWords(id.value))
const runtime = computed(() => formatDuration(speakingSeconds(totalWords.value, project.value?.wordsPerMinute ?? 150)))

const loading = ref(true)
const loadError = ref<string | null>(null)
const busy = ref(false)

type Tab = 'sections' | 'video' | 'settings'
const tab = ref<Tab>('sections')
const tabs: { value: Tab; label: string }[] = [
  { value: 'sections', label: 'Sections' },
  { value: 'video', label: 'Video & publish' },
  { value: 'settings', label: 'Settings' },
]

async function run<T>(fn: () => Promise<T>, ok?: string): Promise<boolean> {
  busy.value = true
  try {
    await fn()
    if (ok) push(ok, 'success')
    return true
  } catch (e) {
    push(errorMessage(e), 'error', 6000)
    return false
  } finally {
    busy.value = false
  }
}

// ---- loading + polling (while videos are being built) ----
const working = computed(
  () =>
    project.value?.generationStatus === 'generating' ||
    project.value?.finalVideoStatus === 'processing' ||
    sections.value.some((s) => s.videoStatus === 'processing'),
)

// After an edit the backend needs a moment before it reports "processing": keep looking for a while.
let lookUntil = 0
function watchRender() {
  lookUntil = Date.now() + 20000
  poller.start()
}

const poller = usePolling(async () => {
  await projectsStore.refreshProject(id.value)
  await projectsStore.loadSections(id.value)
  if (!working.value && Date.now() > lookUntil) poller.stop()
}, 3000)

watch(working, (w) => w && poller.start()) // the poller stops itself once nothing is running

async function load() {
  poller.stop()
  loading.value = true
  loadError.value = null
  try {
    await projectsStore.refreshProject(id.value)
    await projectsStore.loadSections(id.value)
    if (working.value) poller.start()
  } catch (e) {
    loadError.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}
watch(id, load, { immediate: true })

// ---- sections ----
const editing = ref<number | null>(null)
const editText = ref('')
const editTitle = ref('')
const sectionToDelete = ref<number | null>(null)
const renderingSection = ref<number | null>(null)

function startEdit(position: number) {
  editing.value = position
  const section = sections.value.find((s) => s.position === position)
  editText.value = section?.text ?? ''
  editTitle.value = section?.title ?? ''
}
async function saveEdit() {
  const position = editing.value
  if (position === null || !editText.value.trim() || !editTitle.value.trim()) return
  if (await run(() => projectsStore.updateSectionContent(id.value, position, editText.value.trim(), editTitle.value.trim()), `Section ${position} saved`)) {
    editing.value = null
    await projectsStore.refreshProject(id.value).catch(() => {})
    watchRender()
  }
}
async function confirmDeleteSection() {
  const position = sectionToDelete.value
  sectionToDelete.value = null
  if (position !== null) await run(() => projectsStore.removeSection(id.value, position))
}

async function uploadBeatVideo(event: Event, position: number, beatIndex: number) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (!file.name.toLowerCase().endsWith('.mp4')) {
    push('Upload an MP4 video clip.', 'error', 5000)
    return
  }
  if (file.size > 50 * 1024 * 1024) {
    push('Video clips must be 50 MB or smaller.', 'error', 5000)
    return
  }
  if (await run(
    () => projectsStore.setBeatVideoClip(id.value, position, beatIndex, file),
    `Video clip attached to beat ${beatIndex + 1}`,
  )) watchRender()
}

async function removeBeatVideo(position: number, beatIndex: number) {
  if (await run(
    () => projectsStore.removeBeatVideoClip(id.value, position, beatIndex),
    `Video clip removed from beat ${beatIndex + 1}`,
  )) watchRender()
}

async function uploadBeatOverlay(event: Event, position: number, beatIndex: number, kind: 'character' | 'foreground') {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (!file.name.toLowerCase().endsWith('.png')) {
    push('Upload a transparent PNG image.', 'error', 5000)
    return
  }
  if (file.size > 15 * 1024 * 1024) {
    push('Transparent PNG overlays must be 15 MB or smaller.', 'error', 5000)
    return
  }
  const label = kind === 'character' ? 'Character' : 'Foreground layer'
  if (await run(
    () => projectsStore.setBeatOverlay(id.value, position, beatIndex, kind, file),
    `${label} added to beat ${beatIndex + 1}`,
  )) watchRender()
}

async function removeBeatOverlay(position: number, beatIndex: number, kind: 'character' | 'foreground') {
  const label = kind === 'character' ? 'Character' : 'Foreground layer'
  if (await run(
    () => projectsStore.removeBeatOverlay(id.value, position, beatIndex, kind),
    `${label} removed from beat ${beatIndex + 1}`,
  )) watchRender()
}
// ---- request changes (AI rewrite) ----
const changeTarget = ref<number | null>(null)
const rewriting = ref(false)
async function applyChange(instruction: string) {
  const position = changeTarget.value
  if (position === null) return
  rewriting.value = true
  try {
    await projectsStore.rewriteSection(id.value, position, instruction)
    await projectsStore.refreshProject(id.value)
    push(`Section ${position} rewritten`, 'success')
    changeTarget.value = null
    watchRender()
  } catch (e) {
    push(errorMessage(e), 'error', 6000)
  } finally {
    rewriting.value = false
  }
}

// ---- add a section at the end ----
const adding = ref(false)
async function addSection(text: string) {
  if (await run(() => projectsStore.addSection(id.value, text), 'Section added')) {
    adding.value = false
    watchRender()
  }
}

// ---- writing stopped half way (error, server restart): carry on where it stopped ----
async function continueWriting() {
  if (await run(() => projectsStore.resumeGeneration(id.value))) watchRender()
}

// ---- videos: nothing is built until you press a button ----
const writing = computed(() => project.value?.generationStatus === 'generating')
const videoStatus = computed(() => project.value?.finalVideoStatus ?? 'none')
const pendingSections = computed(() => sections.value.filter((s) => s.videoStatus !== 'ready').length)
const rendering = computed(() => sections.value.some((s) => s.videoStatus === 'processing'))
const canBuild = computed(() =>
  !busy.value &&
  project.value?.generationStatus === 'ready' &&
  sections.value.length > 0 &&
  (project.value?.renderMode !== 'image' || sections.value.every((section) => !!section.imageUrl)) &&
  videoStatus.value !== 'processing'
)
const processingSections = computed(() => sections.value.filter((section) => section.videoStatus === 'processing').length)
const missingImageSections = computed(() => project.value?.renderMode === 'image' ? sections.value.filter((section) => !section.imageUrl).length : 0)
async function renderSection(position: number) {
  renderingSection.value = position
  try {
    if (await run(() => projectsStore.rerenderSection(id.value, position), `Section ${position} preview queued`)) watchRender()
  } finally {
    renderingSection.value = null
  }
}

async function buildVideo() {
  if (await run(() => projectsStore.convertIntoVideo(id.value))) {
    tab.value = 'video'
    watchRender()
  }
}
async function removeVideo() {
  await run(() => projectsStore.deleteFinalVideo(id.value), 'Final video deleted')
}

// ---- settings ----
const voice = ref('')
const wpm = ref(150)
const similarity = ref(88)
const renderMode = ref<Project['renderMode']>('documentary')
const renderModeOptions = {
  image: { label: 'Legacy still image', description: 'One still image and a title card.' },
  documentary: { label: 'Cinematic documentary', description: 'Archival visuals, evidence-board compositions and maps.' },
  explainer: { label: 'Modern YouTube explainer', description: 'Diagrams, counters, visual comparisons and clear teaching scenes.' },
  motion_graphics: { label: 'Animated motion graphics', description: 'Kinetic typography, animated diagrams, counters and connected visual explanations.' },
  map_timeline: { label: 'Animated map timeline', description: 'Source-backed map routes, locations, event markers and chronology.' },
  living_illustration: { label: 'Living illustrations', description: 'Painterly artwork, illustrated scenes and gentle camera movement.' },
  editorial: { label: 'Editorial motion graphics', description: 'Paper, documents, typography and animated annotations.' },
  cinematic: { label: 'Cinematic storytelling', description: 'Image-led scenes, deliberate camera moves and atmospheric sound.' },
  sleep: { label: 'Facts to fall asleep to', description: 'Slow narration, long pauses, serene imagery and a soft ambient bed.' },
} as const
const renderModeMeta = computed(() => renderModeOptions[project.value?.renderMode ?? 'documentary'])
const generationProgress = computed(() => {
  const p = project.value
  if (!p || !p.totalSections) return 0
  return Math.min(100, Math.round((p.sectionsCompleted / p.totalSections) * 100))
})
watch(
  () => project.value?.id,
  () => {
    const p = project.value
    if (!p) return
    voice.value = p.voiceModel
    wpm.value = p.wordsPerMinute
    similarity.value = Math.round(p.similarityThreshold * 100)
    renderMode.value = p.renderMode
  },
  { immediate: true },
)
const mediaSettingsChanged = computed(() => !!project.value && (
  voice.value !== project.value.voiceModel ||
  wpm.value !== project.value.wordsPerMinute ||
  renderMode.value !== project.value.renderMode
))
const settingsChanged = computed(() => !!project.value && (
  mediaSettingsChanged.value || similarity.value !== Math.round(project.value.similarityThreshold * 100)
))

async function saveSettings() {
  const needsRerender = mediaSettingsChanged.value
  const message = needsRerender
    ? 'Settings saved. Rebuilding every section with the selected voice, pace and production style.'
    : 'Similarity limit saved. It applies to future sections and AI rewrites.'
  if (await run(() => projectsStore.updateSettings(id.value, voice.value, wpm.value, similarity.value / 100, renderMode.value), message)) {
    if (needsRerender) await buildVideo()
  }
}

const deleting = ref(false)
async function removeProject() {
  deleting.value = false
  if (await run(() => projectsStore.deleteProject(id.value), 'Project deleted')) router.push({ name: 'projects' })
}
</script>

<template>
  <div v-if="project" class="fade-up project-page">
    <RouterLink to="/" class="back-link"><AppIcon name="chevron-left" :size="15" /> All projects</RouterLink>

    <header class="project-hero">
      <div class="project-hero-copy">
        <p class="eyebrow">PROJECT WORKSPACE</p>
        <h1 class="project-title">{{ project.userPrompt }}</h1>
        <p class="project-meta-line">
          <span>{{ formatDate(project.createdAt) }}</span>
          <span>{{ sections.length }} {{ sections.length === 1 ? 'section' : 'sections' }}</span>
          <span>{{ totalWords.toLocaleString() }} words</span>
          <span>{{ runtime }} estimated</span>
        </p>
      </div>
      <div class="project-statuses">
        <span class="render-style-pill">{{ renderModeMeta.label }}</span>
        <StatusBadge :status="project.generationStatus" />
        <StatusBadge :status="project.finalVideoStatus" />
      </div>
    </header>

    <ol class="project-journey" aria-label="Project workflow">
      <li :class="{ 'journey-step-done': project.generationStatus === 'ready', 'journey-step-active': project.generationStatus === 'generating', 'journey-step-error': project.generationStatus === 'failed' }">
        <span>01</span><div><strong>Script</strong><small>{{ project.generationStatus === 'ready' ? 'Ready to review' : project.generationStatus === 'generating' ? 'Research & writing' : 'Needs attention' }}</small></div>
      </li>
      <li :class="{ 'journey-step-done': videoStatus === 'ready', 'journey-step-active': videoStatus === 'processing', 'journey-step-error': videoStatus === 'failed' }">
        <span>02</span><div><strong>Video</strong><small>{{ videoStatus === 'ready' ? 'Rendered' : videoStatus === 'processing' ? 'Rendering scenes' : project.generationStatus !== 'ready' ? 'Waiting for script' : 'Ready to build' }}</small></div>
      </li>
      <li :class="{ 'journey-step-active': videoStatus === 'ready' }">
        <span>03</span><div><strong>Publish</strong><small>{{ videoStatus === 'ready' ? 'Ready for YouTube' : 'Unlocks when video is ready' }}</small></div>
      </li>
    </ol>

    <div v-if="project.generationStatus === 'failed'" class="project-alert project-alert-danger">
      <div><strong>Script generation paused</strong><p>Completed {{ project.sectionsCompleted }} of {{ project.totalSections || 'the planned' }} sections.<template v-if="project.generationError"> {{ project.generationError }}</template></p></div>
      <button :disabled="busy" class="secondary-action" @click="continueWriting"><AppIcon name="refresh" :size="15" /> Continue writing</button>
    </div>
    <div v-else-if="writing" class="project-alert project-alert-info" role="status">
      <AppIcon name="loader" :size="17" class="animate-spin" />
      <div>
        <strong>{{ project.researchStatus === 'pending' ? 'Researching your topic' : 'Writing your script' }}</strong>
        <p v-if="project.researchStatus === 'pending'">Finding useful sources and planning the sections before drafting begins.</p>
        <p v-else>{{ project.sectionsCompleted }} of {{ project.totalSections || 'the planned' }} sections completed. New sections will appear below.</p>
        <div v-if="project.totalSections" class="workflow-progress" role="progressbar" :aria-valuenow="generationProgress" aria-valuemin="0" aria-valuemax="100">
          <div class="workflow-progress-track"><span :style="{ width: generationProgress + '%' }" /></div>
          <small>{{ generationProgress }}% complete</small>
        </div>
      </div>
    </div>

    <div v-if="project.researchStatus === 'unavailable' && project.researchError" class="project-alert project-alert-info">
      <AppIcon name="info" :size="17" />
      <div><strong>External research could not be loaded</strong><p>{{ project.researchError }}</p></div>
    </div>

    <div v-if="loading" class="project-loading" aria-busy="true">
      <div v-for="n in 3" :key="n" class="shimmer project-loading-card" />
    </div>
    <div v-else-if="loadError" class="project-error">
      <AppIcon name="alert" :size="22" /><strong>Couldn’t load this project</strong><p>{{ loadError }}</p>
      <button class="primary-action mt-4" @click="load"><AppIcon name="refresh" :size="15" /> Try again</button>
    </div>

    <template v-if="!loading && !loadError">
      <div class="project-tabs"><SegmentedControl v-model="tab" :options="tabs" aria-label="Project sections" /></div>

      <section v-if="tab === 'sections'" class="project-section-page">
        <div class="project-content-heading">
          <div><p class="eyebrow">THE SCRIPT ROOM</p><h2>Script & storyboard</h2><p>Review the narration, check its sources and shape the visuals before building the final cut.</p></div>
          <button v-if="!writing" class="secondary-action" @click="adding = true"><AppIcon name="plus" :size="15" /> Add section</button>
        </div>

        <div v-if="sections.length" class="build-panel project-build-sticky">
          <div class="build-panel-copy">
            <span class="build-panel-icon"><AppIcon name="film" :size="18" /></span>
            <div>
              <strong v-if="videoStatus === 'processing'">Building your finished video</strong>
              <strong v-else-if="videoStatus === 'ready'">Your finished video is ready</strong>
              <strong v-else-if="videoStatus === 'failed'">Your video needs another build</strong>
              <strong v-else>Storyboard ready — create your video</strong>
              <p v-if="writing">Wait for script generation to finish before building the video.</p>
              <p v-else-if="missingImageSections">{{ missingImageSections }} section(s) still need an image before the video can be built.</p>
              <p v-else-if="processingSections">{{ processingSections }} section preview(s) are rendering. Generate video will wait for them, finish any remaining scenes, and stitch the narrated MP4.</p>
              <p v-else>Generate video runs the selected production style across each narration beat, then combines the finished scenes into one MP4.</p>
            </div>
          </div>
          <div class="build-panel-actions">
            <button v-if="videoStatus === 'ready'" class="secondary-action" @click="tab = 'video'">
              <AppIcon name="play" :size="15" /> Watch video
            </button>
            <button :disabled="!canBuild" class="primary-action" @click="buildVideo">
              <AppIcon :name="videoStatus === 'processing' ? 'loader' : 'film'" :size="15" :class="{ 'animate-spin': videoStatus === 'processing' }" />
              {{ videoStatus === 'processing' ? 'Building…' : videoStatus === 'ready' || videoStatus === 'outdated' ? 'Regenerate video' : videoStatus === 'failed' ? 'Retry video build' : 'Generate video' }}
            </button>
          </div>
        </div>

        <ul class="project-sections">
          <li v-for="s in sections" :key="s.position" class="section-card">
            <div class="section-card-top">
              <div class="section-heading-left">
                <span class="section-number">{{ String(s.position).padStart(2, '0') }}</span>
                <div><strong>Section {{ s.position }}</strong><StatusBadge :status="s.videoStatus" /></div>
              </div>
              <span class="section-word-count">{{ s.wordCount }} words</span>
            </div>

            <div class="section-main-grid">
              <div class="section-narrative-column">
                <div class="section-editorial-heading">
                  <span>{{ project.videoType === 'story' ? 'CHAPTER' : 'FACT' }} {{ s.position }}:</span>
                  <h3>{{ s.title || 'Untitled section' }}</h3>
                </div>
                <p class="section-copy">{{ s.text }}</p>

                <div class="section-quality-row">
                  <span v-if="s.similarityScore !== null" :class="{ 'section-quality-warning': s.similarityThreshold !== null && s.similarityScore >= s.similarityThreshold }">
                    Similarity <strong>{{ Math.round(s.similarityScore * 100) }}%</strong>
                  </span>
                  <span v-if="s.similarityThreshold !== null">Limit <strong>{{ Math.round(s.similarityThreshold * 100) }}%</strong></span>
                  <span v-if="s.groundingScore !== null">Evidence check <strong>{{ Math.round(s.groundingScore * 100) }}%</strong></span>
                  <span v-if="s.sources.length">Sources <strong>{{ s.sources.length }}</strong></span>
                </div>

                <details v-if="s.sources.length" class="section-sources">
                  <summary>Research sources · {{ s.sources.length }}</summary>
                  <a v-for="source in s.sources" :key="source.url" :href="source.url" target="_blank" rel="noopener noreferrer">{{ source.title }}</a>
                </details>

                <details v-if="s.groundingFeedback" class="grounding-notes">
                  <summary>Evidence review notes</summary>
                  <p>{{ s.groundingFeedback }}</p>
                  <small>The evidence check is an AI-assisted assessment, not a statistical guarantee of factual accuracy.</small>
                </details>

                <p v-if="s.videoStatus === 'failed' && s.videoError" class="section-error">{{ s.videoError }}</p>
              </div>

              <div class="section-visual-column">
                <SectionImage
                  :project-id="id"
                  :section="s"
                  :heading-label="(project.videoType === 'story' ? 'CHAPTER ' : 'FACT ') + s.position + ':'"
                  @changed="watchRender"
                />
              </div>
            </div>

            <details v-if="s.visualPlan.length" class="section-storyboard">
              <summary>Storyboard · {{ s.visualPlan.length }} visual beats</summary>
              <div class="storyboard-grid">
                <article v-for="(beat, index) in s.visualPlan" :key="index" class="storyboard-beat">
                  <video
                    v-if="beat.videoClipUrl"
                    :src="beat.videoClipUrl"
                    controls
                    playsinline
                    preload="metadata"
                    class="storyboard-beat-video"
                    style="width: 100%; aspect-ratio: 16 / 9; object-fit: cover;"
                  />
                  <img v-else-if="beat.imageUrl" :src="beat.imageUrl" :alt="beat.visual || 'Storyboard image'" loading="lazy" />
                  <div v-else class="storyboard-placeholder"><AppIcon name="image" :size="20" /><span>Graphic scene</span></div>
                  <div class="storyboard-beat-copy">
                    <div><span>BEAT {{ String(index + 1).padStart(2, '0') }}</span><small>{{ beat.heroType || 'scene' }}</small></div>
                    <strong>{{ beat.visual }}</strong>
                    <p>{{ beat.narration }}</p>
                    <em v-if="beat.onScreenText">{{ beat.onScreenText }}</em>
                    <template v-if="project.renderMode !== 'image'">
                    <div class="storyboard-beat-clip-controls">
                      <label>
                        {{ beat.videoClipUrl ? 'Replace MP4 clip' : 'Add MP4 clip' }}
                        <input
                          type="file"
                          accept="video/mp4,.mp4"
                          :disabled="busy || s.videoStatus === 'processing'"
                          @change="uploadBeatVideo($event, s.position, index)"
                        />
                      </label>
                      <button
                        v-if="beat.videoClipUrl"
                        type="button"
                        :disabled="busy || s.videoStatus === 'processing'"
                        @click="removeBeatVideo(s.position, index)"
                      >Remove clip</button>
                    </div>
                    <small class="storyboard-beat-clip-hint">Optional reviewed clip · MP4 · up to 50 MB · clip audio is ignored</small>
                    <div v-if="beat.characterUrl || beat.foregroundUrl" class="storyboard-beat-layer-previews">
                      <figure v-if="beat.characterUrl">
                        <img :src="beat.characterUrl" alt="Character sprite" style="max-width: 90px; max-height: 110px; object-fit: contain;" />
                        <figcaption>Character</figcaption>
                      </figure>
                      <figure v-if="beat.foregroundUrl">
                        <img :src="beat.foregroundUrl" alt="Parallax foreground layer" style="max-width: 150px; max-height: 100px; object-fit: contain;" />
                        <figcaption>Foreground layer</figcaption>
                      </figure>
                    </div>
                    <div class="storyboard-beat-clip-controls">
                      <label>
                        Add character PNG
                        <input
                          type="file"
                          accept="image/png,.png"
                          :disabled="busy || s.videoStatus === 'processing'"
                          @change="uploadBeatOverlay($event, s.position, index, 'character')"
                        />
                      </label>
                      <button
                        v-if="beat.characterUrl"
                        type="button"
                        :disabled="busy || s.videoStatus === 'processing'"
                        @click="removeBeatOverlay(s.position, index, 'character')"
                      >Remove character</button>
                    </div>
                    <div class="storyboard-beat-clip-controls">
                      <label>
                        Add foreground PNG
                        <input
                          type="file"
                          accept="image/png,.png"
                          :disabled="busy || s.videoStatus === 'processing'"
                          @change="uploadBeatOverlay($event, s.position, index, 'foreground')"
                        />
                      </label>
                      <button
                        v-if="beat.foregroundUrl"
                        type="button"
                        :disabled="busy || s.videoStatus === 'processing'"
                        @click="removeBeatOverlay(s.position, index, 'foreground')"
                      >Remove foreground</button>
                    </div>
                    <small class="storyboard-beat-clip-hint">Transparent PNG only · up to 15 MB · character sprites float; foreground cutouts drift gently</small>
                    </template>
                    <small v-else class="storyboard-beat-clip-hint">Switch this project from still-image mode to an animated production style to add video and overlay layers.</small>
                  </div>
                </article>
              </div>
            </details>

            <video
              v-if="s.videoUrl && s.videoStatus === 'ready'"
              :src="s.videoUrl"
              controls
              playsinline
              preload="metadata"
              class="section-video-player"
            />
            <p v-else-if="s.videoStatus === 'processing'" class="section-video-note">
              <AppIcon name="loader" :size="14" class="animate-spin" /> Rendering this section preview, including its fade in and fade out…
            </p>
            <p v-else-if="s.videoStatus === 'pending'" class="section-video-note">This section preview has not been rendered yet.</p>
            <div class="section-preview-actions">
              <button
                :disabled="busy || (project.renderMode === 'image' && !s.imageUrl) || s.videoStatus === 'processing' || writing"
                class="secondary-action"
                @click="renderSection(s.position)"
              >
                <AppIcon :name="renderingSection === s.position ? 'loader' : 'play'" :size="14" :class="{ 'animate-spin': renderingSection === s.position }" />
                {{ s.videoStatus === 'ready' ? 'Re-render section preview' : 'Render section preview' }}
              </button>
              <div v-if="s.videoStatus === 'ready' && (s.creditsUrl || s.subtitleUrl)" class="section-media-downloads">
                <a v-if="s.creditsUrl" :href="s.creditsUrl" target="_blank" rel="noopener noreferrer" download>Image credits</a>
                <a v-if="s.subtitleUrl" :href="s.subtitleUrl" target="_blank" rel="noopener noreferrer" download>Subtitles</a>
              </div>
            </div>

            <div class="section-actions">
              <button @click="startEdit(s.position)"><AppIcon name="pencil" :size="14" /> Edit title & narration</button>
              <button @click="changeTarget = s.position"><AppIcon name="wand" :size="14" /> Ask AI to revise</button>
              <button class="section-delete-action" @click="sectionToDelete = s.position"><AppIcon name="trash" :size="14" /> Delete</button>
            </div>
          </li>

          <li v-if="!sections.length && writing" class="shimmer project-loading-card" />
          <li v-if="!writing && !sections.length" class="project-empty-sections">
            <strong>No sections yet</strong><p>Your script will appear here as it is written.</p>
          </li>
        </ul>


      </section>

      <section v-else-if="tab === 'video'" class="final-video-page">
        <div v-if="videoStatus === 'ready' && project.finalVideoUrl" class="final-video-card">
          <div class="final-video-topline"><div><p class="eyebrow">YOUR FINISHED VIDEO</p><h2>Ready to watch</h2></div><StatusBadge status="ready" /></div>
          <video :src="project.finalVideoUrl" controls playsinline preload="metadata" class="final-video-player" />
          <div class="final-video-actions">
            <p>Your final video is ready. Watch it here or save a copy.</p>
            <div>
              <a :href="project.finalVideoUrl" download target="_blank" rel="noopener" class="secondary-action"><AppIcon name="download" :size="15" /> Download video</a>
              <button :disabled="busy" class="text-danger-action" @click="removeVideo">Delete video</button>
            </div>
          </div>
        </div>

        <div v-else class="video-empty-state">
          <span class="video-empty-icon"><AppIcon :name="videoStatus === 'processing' ? 'loader' : videoStatus === 'failed' ? 'alert' : 'film'" :size="27" :class="{ 'animate-spin': videoStatus === 'processing' }" /></span>
          <p class="eyebrow">FINAL VIDEO</p>
          <h2>{{ { none: 'Your video is not built yet', processing: 'Putting it all together', outdated: 'Your video needs an update', failed: 'The final video could not be built', ready: 'The video link is unavailable' }[videoStatus] }}</h2>
          <p>
            <template v-if="videoStatus === 'none'">Press Generate video. The app will render any unfinished section previews and join them automatically.</template>
            <template v-else-if="videoStatus === 'processing'">Your sections are being rendered and joined into one film.</template>
            <template v-else-if="videoStatus === 'outdated'">The script or settings changed. {{ pendingSections }} scene(s) will be rebuilt.</template>
            <template v-else>{{ project.finalVideoError ?? 'The video assembly step failed.' }}</template>
          </p>
          <button v-if="videoStatus !== 'processing'" :disabled="!canBuild" class="primary-action mt-5" @click="buildVideo">
            <AppIcon name="refresh" :size="15" /> {{ videoStatus === 'none' ? 'Generate video' : videoStatus === 'outdated' ? 'Regenerate video' : 'Try again' }}
          </button>
        </div>
        <YoutubeUploadPanel v-if="videoStatus === 'ready'" :project-id="id" />
      </section>

      <section v-else class="project-settings-page">
        <div class="settings-card">
          <div class="project-content-heading"><div><h2>Video settings</h2><p>Change the production style, narrator or pace at any time. Saving media changes automatically rebuilds all existing sections and the final video.</p></div></div>
          <div class="settings-style-summary settings-style-editable">
            <div class="settings-style-control">
              <label for="project-render-mode" class="field-label">Production style</label>
              <select id="project-render-mode" v-model="renderMode">
                <option v-for="(option, mode) in renderModeOptions" :key="mode" :value="mode">{{ option.label }}</option>
              </select>
              <p>{{ renderModeOptions[renderMode].description }}</p>
            </div>
            <span class="settings-style-lock">Applies to all sections</span>
          </div>
          <div class="settings-fields">
            <div><label for="voice" class="field-label">Narrator voice</label>
              <select id="voice" v-model="voice">
                <option v-for="v in voices" :key="v.id" :value="v.id">{{ v.label }} — {{ v.accent }}</option>
              </select>
            </div>
            <div><div class="settings-range-heading"><label for="s-wpm" class="field-label">Speaking speed</label><strong>{{ wpm }} words per minute</strong></div>
              <input id="s-wpm" v-model.number="wpm" type="range" min="60" max="300" step="10" />
            </div>

            <div class="similarity-setting">
              <div class="settings-range-heading">
                <label for="s-similarity" class="field-label">Section similarity limit</label>
                <strong>{{ similarity }}%</strong>
              </div>
              <input id="s-similarity" v-model.number="similarity" type="range" min="60" max="100" step="1" />
              <div class="range-ends"><span>Stricter</span><span>More permissive</span></div>
              <p class="field-hint">This controls how similar a newly written section may be to earlier sections. It affects future writing and AI rewrites, not existing narration.</p>
            </div>
          </div>
          <div class="settings-footer"><span>Current runtime: {{ runtime }}</span><button :disabled="!settingsChanged || busy || writing || videoStatus === 'processing'" class="primary-action" @click="saveSettings">Save settings</button></div>
        </div>
        <div class="danger-zone">
          <div><strong>Delete this project</strong><p>This permanently removes the project, its sections and generated files.</p></div>
          <button class="text-danger-action" @click="deleting = true">Delete project</button>
        </div>
      </section>
    </template>

    <BaseModal v-if="editing !== null" :title="'Edit section ' + editing" width-class="max-w-2xl" @close="editing = null">
      <label class="field-label" for="edit-section-title">Section title</label>
      <input id="edit-section-title" v-model="editTitle" class="modal-input" maxlength="100" />
      <label class="field-label mt-4" for="edit-section-narration">Narration</label>
      <textarea id="edit-section-narration" v-model="editText" rows="8" class="modal-textarea" aria-label="Section narration" />
      <p class="modal-hint">{{ countWords(editText) }} words · The section preview will be marked out of date.</p>
      <template #footer>
        <button class="secondary-action" @click="editing = null">Cancel</button>
        <button :disabled="!editText.trim() || !editTitle.trim() || busy" class="primary-action" @click="saveEdit">Save changes</button>
      </template>
    </BaseModal>

    <RewriteModal v-if="changeTarget !== null" :position="changeTarget" :busy="rewriting" @apply="applyChange" @cancel="changeTarget = null" />
    <AddSectionModal v-if="adding" :position="sections.length + 1" :busy="busy" @add="addSection" @cancel="adding = false" />

    <ConfirmModal
      v-if="sectionToDelete !== null"
      :title="'Delete section ' + sectionToDelete + '?'"
      message="The section and its video will be removed. Later sections move up by one."
      confirm-label="Delete section"
      danger
      @confirm="confirmDeleteSection"
      @cancel="sectionToDelete = null"
    />
    <ConfirmModal v-if="deleting" title="Delete this project?" message="This can’t be undone." confirm-label="Delete project" danger @confirm="removeProject" @cancel="deleting = false" />
  </div>
</template>
