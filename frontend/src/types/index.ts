// UI-side shapes (camelCase). Raw API shapes are mapped in projectService.ts.

export type VideoType = 'auto' | 'facts' | 'story'
export type RenderMode = 'image' | 'documentary' | 'explainer' | 'motion_graphics' | 'map_timeline' | 'living_illustration' | 'editorial' | 'cinematic' | 'sleep'
export type GenerationStatus = 'generating' | 'ready' | 'failed'
export type FinalVideoStatus = 'none' | 'processing' | 'ready' | 'outdated' | 'failed'
export type SectionVideoStatus = 'pending' | 'processing' | 'ready' | 'failed'

export interface Voice {
  id: string
  label: string
  accent: string
}

export interface ResearchSource {
  title: string
  url: string
  domain: string | null
  excerpt: string
  similarity: number
}

export interface VisualBeat {
  narration: string
  visual: string
  onScreenText: string
  camera: string
  heroType?: string | null
  imageKind?: string | null
  sectionTitle?: string | null
  mapPlaces?: string[]
  timelineDate?: string | null
  timelineLabel?: string | null
  counter?: { value: number; prefix?: string; suffix?: string; caption?: string } | null
  imageUrl: string | null
  imageOrigin?: 'commons' | 'user' | null
  videoClipUrl?: string | null
  videoClipOrigin?: 'user_upload' | null
  characterUrl?: string | null
  characterOrigin?: 'user_upload' | null
  foregroundUrl?: string | null
  foregroundOrigin?: 'user_upload' | null
  imageTitle?: string | null
  imageCredit?: string | null
  imageLicense?: string | null
  imageLicenseUrl?: string | null
  imageSourceUrl?: string | null
  imageSearchQuery?: string | null
}

export interface ImageMetadata {
  origin: 'commons' | 'user' | 'none'
  title?: string | null
  credit?: string | null
  license?: string | null
  licenseUrl?: string | null
  sourceUrl?: string | null
  query?: string | null
}

export interface Section {
  position: number
  text: string
  title: string | null
  wordCount: number
  imagePrompt: string | null
  imageMetadata: ImageMetadata | null
  imageUrl: string | null
  imageIsOverride: boolean
  videoUrl: string | null
  creditsUrl: string | null
  subtitleUrl: string | null
  videoStatus: SectionVideoStatus
  videoError: string | null
  sources: ResearchSource[]
  visualPlan: VisualBeat[]
  similarityScore: number | null
  similarityThreshold: number | null
  groundingScore: number | null
  groundingFeedback: string | null
}

export interface Project {
  id: string
  userPrompt: string
  videoType: VideoType
  renderMode: RenderMode
  voiceModel: string
  wordsPerMinute: number
  similarityThreshold: number
  researchStatus: 'pending' | 'ready' | 'unavailable'
  researchError: string | null
  estimatedDurationInMinutes: number
  totalSections: number
  sectionsCompleted: number
  generationStatus: GenerationStatus
  generationError: string | null
  finalVideoStatus: FinalVideoStatus
  finalVideoUrl: string | null
  finalVideoError: string | null
  createdAt: string
  updatedAt: string
}

/** Values collected by the New project form. */
export interface NewProjectForm {
  userPrompt: string
  videoType: VideoType
  renderMode: Exclude<RenderMode, 'image'>
  estimatedDurationInMinutes: number
  wordsPerMinute: number
  totalSections: number | null
  voiceModel: string
  similarityThreshold: number | null // null = automatic facts/story recommendation
}
