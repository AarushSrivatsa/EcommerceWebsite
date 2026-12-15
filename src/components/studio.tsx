"use client";

import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Player } from "@remotion/player";
import { MainVideo, type RenderScene } from "@/remotion/composition";
import { ThreeScenePreview } from "./three-scene-preview";
import type { Project, Scene } from "@/lib/types";
import {
  Activity, ArrowLeft, ArrowRight, AudioLines, Bot, Check, ChevronDown,
  Clapperboard, Film, FolderOpen, LoaderCircle, MessageSquare, Plus,
  RefreshCw, Send, Sparkles, WandSparkles, Video, Download,
} from "lucide-react";

type ProjectCard={id:string;title:string;prompt:string;status:string;stage:string;progress:number;message:string;updatedAt:string};
type StudioProject=Project & {finalVideoUrl?:string|null;captionsUrl?:string|null;scenes:Array<Scene & {imageUrl?:string|null;audioUrl?:string|null}>};
type Health={status:string;agents?:Record<string,boolean>;missing?:string[]};

async function request<T>(url:string,init?:RequestInit):Promise<T>{
  const response=await fetch(url,{...init,headers:{"Content-Type":"application/json",...(init?.headers??{})}});
  const payload=await response.json().catch(()=>({}));
  if(!response.ok)throw new Error(payload.error??"Request failed.");
  return payload as T;
}
function statusLabel(status:string){return status.replaceAll("_"," ").replaceAll("-"," ");}
function shortDate(value:string){try{return new Date(value).toLocaleDateString(undefined,{month:"short",day:"numeric"});}catch{return "";}}
function durationFrames(scenes:RenderScene[]){return Math.max(240,scenes.reduce((sum,scene)=>sum+Math.round(scene.durationSeconds*24),0));}

