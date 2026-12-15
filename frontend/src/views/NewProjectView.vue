<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import AppIcon from '@/components/AppIcon.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import { examplePrompts, voices } from '@/data/options'
import { useToast } from '@/lib/toast'
import { errorMessage } from '@/services/api'
import { projectsStore } from '@/stores/projectsStore'
import type { NewProjectForm, VideoType } from '@/types'

const router = useRouter()
const { push } = useToast()

const form = reactive<NewProjectForm>({
  userPrompt: '',
  videoType: 'facts',
  renderMode: 'sleep',
  estimatedDurationInMinutes: 3,
  wordsPerMinute: 110,
  totalSections: null,
  voiceModel: 'Zoey',
  similarityThreshold: null,
})
const autoSections = ref(true)
const sectionCount = ref(6)
const generating = ref(false)

const typeOptions: { value: VideoType; label: string }[] = [
  { value: 'auto', label: 'Auto' },
  { value: 'facts', label: 'Facts' },
  { value: 'story', label: 'Story' },
]

const typeHint: Record<VideoType, string> = {
  auto: 'We’ll decide whether your idea works best as facts or a story.',
  facts: 'A narrated list of interesting, self-contained facts.',
  story: 'A narrative with a beginning, a middle and an end.',
}

const renderModeOptions = [
  { value: 'documentary', label: 'Documentary', icon: 'book' as const, wpm: 145, bestFor: 'History, people, real events', description: 'Archival visuals, maps, evidence-board scenes and measured narration.' },
  { value: 'explainer', label: 'Explainer', icon: 'layers' as const, wpm: 155, bestFor: 'Science, technology, how things work', description: 'Diagrams, process visuals, counters and clear teaching moments.' },
  { value: 'motion_graphics', label: 'Motion graphics', icon: 'layers' as const, wpm: 150, bestFor: 'Concepts, systems, visual explanations', description: 'Kinetic typography, animated sequences, comparisons and connected diagrams.' },
  { value: 'map_timeline', label: 'Map timeline', icon: 'book' as const, wpm: 145, bestFor: 'History, journeys, how places changed', description: 'Animated maps, sourced locations, routes and event timelines.' },
  { value: 'living_illustration', label: 'Living illustrations', icon: 'image' as const, wpm: 135, bestFor: 'Myth, nature, gentle history, bedtime stories', description: 'Painterly artwork with slow camera travel and narration-led scenes.' },
  { value: 'editorial', label: 'Editorial', icon: 'pencil' as const, wpm: 145, bestFor: 'Ideas, culture, research, commentary', description: 'Paper textures, document recreations, typography and annotations.' },
  { value: 'cinematic', label: 'Cinematic', icon: 'film' as const, wpm: 135, bestFor: 'Narratives, biographies, immersive stories', description: 'Image-led scenes, deliberate camera movement and atmospheric sound.' },
  { value: 'sleep', label: 'Facts to fall asleep to', icon: 'clock' as const, wpm: 110, bestFor: 'Gentle curiosity, winding down, long listens', description: 'Calm factual narration, longer pauses, serene imagery and a soft ambient bed.' },
] as const

const renderModeHint: Record<NewProjectForm['renderMode'], string> = {
  documentary: 'Archival images, evidence-board scenes, maps, camera movement and restrained sound design.',
  explainer: 'Animated diagrams, maps, counters, visual comparisons and clear teaching moments.',
  motion_graphics: 'Kinetic typography, animated diagrams, visual comparisons, timelines and connected ideas.',
  map_timeline: 'Geographic storytelling with real locations, routes and narration-aligned event markers.',
  living_illustration: 'Illustrated scenes, paintings and engravings with gentle movement and restrained framing.',
  editorial: 'Paper textures, recreated documents, magazine-like typography and animated annotations.',
  cinematic: 'Image-led storytelling, slow camera moves, dramatic composition and atmospheric sound.',
  sleep: 'Gentle factual writing, slower narration, longer pauses, serene imagery and soft ambient audio.',
}

watch(() => form.renderMode, (mode, previous) => {
  const oldDefault = renderModeOptions.find((item) => item.value === previous)?.wpm
  const newDefault = renderModeOptions.find((item) => item.value === mode)?.wpm
  if (oldDefault !== undefined && newDefault !== undefined && form.wordsPerMinute === oldDefault) {
    form.wordsPerMinute = newDefault
  }
})
const estimatedWords = computed(() => Math.round(form.estimatedDurationInMinutes * form.wordsPerMinute))
const recommendedSimilarity = computed(() => form.videoType === 'story' ? 92 : 88)
const similarityValue = computed({
  get: () => form.similarityThreshold === null ? recommendedSimilarity.value : Math.round(form.similarityThreshold * 100),
  set: (value: number) => { form.similarityThreshold = value / 100 },
})
const canSubmit = computed(() => form.userPrompt.trim().length >= 3 && !generating.value)

