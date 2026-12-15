export type VideoFormat = "documentary" | "narration" | "facts";
export type ProjectStatus =
  | "queued" | "researching" | "writing" | "directing" | "awaiting_review"
  | "rendering" | "complete" | "failed";

export type Source = { title: string; url: string; domain: string; excerpt: string };
export type Chapter = {
  id: string; position: number; title: string; summary: string;
  narration: string; status: string;
};
export type Scene = {
  id: string; position: number; chapterId?: string | null; chapterPosition: number;
  narration: string; visualPrompt: string; motionPrompt: string; sceneType: string;
  imagePath?: string | null; videoPath?: string | null; audioPath?: string | null;
  imageUrl?: string | null; videoUrl?: string | null; audioUrl?: string | null;
  imageCredit?: Record<string, unknown> | null; duration: number; status: string;
};
export type Project = {
  id: string; title: string; prompt: string; format: VideoFormat; style: string;
  targetMinutes: number; status: ProjectStatus; stage: string; progress: number;
  message: string; error?: string | null; research: Source[];
  chapters: Chapter[]; scenes: Scene[]; finalVideoUrl?: string | null;
  captionsUrl?: string | null; thumbnailUrl?: string | null;
  createdAt: string; updatedAt: string;
};
export type DraftChapter = { title: string; summary: string; narration: string };
export type DraftScene = {
  chapterPosition: number; narration: string; visualPrompt: string;
  motionPrompt: string; sceneType: "image" | "video" | "three"; duration: number;
};
