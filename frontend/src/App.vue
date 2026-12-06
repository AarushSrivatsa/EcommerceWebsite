<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'
import AppIcon from '@/components/AppIcon.vue'
import ToastHost from '@/components/ToastHost.vue'

const route = useRoute()
const pageTitle = computed(() => String(route.meta.title ?? 'Projects'))
const onProjects = computed(() => route.name === 'projects' || route.name === 'project')
const isNewProject = computed(() => route.name === 'new')
</script>

<template>
  <div class="studio-shell">
    <a class="skip-to-content" href="#studio-main-content">Skip to content</a>

    <aside class="studio-sidebar" aria-label="Main navigation">
      <div class="sidebar-brand-area">
        <RouterLink to="/" class="studio-brand">
          <span class="studio-brand-mark"><AppIcon name="film" :size="20" /></span>
          <span class="studio-brand-copy"><strong>Script to Video</strong><small>CREATOR STUDIO</small></span>
        </RouterLink>
      </div>

      <div class="studio-nav-group">
        <div class="studio-nav-label">WORKSPACE</div>
        <nav class="studio-nav">
          <RouterLink to="/" class="studio-nav-link" :class="{ active: onProjects }" :aria-current="onProjects ? 'page' : undefined">
            <span class="studio-nav-icon"><AppIcon name="folder" :size="18" /></span>
            <span>Projects</span>
            <span v-if="route.name === 'projects'" class="nav-current-dot" />
          </RouterLink>
          <RouterLink to="/youtube" class="studio-nav-link" :class="{ active: route.name === 'youtube' }" :aria-current="route.name === 'youtube' ? 'page' : undefined">
            <span class="studio-nav-icon"><AppIcon name="upload" :size="18" /></span>
            <span>YouTube channels</span>
          </RouterLink>
        </nav>
      </div>

      <RouterLink to="/new" class="studio-new-project">
        <span class="new-project-mark"><AppIcon name="plus" :size="18" /></span>
        <span class="new-project-copy"><strong>Create a video</strong><small>Start with an idea</small></span>
        <AppIcon name="arrow-right" :size="16" />
      </RouterLink>

      <div class="sidebar-workflow-card">
        <div class="sidebar-workflow-art" aria-hidden="true">
          <span class="workflow-art-frame"><AppIcon name="play" :size="15" /></span>
          <span class="workflow-art-line" />
          <span class="workflow-art-dot" />
        </div>
        <p class="sidebar-workflow-kicker">THE CREATOR WORKFLOW</p>
        <strong>Idea in. Video out.</strong>
        <p>Write, shape and publish your next video from one focused workspace.</p>
        <div class="sidebar-workflow-stages"><span>IDEA</span><i /><span>SCRIPT</span><i /><span>VIDEO</span></div>
      </div>

      <div class="studio-sidebar-bottom">
        <span class="sidebar-avatar"><AppIcon name="sparkles" :size="16" /></span>
        <div><strong>Your creative workspace</strong><small>Make something worth watching.</small></div>
      </div>
    </aside>

    <div class="studio-main">
      <header class="studio-topbar">
        <div class="topbar-context">
          <div class="studio-breadcrumb">
            <span>Workspace</span>
            <AppIcon name="chevron-right" :size="14" />
            <strong>{{ pageTitle }}</strong>
          </div>
          <p class="topbar-subline">{{ isNewProject ? 'Set the direction for your next video.' : route.name === 'youtube' ? 'Manage where your finished videos go.' : route.name === 'project' ? 'Your script, scenes and final cut.' : 'Your ideas, scripts and finished videos.' }}</p>
        </div>
        <div class="topbar-actions">
          <span class="topbar-workspace-label"><span /> CREATOR WORKSPACE</span>
          <RouterLink v-if="!isNewProject" to="/new" class="topbar-new"><AppIcon name="plus" :size="16" /> New video</RouterLink>
        </div>
      </header>

      <main id="studio-main-content" class="studio-content" tabindex="-1">
        <RouterView v-slot="{ Component }">
          <component :is="Component" />
        </RouterView>
      </main>
    </div>

    <nav class="studio-mobile-nav" aria-label="Main navigation">
      <RouterLink to="/" :class="{ active: onProjects }" :aria-current="onProjects ? 'page' : undefined"><AppIcon name="folder" :size="19" /><span>Projects</span></RouterLink>
      <RouterLink to="/new" :class="{ active: route.name === 'new' }" :aria-current="route.name === 'new' ? 'page' : undefined"><AppIcon name="plus" :size="19" /><span>Create</span></RouterLink>
      <RouterLink to="/youtube" :class="{ active: route.name === 'youtube' }" :aria-current="route.name === 'youtube' ? 'page' : undefined"><AppIcon name="upload" :size="19" /><span>YouTube</span></RouterLink>
    </nav>
    <ToastHost />
  </div>
</template>
