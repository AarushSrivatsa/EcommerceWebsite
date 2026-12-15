<script setup lang="ts">
import { computed } from 'vue'
import { formatDate } from '@/lib/format'
import { voices } from '@/data/options'
import type { Project } from '@/types'
import AppIcon, { type IconName } from './AppIcon.vue'
import StatusBadge from './StatusBadge.vue'

const props = defineProps<{ project: Project }>()
const emit = defineEmits<{ open: []; remove: [] }>()

const percent = computed(() =>
  props.project.totalSections
    ? Math.min(100, Math.round((props.project.sectionsCompleted / props.project.totalSections) * 100))
    : 0,
)
const voice = computed(() => voices.find((v) => v.id === props.project.voiceModel)?.label ?? props.project.voiceModel)
const typeLabel = computed(() =>
  props.project.videoType === 'auto' ? 'Auto format' : props.project.videoType === 'story' ? 'Story' : 'Facts',
)
const styleLabels: Record<Project['renderMode'], string> = {
  image: 'Still image',
  documentary: 'Documentary',
  explainer: 'Explainer',
  motion_graphics: 'Motion graphics',
  map_timeline: 'Map timeline',
  living_illustration: 'Living illustration',
  editorial: 'Editorial',
  cinematic: 'Cinematic',
  sleep: 'Sleep facts',
}
const styleIcons: Record<Project['renderMode'], IconName> = {
  image: 'image',
  documentary: 'book',
  explainer: 'layers',
  motion_graphics: 'layers',
  map_timeline: 'book',
  living_illustration: 'image',
  editorial: 'pencil',
  cinematic: 'film',
  sleep: 'clock',
}
const renderLabel = computed(() => styleLabels[props.project.renderMode])
const renderIcon = computed(() => styleIcons[props.project.renderMode])
const hasFinalVideo = computed(() => props.project.finalVideoStatus === 'ready' && !!props.project.finalVideoUrl)
const videoStateLabel = computed(() => ({
  none: 'Not rendered',
  processing: 'Rendering',
  ready: 'Video ready',
  outdated: 'Needs rebuild',
  failed: 'Render failed',
}[props.project.finalVideoStatus]))
const progressLabel = computed(() => {
  if (props.project.generationStatus === 'failed') return 'Writing paused'
  if (props.project.generationStatus === 'generating') return 'Writing your script'
  return props.project.finalVideoStatus === 'ready' ? 'Finished video available' : 'Script ready to shape'
})
</script>

<template>
  <article
    class="project-card"
    tabindex="0"
    role="link"
    :aria-label="'Open project: ' + project.userPrompt"
    @click="emit('open')"
    @keydown.enter.self="emit('open')"
    @keydown.space.self.prevent="emit('open')"
  >
    <div class="project-card-cover" :class="'cover-' + project.renderMode">
      <video
        v-if="hasFinalVideo"
        :src="project.finalVideoUrl ?? undefined"
        controls
        playsinline
        preload="metadata"
        aria-label="Preview final video"
        @click.stop
      />
      <template v-else>
        <span class="cover-grain" aria-hidden="true" />
        <span class="cover-orbit cover-orbit-one" aria-hidden="true" />
        <span class="cover-orbit cover-orbit-two" aria-hidden="true" />
        <div class="cover-copy">
          <span class="cover-kicker">{{ renderLabel }} <i /> {{ typeLabel }}</span>
          <div class="cover-symbol"><AppIcon :name="renderIcon" :size="27" /></div>
          <strong>{{ project.userPrompt }}</strong>
          <span class="cover-duration">{{ project.estimatedDurationInMinutes }} MIN FILM</span>
        </div>
      </template>
      <span class="project-cover-state" :class="{ 'project-cover-state-ready': hasFinalVideo }">
        <AppIcon :name="hasFinalVideo ? 'play' : project.generationStatus === 'generating' ? 'loader' : 'film'" :size="12" />
        {{ hasFinalVideo ? 'FINAL CUT' : project.generationStatus === 'generating' ? 'IN PRODUCTION' : 'PROJECT' }}
      </span>
    </div>

    <div class="project-card-content">
      <div class="project-card-topline">
        <div class="project-card-tags">
          <span class="project-type-pill">{{ typeLabel }}</span>
          <span class="project-style-pill">{{ renderLabel }}</span>
        </div>
        <span class="project-updated">{{ formatDate(project.updatedAt) }}</span>
      </div>

      <div class="project-card-title-row">
        <h3>{{ project.userPrompt }}</h3>
        <StatusBadge :status="project.generationStatus" />
      </div>

      <div class="project-card-meta">
        <span><AppIcon name="mic" :size="14" />{{ voice }}</span>
        <span><AppIcon name="layers" :size="14" />{{ project.sectionsCompleted }}/{{ project.totalSections || 'auto' }} sections</span>
        <span><AppIcon name="clock" :size="14" />{{ project.estimatedDurationInMinutes }} min</span>
      </div>

      <div class="project-card-progress">
        <div class="project-card-progress-label">
          <span>{{ project.totalSections ? project.sectionsCompleted + ' of ' + project.totalSections + ' sections written' : 'Planning sections' }}</span>
          <strong>{{ percent }}%</strong>
        </div>
        <div class="progress-track">
          <div
            class="progress-fill"
            :class="{ 'progress-fill-failed': project.generationStatus === 'failed' }"
            :style="{ width: percent + '%' }"
          />
        </div>
      </div>

      <div class="project-card-footer">
        <span>{{ progressLabel }} <i>·</i> {{ videoStateLabel }}</span>
        <div class="project-card-footer-actions">
          <span class="open-project-hint">Open <AppIcon name="arrow-right" :size="15" /></span>
          <button
            class="project-card-delete"
            aria-label="Delete project"
            title="Delete project"
            @click.stop="emit('remove')"
          >
            <AppIcon name="trash" :size="15" />
          </button>
        </div>
      </div>
    </div>
  </article>
</template>