export function Studio(){
  const [projects,setProjects]=useState<ProjectCard[]>([]);
  const [project,setProject]=useState<StudioProject|null>(null);
  const [prompt,setPrompt]=useState("");
  const [format,setFormat]=useState("documentary");
  const [style,setStyle]=useState("cinematic");
  const [minutes,setMinutes]=useState(8);
  const [instruction,setInstruction]=useState("");
  const [busy,setBusy]=useState(false);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState("");
  const [health,setHealth]=useState<Health|null>(null);
  const [activeTab,setActiveTab]=useState<"overview"|"script"|"scenes">("overview");
  const [selectedScene,setSelectedScene]=useState(0);

  const loadProjects=useCallback(async()=>{
    try{const result=await request<{projects:ProjectCard[]}>("/api/projects");setProjects(result.projects);}
    catch(e){setError(e instanceof Error?e.message:"Could not load projects.");}
    finally{setLoading(false);}
  },[]);

  const openProject=useCallback(async(id:string)=>{
    setError("");
    try{
      const result=await request<StudioProject>("/api/projects/"+id);
      setProject(result);setActiveTab("overview");setSelectedScene(0);
    }catch(e){setError(e instanceof Error?e.message:"Could not open project.");}
  },[]);

  useEffect(()=>{
    void loadProjects();
    void request<Health>("/api/health").then(setHealth).catch(()=>setHealth({status:"offline"}));
  },[loadProjects]);

  useEffect(()=>{
    if(!project||!["queued","researching","writing","directing","rendering"].includes(project.status))return;
    const timer=setInterval(()=>{
      void openProject(project.id);
      void loadProjects();
    },2500);
    return ()=>clearInterval(timer);
  },[project?.id,project?.status,openProject,loadProjects]);

  async function createProject(event:FormEvent){
    event.preventDefault();
    if(prompt.trim().length<8)return;
    setBusy(true);setError("");
    try{
      const created=await request<{id:string}>("/api/projects",{method:"POST",body:JSON.stringify({prompt,format,style,targetMinutes:minutes})});
      setPrompt("");await loadProjects();await openProject(created.id);
    }catch(e){setError(e instanceof Error?e.message:"Could not start production.");}
    finally{setBusy(false);}
  }

  async function approve(){
    if(!project)return;
    setBusy(true);setError("");
    try{await request("/api/projects/"+project.id+"/approve",{method:"POST",body:JSON.stringify({stage:"storyboard"})});await openProject(project.id);}
    catch(e){setError(e instanceof Error?e.message:"Could not approve storyboard.");}
    finally{setBusy(false);}
  }

  async function revise(event:FormEvent){
    event.preventDefault();
    if(!project||instruction.trim().length<4)return;
    setBusy(true);setError("");
    try{
      await request("/api/projects/"+project.id+"/chat",{method:"POST",body:JSON.stringify({instruction})});
      setInstruction("");await openProject(project.id);
    }catch(e){setError(e instanceof Error?e.message:"Revision failed.");}
    finally{setBusy(false);}
  }

  async function retry(){
    if(!project)return;setBusy(true);setError("");
    try{await request("/api/projects/"+project.id+"/retry",{method:"POST",body:"{}"});await openProject(project.id);}
    catch(e){setError(e instanceof Error?e.message:"Could not retry.");}
    finally{setBusy(false);}
  }

  const isRunning=Boolean(project&&["queued","researching","writing","directing","rendering"].includes(project.status));
  const renderScenes=useMemo<RenderScene[]>(()=>project?.scenes.map((scene,index)=>({
    id:scene.id,title:project.chapters.find((c)=>c.position===scene.chapterPosition)?.title??"Scene",
    caption:scene.narration,visualPrompt:scene.visualPrompt,motionPrompt:scene.motionPrompt,
    imageUrl:scene.imageUrl??null,audioUrl:scene.audioUrl??null,
    durationSeconds:scene.duration,seed:index+1,style:project.style,
  }))??[],[project]);
  const selected=project?.scenes[Math.min(selectedScene,Math.max(0,(project.scenes.length||1)-1))];

  return <div className="studio-shell">
    <aside className="sidebar">
      <button className="brand" onClick={()=>setProject(null)}>
        <span className="brand-mark"><Clapperboard size={19}/></span>
        <span><span className="brand-name">stillroom</span><span className="brand-sub">AGENTIC VIDEO STUDIO</span></span>
      </button>
      <div>
        <div className="nav-label">WORKSPACE</div>
        <button className={"nav-item "+(!project?"active":"")} onClick={()=>setProject(null)}><FolderOpen size={16}/> All productions</button>
        <button className="nav-item" onClick={()=>{setProject(null);document.getElementById("prompt-box")?.focus();}}><Plus size={16}/> New production</button>
      </div>
      <div className="sidebar-projects">
        <div className="nav-label">RECENT PROJECTS</div>
        {projects.slice(0,6).map((item)=><button key={item.id} className={"project-link "+(project?.id===item.id?"selected":"")} onClick={()=>void openProject(item.id)}>
          <span className="project-link-dot"/><span className="project-link-title">{item.title}</span>
        </button>)}
        {!projects.length&&!loading&&<p className="muted small" style={{padding:"0 10px"}}>No productions yet.</p>}
      </div>
      <div className="sidebar-footer">
        <div className="connection-line"><span className={"connection-dot "+(health?.status==="ok"?"":"warning")}/>{health?.status==="ok"?"SYSTEM READY":"SETUP CHECK"}</div>
        <p>Render hosts the studio. Your PC runs the long media jobs.</p>
      </div>
    </aside>

    <main className="main">
      <header className="topbar">
        <div className="breadcrumb">STILLROOM <span>/</span> {project?"PRODUCTION":"LIBRARY"}</div>
        <div className="topbar-right"><span className="live-pill"><span/> AI WORKFLOW</span><span className="avatar">SR</span></div>
      </header>

      {error&&<div className="error-banner">{error}<button onClick={()=>setError("")}>Dismiss</button></div>}

      {!project? <div className="library">
        <section className="hero">
          <div className="hero-kicker"><Sparkles size={13}/> YOUR AUTONOMOUS PRODUCTION STUDIO</div>
          <h1>Make a film out of <span>any idea.</span></h1>
          <p>Give the studio a subject, story or narration brief. Its agents research, write, direct, generate visuals, animate scenes and assemble an editable film. You step in when it matters.</p>
          <form className="create-card" onSubmit={createProject}>
            <div className="prompt-label"><span>WHAT SHOULD WE MAKE?</span><span>{prompt.length}/4000</span></div>
            <textarea id="prompt-box" className="prompt-box" value={prompt} onChange={(e)=>setPrompt(e.target.value)} placeholder="A 12-minute documentary about the mystery of the deep ocean, with chapters, surprising discoveries and cinematic underwater visuals..." maxLength={4000}/>
            <div className="create-controls">
              <select className="select" value={format} onChange={(e)=>setFormat(e.target.value)}>
                <option value="documentary">Documentary / chapters</option><option value="facts">Facts and discoveries</option><option value="narration">Solo narration</option>
              </select>
              <select className="select" value={style} onChange={(e)=>setStyle(e.target.value)}>
                <option value="cinematic">Cinematic</option><option value="documentary">Documentary</option><option value="editorial">Editorial / archival</option><option value="explainer">Explainer / motion graphics</option><option value="dreamlike">Dreamlike / atmospheric</option>
              </select>
              <select className="select" value={minutes} onChange={(e)=>setMinutes(Number(e.target.value))}>
                <option value={3}>3 min</option><option value={5}>5 min</option><option value={8}>8 min</option><option value={10}>10 min</option><option value={15}>15 min</option><option value={20}>20 min</option>
              </select>
              <button className="primary create-button" disabled={busy||prompt.trim().length<8}>{busy?<LoaderCircle className="spin" size={15}/>:<WandSparkles size={15}/>} Start production <ArrowRight size={14}/></button>
            </div>
            <div className="form-footnote"><span>Research → script → storyboard → render → preview</span><span>Approval before rendering</span></div>
          </form>
        </section>

        <section className="library-projects">
          <div className="section-head"><div><h2>Your productions</h2><p>Every project remains editable after its first render.</p></div><span className="count-badge">{projects.length} PROJECTS</span></div>
          {loading?<div className="empty-state"><LoaderCircle className="spin"/> Loading your studio…</div>:projects.length?<div className="project-grid">
            {projects.map((item)=><button className="project-card" key={item.id} onClick={()=>void openProject(item.id)}>
              <div className="project-card-top"><span className="card-icon"><Film size={17}/></span><span className={"status "+(item.status==="failed"?"failed":item.status==="complete"?"complete":isActiveStatus(item.status)?"running":"")}>{statusLabel(item.status)}</span></div>
              <h3>{item.title}</h3><p>{item.prompt}</p>
              <div className="mini-progress"><span style={{width:item.progress+"%"}}/></div>
              <div className="card-meta"><span>{item.stage}</span><span>{shortDate(item.updatedAt)} <ArrowRight size={12}/></span></div>
            </button>)}
          </div>:<div className="empty-state"><div className="empty-orb"><Clapperboard size={27}/></div><h3>Your next film starts here.</h3><p>Enter an idea above. The agents will handle the production process.</p></div>}
        </section>

        <section className="bottom-notes">
          <div><span className="note-icon"><Bot size={16}/></span><div><strong>Specialists, not a prompt chain</strong><p>Research, writing, direction, visuals, audio and revisions have distinct roles and tools.</p></div></div>
          <div><span className="note-icon"><Activity size={16}/></span><div><strong>Resumable production</strong><p>Project state, chapters and scenes are saved as each stage completes.</p></div></div>
          <div><span className="note-icon"><MessageSquare size={16}/></span><div><strong>Edit by asking</strong><p>Tell the studio what to change. It targets the affected chapter and its dependent assets.</p></div></div>
        </section>
      </div> :
      <div className="production-view">
        <button className="back-link" onClick={()=>setProject(null)}><ArrowLeft size={14}/> All productions</button>
        <div className="detail-heading">
          <div><div className="hero-kicker"><Clapperboard size={13}/> {project.format.toUpperCase()} · {project.style.toUpperCase()}</div><h1>{project.title}</h1><p>{project.prompt}</p></div>
          <span className={"status large-status "+(project.status==="complete"?"complete":project.status==="failed"?"failed":isRunning?"running":"")}>{statusLabel(project.status)}</span>
        </div>
        <div className="progress-panel">
          <div className="progress-copy"><span>{project.message}</span><strong>{project.progress}%</strong></div>
          <div className="progress-track"><span style={{width:project.progress+"%"}}/></div>
          <div className="progress-stage"><span>{project.stage}</span>{isRunning&&<span className="processing"><LoaderCircle size={12} className="spin"/> RUNNING</span>}</div>
        </div>

        {project.status==="failed"&&<div className="error-panel"><strong>Production paused</strong><p>{project.error??"A stage failed."}</p><button className="secondary" onClick={()=>void retry()} disabled={busy}><RefreshCw size={14}/> Retry from saved state</button></div>}

        <div className="tab-row">
          <button className={activeTab==="overview"?"active":""} onClick={()=>setActiveTab("overview")}>Overview</button>
          <button className={activeTab==="script"?"active":""} onClick={()=>setActiveTab("script")}>Script <span>{project.chapters.length}</span></button>
          <button className={activeTab==="scenes"?"active":""} onClick={()=>setActiveTab("scenes")}>Scenes <span>{project.scenes.length}</span></button>
        </div>

        {activeTab==="overview"&&<div className="production-grid">
          <section className="panel preview-panel">
            <div className="panel-head"><div><span className="eyebrow">FILM PREVIEW</span><h2>{project.status==="complete"?"Your film is ready":"Storyboard preview"}</h2></div><span className="quality-label">{project.status==="complete"?"MP4 MASTER":"LIVE COMPOSITION"}</span></div>
            {project.finalVideoUrl?<video className="video-player" src={project.finalVideoUrl} controls playsInline preload="metadata"/>:
              renderScenes.length?<Player component={MainVideo} inputProps={{scenes:renderScenes,width:1280,height:720,fps:24}} durationInFrames={durationFrames(renderScenes)} fps={24} compositionWidth={1280} compositionHeight={720} controls style={{width:"100%",aspectRatio:"16/9",borderRadius:12,overflow:"hidden"}}/>:
              <div className="preview-empty"><Clapperboard size={30}/><p>The director's storyboard preview will appear here.</p></div>}
            <div className="preview-foot"><span><span className="tiny-live"/> {project.finalVideoUrl?"FINAL RENDER":"REMOTION PLAYER"}</span><span>{project.targetMinutes} MIN TARGET</span></div>
            {project.finalVideoUrl&&<div className="download-row"><a className="primary" href={project.finalVideoUrl} target="_blank" rel="noreferrer" download><Download size={14}/> Download MP4</a>{project.captionsUrl&&<a className="secondary" href={project.captionsUrl} target="_blank" rel="noreferrer" download>Download subtitles</a>}</div>}
            {project.status==="awaiting_review"&&<div className="approval-card"><div><strong>Storyboard ready for your approval</strong><p>Approve to generate the visual assets, narration audio and final MP4.</p></div><button className="primary" onClick={()=>void approve()} disabled={busy}><Check size={14}/> Approve & render <ArrowRight size={14}/></button></div>}
          </section>

          <aside className="panel scene-inspector">
            <div className="panel-head"><div><span className="eyebrow">DIRECTOR'S VIEW</span><h2>Selected scene</h2></div><span className="scene-number">{selected?String(selected.position).padStart(2,"0"):"—"}</span></div>
            {selected?<><ThreeScenePreview seed={selected.position} prompt={selected.visualPrompt}/><div className="inspector-copy"><strong>{project.chapters.find((c)=>c.position===selected.chapterPosition)?.title??"Scene"}</strong><p>{selected.visualPrompt}</p><div className="motion-note"><span>MOTION</span>{selected.motionPrompt}</div></div></>:
              <div className="preview-empty compact"><Video size={25}/><p>Scenes will appear after the Director finishes.</p></div>}
          </aside>
        </div>}

        {activeTab==="script"&&<section className="panel script-panel">
          <div className="panel-head"><div><span className="eyebrow">WRITING ROOM</span><h2>Project narration</h2></div><span className="quality-label">{project.chapters.reduce((n,c)=>n+c.narration.split(/\s+/).filter(Boolean).length,0).toLocaleString()} WORDS</span></div>
          {project.chapters.length?project.chapters.map((chapter)=><details className="chapter" key={chapter.id} open={project.chapters.length===1}>
            <summary><span className="chapter-index">{String(chapter.position).padStart(2,"0")}</span><span className="chapter-title"><strong>{chapter.title}</strong><small>{chapter.narration.split(/\s+/).filter(Boolean).length} words · {chapter.summary}</small></span><ChevronDown size={16}/></summary>
            <div className="chapter-text">{chapter.narration}</div>
          </details>):<div className="empty-state">The script is being written.</div>}
        </section>}

        {activeTab==="scenes"&&<section className="panel scenes-panel">
          <div className="panel-head"><div><span className="eyebrow">STORYBOARD</span><h2>Visual sequence</h2></div><span className="quality-label">{project.scenes.length} SHOTS</span></div>
          <div className="scene-list">{project.scenes.map((scene)=> <button key={scene.id} className={"scene-row "+(selectedScene===scene.position-1?"selected":"")} onClick={()=>{setSelectedScene(scene.position-1);}}>
            <span className="scene-index">{String(scene.position).padStart(2,"0")}</span><span className="scene-row-content"><strong>{project.chapters.find((c)=>c.position===scene.chapterPosition)?.title??"Chapter"}</strong><small>{scene.visualPrompt}</small></span><span className="scene-time">{Math.round(scene.duration)}s</span><ArrowRight size={14}/>
          </button>)}</div>
        </section>}

        <section className="chat-panel">
          <div className="chat-header"><span className="chat-avatar"><Sparkles size={15}/></span><div><strong>Talk to the Producer</strong><p>Request a precise change. The studio will preserve unaffected work.</p></div></div>
          <form onSubmit={revise} className="chat-form">
            <textarea value={instruction} onChange={(e)=>setInstruction(e.target.value)} placeholder="Change chapter 2 to explain the discovery more clearly. Replace the visuals in scene 5 with something more cinematic..." rows={2}/>
            <button className="primary" disabled={busy||instruction.trim().length<4}>{busy?<LoaderCircle size={14} className="spin"/>:<Send size={14}/>} Send revision</button>
          </form>
          <div className="chat-foot"><span>Autonomous edits · Human approval before rerender</span><span><AudioLines size={12}/> {health?.agents?.tts?"TTS enabled":"TTS opt-in"}</span></div>
        </section>
      </div>}
    </main>
  </div>;
}

function isActiveStatus(status:string){return ["queued","researching","writing","directing","rendering"].includes(status);}