async function submit() {
  if (!canSubmit.value) return
  generating.value = true
  try {
    form.totalSections = autoSections.value ? null : sectionCount.value
    const project = await projectsStore.createProject({ ...form })
    router.push({ name: 'project', params: { id: project.id } })      // the sections appear there as they are written
  } catch (e) {
    push(errorMessage(e), 'error', 6000)
    generating.value = false
  }
}
</script>

<template>
  <div class="fade-up create-page">
    <div class="create-heading create-heading-hero">
      <RouterLink to="/" class="back-link"><AppIcon name="chevron-left" :size="15" /> All projects</RouterLink>
      <div class="create-heading-content">
        <div>
          <p class="eyebrow mt-5">NEW PROJECT · CREATIVE BRIEF</p>
          <h1 class="page-title mt-2">Let’s make a video.</h1>
          <p class="page-subtitle mt-2">Give the studio a direction. You’ll review and edit the script before any video is rendered.</p>
        </div>
        <div class="create-heading-stamp"><span><AppIcon name="sparkles" :size="18" /></span><strong>From prompt<br />to production</strong><small>YOUR NEXT STORY STARTS HERE</small></div>
      </div>
    </div>

    <div class="create-layout mt-7">
      <form class="create-form" @submit.prevent="submit">
        <section class="editor-panel">
          <div class="panel-heading">
            <span class="panel-step">01</span>
            <div><h2>Your idea</h2><p>What would you like your video to be about?</p></div>
          </div>
          <label for="prompt" class="field-label">Describe your video</label>
          <textarea
            id="prompt"
            v-model="form.userPrompt"
            rows="5"
            maxlength="2000"
            :disabled="generating"
            placeholder="Example: Strange things the deep ocean does at night…"
            class="prompt-input"
          />
          <div class="prompt-footer">
            <span>Be as specific as you like. You can refine the script later.</span>
            <span>{{ form.userPrompt.length }}/2000</span>
          </div>
          <div class="example-prompts">
            <span class="field-label">Need an idea?</span>
            <button
              v-for="p in examplePrompts"
              :key="p"
              type="button"
              :disabled="generating"
              class="example-chip"
              @click="form.userPrompt = p"
            >
              {{ p }}
            </button>
          </div>
        </section>

        <section class="editor-panel">
          <div class="panel-heading">
            <span class="panel-step">02</span>
            <div><h2>Choose your format</h2><p>Set the style and length of your video.</p></div>
          </div>
          <div class="field-group">
            <span class="field-label">Content format</span>
            <SegmentedControl v-model="form.videoType" :options="typeOptions" aria-label="Video type" />
            <p class="field-hint">{{ typeHint[form.videoType] }}</p>
          </div>

          <div class="field-group mt-5">
            <span class="field-label">Production style</span>
            <div class="style-choice-grid" role="group" aria-label="Production style">
              <button
                v-for="style in renderModeOptions"
                :key="style.value"
                type="button"
                class="style-choice"
                :class="{ 'style-choice-selected': form.renderMode === style.value }"
                :aria-pressed="form.renderMode === style.value"
                @click="form.renderMode = style.value"
              >
                <span class="style-choice-visual" :class="'style-visual-' + style.value">
                  <AppIcon :name="style.icon" :size="21" />
                  <small>{{ style.value }}</small>
                </span>
                <span class="style-choice-copy">
                  <span class="style-choice-heading"><strong>{{ style.label }}</strong><small>{{ style.bestFor }}</small></span>
                  <span class="style-choice-description">{{ style.description }}</span>
                </span>
                <span v-if="form.renderMode === style.value" class="style-choice-check"><AppIcon name="check" :size="13" /> Selected</span>
              </button>
            </div>
          </div>

          <div class="range-grid">
            <div class="range-card">
              <div class="range-card-heading">
                <label for="duration" class="field-label">Video length</label>
                <strong>{{ form.estimatedDurationInMinutes }} min</strong>
              </div>
              <input id="duration" v-model.number="form.estimatedDurationInMinutes" type="range" min="1" max="30" step="1" class="range-input" />
              <div class="range-ends"><span>1 min</span><span>30 min</span></div>
            </div>
            <div class="range-card">
              <div class="range-card-heading">
                <label for="wpm" class="field-label">Narration speed</label>
                <strong>{{ form.wordsPerMinute }} wpm</strong>
              </div>
              <input id="wpm" v-model.number="form.wordsPerMinute" type="range" min="60" max="300" step="10" class="range-input" />
              <div class="range-ends"><span>Slow</span><span>Fast</span></div>
            </div>
          </div>
          <p class="estimate-note">That’s approximately <strong>{{ estimatedWords.toLocaleString() }} words</strong> of narration.</p>

          <div class="section-count-setting">
            <div><span class="field-label">Script sections</span><p class="field-hint">Let the writer choose, or set a number yourself.</p></div>
            <label class="toggle-label"><input v-model="autoSections" type="checkbox" /> Automatic</label>
          </div>
          <input
            v-if="!autoSections"
            v-model.number="sectionCount"
            type="number"
            min="1"
            max="200"
            aria-label="Number of sections"
            class="section-count-input"
          />

          <div class="similarity-setting">
            <div class="range-card-heading">
              <label for="similarity-threshold" class="field-label">Section similarity limit</label>
              <strong>{{ similarityValue }}%</strong>
            </div>
            <input
              id="similarity-threshold"
              v-model.number="similarityValue"
              type="range"
              min="60"
              max="100"
              step="1"
              class="range-input"
            />
            <div class="range-ends"><span>Stricter</span><span>More permissive</span></div>
            <p class="field-hint">
              This is semantic embedding similarity, not an exact text-match score. A section at or above the limit is retried up to three times; the final score stays visible if it still exceeds the limit.
              <template v-if="form.videoType === 'auto'">Auto mode uses 88% for facts or 92% for stories after format detection. Moving this slider overrides that choice.</template>
              <template v-else>Recommended: {{ recommendedSimilarity }}% for this format.</template>
            </p>
            <button
              v-if="form.similarityThreshold !== null"
              type="button"
              class="text-action similarity-reset"
              @click="form.similarityThreshold = null"
            >Use recommended {{ recommendedSimilarity }}%</button>
          </div>
        </section>

        <section class="editor-panel">
          <div class="panel-heading">
            <span class="panel-step">03</span>
            <div><h2>Pick a narrator</h2><p>Choose the voice that fits your video.</p></div>
          </div>
          <div class="voice-grid">
            <label
              v-for="v in voices"
              :key="v.id"
              class="voice-option"
              :class="{ 'voice-option-active': form.voiceModel === v.id }"
            >
              <input v-model="form.voiceModel" type="radio" name="voice" :value="v.id" />
              <span class="voice-icon"><AppIcon name="mic" :size="17" /></span>
              <span class="voice-copy"><strong>{{ v.label }}</strong><small>{{ v.accent }}</small></span>
              <AppIcon v-if="form.voiceModel === v.id" name="check" :size="16" class="voice-check" />
            </label>
          </div>
        </section>

        <div class="create-submit-row">
          <RouterLink to="/" class="secondary-action">Cancel</RouterLink>
          <button type="submit" :disabled="!canSubmit" class="primary-action">
            <AppIcon :name="generating ? 'loader' : 'sparkles'" :class="{ 'animate-spin': generating }" :size="17" />
            {{ generating ? 'Starting your project…' : 'Generate my script' }}
            <AppIcon v-if="!generating" name="arrow-right" :size="16" />
          </button>
        </div>
      </form>

      <aside class="create-aside">
        <div class="summary-card">
          <div class="summary-card-top"><span class="summary-spark"><AppIcon name="sparkles" :size="16" /></span><span>LIVE CREATIVE BRIEF</span><span class="summary-live-dot">LIVE</span></div>
          <h2>{{ form.userPrompt.trim() || 'Your video idea' }}</h2>
          <p class="summary-caption">Your production plan updates as you make choices.</p>
          <div class="summary-style-preview" :class="'summary-style-' + form.renderMode">
            <span><AppIcon :name="renderModeOptions.find((style) => style.value === form.renderMode)?.icon ?? 'film'" :size="22" /></span>
            <div><small>PRODUCTION DIRECTION</small><strong>{{ renderModeOptions.find((style) => style.value === form.renderMode)?.label }}</strong></div>
          </div>
          <div class="summary-details">
            <div><span>Content</span><strong>{{ form.videoType === 'auto' ? 'Smart format' : form.videoType === 'facts' ? 'Facts' : 'Story' }}</strong></div>
            <div><span>Production</span><strong>{{ renderModeOptions.find((style) => style.value === form.renderMode)?.label }}</strong></div>
            <div><span>Length</span><strong>{{ form.estimatedDurationInMinutes }} minutes</strong></div>
            <div><span>Words</span><strong>{{ estimatedWords.toLocaleString() }} approx.</strong></div>
            <div><span>Sections</span><strong>{{ autoSections ? 'Automatic' : sectionCount }}</strong></div>
            <div><span>Narrator</span><strong>{{ voices.find((v) => v.id === form.voiceModel)?.label ?? form.voiceModel }}</strong></div>
            <div><span>Similarity limit</span><strong>{{ similarityValue }}%</strong></div>
          </div>
          <div class="summary-divider"></div>
          <p class="summary-caption">How it works</p>
          <ol class="workflow-list">
            <li><span>1</span><div><strong>Generate your script</strong><small>Your idea becomes a structured story.</small></div></li>
            <li><span>2</span><div><strong>Review and edit</strong><small>Make every section sound right.</small></div></li>
            <li><span>3</span><div><strong>Build and publish</strong><small>Create the videos and upload them.</small></div></li>
          </ol>
        </div>
        <p class="aside-footnote"><AppIcon name="check" :size="14" /> The AI plans a visual beat for each narration paragraph, sources reusable imagery where available, then renders the selected style.</p>
      </aside>
    </div>
  </div>
</template>
