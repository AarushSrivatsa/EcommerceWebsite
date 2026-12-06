<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import AppIcon from '@/components/AppIcon.vue'
import ConfirmModal from '@/components/ConfirmModal.vue'
import ProjectCard from '@/components/ProjectCard.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import { usePolling } from '@/lib/usePolling'
import { useToast } from '@/lib/toast'
import { errorMessage } from '@/services/api'
import { projectsStore } from '@/stores/projectsStore'
import type { Project } from '@/types'

const router = useRouter()
const { push } = useToast()

type Filter = 'all' | 'generating' | 'ready' | 'failed'
const filter = ref<Filter>('all')
const query = ref('')
const toDelete = ref<Project | null>(null)
const loading = ref(!projectsStore.state.loaded)
const loadError = ref<string | null>(null)

async function load() {
  loadError.value = null
  try {
    await projectsStore.loadProjects()
  } catch (e) {
    loadError.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

// keep progress bars fresh while something is generating
const poller = usePolling(async () => {
  await projectsStore.loadProjects()
  if (!projectsStore.projects.value.some((p) => p.generationStatus === 'generating')) poller.stop()
}, 4000)

onMounted(async () => {
  await load()
  if (projectsStore.projects.value.some((p) => p.generationStatus === 'generating')) poller.start()
})

const filters: { value: Filter; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'generating', label: 'Generating' },
  { value: 'ready', label: 'Ready' },
  { value: 'failed', label: 'Failed' },
]

const stats = computed(() => ({
  total: projectsStore.projects.value.length,
  generating: projectsStore.projects.value.filter((p) => p.generationStatus === 'generating').length,
  ready: projectsStore.projects.value.filter((p) => p.generationStatus === 'ready').length,
}))

const visible = computed(() =>
  projectsStore.projects.value.filter(
    (p) =>
      (filter.value === 'all' || p.generationStatus === filter.value) &&
      p.userPrompt.toLowerCase().includes(query.value.trim().toLowerCase()),
  ),
)

function open(p: Project) {
  router.push({ name: 'project', params: { id: p.id } })
}

async function confirmDelete() {
  const target = toDelete.value
  if (!target) return
  toDelete.value = null
  try {
    await projectsStore.deleteProject(target.id)
    push('Project deleted', 'success')
  } catch (e) {
    push(errorMessage(e), 'error', 6000)
  }
}
</script>

<template>
  <div class="fade-up projects-page">
    <section class="dashboard-hero">
      <div class="dashboard-hero-copy">
        <p class="eyebrow">YOUR CREATOR WORKSPACE</p>
        <h1>Make the next<br /><span>one worth watching.</span></h1>
        <p>Start with a thought. Shape it into a script, direct the visuals, then turn it into a video ready to publish.</p>
        <RouterLink to="/new" class="hero-create-action">
          <AppIcon name="sparkles" :size="17" /> Create your next video <AppIcon name="arrow-right" :size="16" />
        </RouterLink>
        <div class="hero-process-line"><span>01 <b>IDEA</b></span><i /><span>02 <b>SCRIPT</b></span><i /><span>03 <b>VIDEO</b></span><i /><span>04 <b>PUBLISH</b></span></div>
      </div>
      <div class="dashboard-hero-art" aria-hidden="true">
        <div class="hero-art-glow" />
        <div class="hero-art-backdrop">
          <div class="hero-art-topline"><span>YOUR NEXT PROJECT</span><span class="hero-art-live-dot" /></div>
          <div class="hero-art-frame">
            <div class="hero-art-sun" />
            <div class="hero-art-horizon" />
            <div class="hero-art-mountain hero-art-mountain-one" />
            <div class="hero-art-mountain hero-art-mountain-two" />
            <div class="hero-art-play"><AppIcon name="play" :size="18" /></div>
          </div>
          <div class="hero-art-timeline">
            <span /><span /><span /><span /><span /><span /><span /><span />
          </div>
          <div class="hero-art-footer"><span>STORYBOARD</span><span>● READY WHEN YOU ARE</span></div>
        </div>
        <div class="hero-art-float hero-art-float-top"><AppIcon name="wand" :size="14" /> AI-directed scenes</div>
        <div class="hero-art-float hero-art-float-bottom"><AppIcon name="mic" :size="14" /> Narration + visuals</div>
      </div>
    </section>

    <section class="project-stats" aria-label="Workspace overview">
      <div class="project-stat">
        <span class="project-stat-icon"><AppIcon name="folder" :size="19" /></span>
        <div><span class="project-stat-label">All projects</span><strong>{{ stats.total }}</strong><small>Ideas in your library</small></div>
      </div>
      <div class="project-stat">
        <span class="project-stat-icon stat-icon-live"><AppIcon name="clock" :size="19" /></span>
        <div><span class="project-stat-label">In production</span><strong>{{ stats.generating }}</strong><small>Scripts being written</small></div>
      </div>
      <div class="project-stat">
        <span class="project-stat-icon stat-icon-ready"><AppIcon name="check" :size="19" /></span>
        <div><span class="project-stat-label">Scripts ready</span><strong>{{ stats.ready }}</strong><small>Ready for your direction</small></div>
      </div>
    </section>

    <section class="project-library">
      <div class="projects-toolbar">
        <div>
          <p class="eyebrow">YOUR LIBRARY</p>
          <div class="library-heading-row"><h2 class="section-heading">Recent projects</h2><span class="library-count">{{ visible.length }} shown</span></div>
          <p class="section-description">Pick up where you left off. Your latest work appears first.</p>
        </div>
        <div class="projects-tools">
          <div class="overflow-x-auto"><SegmentedControl v-model="filter" :options="filters" aria-label="Filter projects" /></div>
          <label class="search-field">
            <span class="sr-only">Search projects</span>
            <AppIcon name="search" :size="16" />
            <input v-model="query" type="search" placeholder="Find a project…" />
          </label>
        </div>
      </div>

      <div v-if="loading" class="project-grid" aria-busy="true">
        <div v-for="n in 3" :key="n" class="shimmer loading-project-card" />
      </div>

      <div v-else-if="loadError" class="empty-state error-state">
        <div class="empty-state-icon error-state-icon"><AppIcon name="alert" :size="23" /></div>
        <h2>We couldn’t load your projects</h2>
        <p>{{ loadError }}</p>
        <button class="primary-action mt-5" @click="load"><AppIcon name="refresh" /> Try again</button>
      </div>

      <div v-else-if="visible.length" class="project-grid">
        <ProjectCard v-for="p in visible" :key="p.id" :project="p" @open="open(p)" @remove="toDelete = p" />
      </div>

      <div v-else class="empty-state">
        <div class="empty-state-icon"><AppIcon name="film" :size="23" /></div>
        <h2>{{ projectsStore.projects.value.length ? 'No projects match that view' : 'Your first video starts with an idea' }}</h2>
        <p>{{ projectsStore.projects.value.length ? 'Try another search or switch the status filter to see more of your library.' : 'Drop in a topic, pick a production style and let the studio help you build the story.' }}</p>
        <RouterLink v-if="!projectsStore.projects.value.length" to="/new" class="primary-action mt-5">
          <AppIcon name="sparkles" /> Start creating
        </RouterLink>
      </div>
    </section>

    <ConfirmModal
      v-if="toDelete"
      title="Delete this project?"
      :message="'“' + toDelete.userPrompt + '”, its sections and its videos will be permanently deleted.'"
      confirm-label="Delete"
      danger
      @confirm="confirmDelete"
      @cancel="toDelete = null"
    />
  </div>
</template>
