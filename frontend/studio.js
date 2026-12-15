(() => {
const $ = (s, root=document) => root.querySelector(s);
const state={projects:[],activeId:null,project:null,pollTimer:null};
const workspace=$("#workspace");
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const nice=v=>String(v||"").replace(/[_-]/g," ").replace(/\b\w/g,c=>c.toUpperCase());
const date=v=>v?new Date(v).toLocaleDateString(undefined,{month:"short",day:"numeric",year:"numeric"}):"Just now";
async function api(path,opts={}){
 const r=await fetch(path,{...opts,headers:{"Content-Type":"application/json",...(opts.headers||{})}});
 if(!r.ok){let m="Request failed ("+r.status+")";try{const b=await r.json();m=b.detail||b.message||m;}catch{}throw new Error(m);}
 if(r.status===204)return null;return r.json();
}
function toast(msg,error=false){const n=document.createElement("div");n.className="toast"+(error?" error":"");n.textContent=msg;$("#toast-root").append(n);setTimeout(()=>n.remove(),4200);}
const working=p=>p&&["queued","processing"].includes(p.status);
function status(p){return ({awaiting_outline:"Review outline",awaiting_script:"Review narration",awaiting_storyboard:"Review visual direction",awaiting_final_review:"Review final film",complete:"Complete",failed:"Needs retry"})[p.status]||nice(p.stage||p.status);}
function sidebar(){
 $("#project-list").innerHTML=state.projects.length?state.projects.map(p=>'<button class="sidebar-project '+(state.activeId===p.id?"active":"")+'" data-open="'+esc(p.id)+'"><strong>'+esc(p.topic)+'</strong><small><span class="mini-dot '+(working(p)?"working":p.status==="failed"?"failed":"")+'"></span>'+esc(status(p))+'</small></button>').join(""):'<div class="sidebar-loading">Your productions will appear here.</div>';
}
async function loadProjects(){try{state.projects=await api("/api/projects");sidebar();}catch(e){$("#project-list").innerHTML='<div class="sidebar-loading">Studio connection unavailable.</div>';toast(e.message,true);}}
function library(){
 $("#crumb-current").textContent="YOUR LIBRARY";
 const total=state.projects.length,active=state.projects.filter(working).length,ready=state.projects.filter(p=>p.status==="complete").length;
 let cards=state.projects.map(p=>'<button class="production-card" data-open="'+esc(p.id)+'" style="text-align:left;color:inherit;cursor:pointer"><span class="num">'+esc(date(p.updated_at))+'</span><h3>'+esc(p.topic)+'</h3><p>'+esc(nice(p.style))+' · '+esc(nice(p.video_type))+' · '+(p.progress||0)+'%</p><p style="margin-top:12px;color:#d5c7a4">'+esc(status(p))+' →</p></button>').join("");
 workspace.innerHTML='<section class="hero"><div><div class="eyebrow">A SMALL STUDIO FOR THOUGHTFUL FILMS</div><h1>Make something<br><em>worth listening to.</em></h1><p>From the first research query to a finished, narrated film. The studio does the writing, visual direction, animation, voice, sound, captions and assembly. You make the creative calls — never the editing decisions.</p><button class="primary" id="hero-create">＋ Start a production</button></div><div class="hero-art" aria-hidden="true"><div class="hero-moon"></div><div class="hero-hill"></div><div class="hero-hill two"></div><div class="hero-art-caption">A QUIETER KIND OF STORY</div><div class="hero-art-label">RESEARCH · STORY · IMAGE · SOUND</div></div></section>'+
 '<div class="stats-row"><div class="stat"><small>Your productions</small><strong>'+total+'</strong></div><div class="stat"><small>In the studio</small><strong>'+active+'</strong></div><div class="stat"><small>Finished films</small><strong>'+ready+'</strong></div></div>'+
 '<div class="section-heading"><div><h2>Your library</h2><p>Every film, from first idea to final export.</p></div></div>'+
 (total?'<div class="cards">'+cards+'</div>':'<div class="empty-state"><h2>Nothing in the edit suite yet.</h2><p>Start with a subject you love. The studio will turn it into a researched, narrated film.</p><button class="primary" id="empty-create">Create your first film</button></div>')+
 '<div class="section-heading"><div><h2>A deliberate workflow</h2><p>AI handles production. You keep creative control at the important moments.</p></div></div><div class="cards"><article class="production-card"><span class="num">01 / THINK</span><h3>Find the story</h3><p>Research, source collection, an outline and a clear editorial angle.</p></article><article class="production-card"><span class="num">02 / SHAPE</span><h3>Make it yours</h3><p>Review the script and the studio’s automatically directed visual language.</p></article><article class="production-card"><span class="num">03 / FINISH</span><h3>Watch the film</h3><p>Scene animation, narration, soundtrack, captions, thumbnail and publishing pack.</p></article></div>';
}
function createForm(){
 $("#crumb-current").textContent="NEW PRODUCTION";
 workspace.innerHTML='<div class="eyebrow">THE CREATIVE BRIEF</div><h1 style="font:500 clamp(34px,4vw,52px) Playfair Display;margin:13px 0 8px">What should we make?</h1><p class="hint" style="max-width:650px;font-size:13px">Give the studio the subject and the feeling. It researches, plans, writes, directs, narrates and assembles the film. You approve the important creative decisions along the way.</p>'+
 '<form id="create-form" class="form-card"><div class="form-grid"><div class="field full"><label for="topic">The subject</label><textarea id="topic" name="topic" maxlength="700" required placeholder="100 quiet facts about the universe, from the birth of stars to the edge of the observable cosmos…"></textarea><span class="hint">A topic, a question, or the kind of story you want to tell.</span></div>'+
 '<div class="field"><label for="video-type">Story format</label><select id="video-type" name="video_type"><option value="facts">Relaxing facts</option><option value="story">Narrative / chapters</option></select></div>'+
 '<div class="field"><label for="style">Visual and audio language</label><select id="style" name="style"><option value="sleep">Sleepy / ambient</option><option value="documentary">Documentary</option><option value="explainer">Educational explainer</option><option value="cinematic">Cinematic story</option><option value="editorial">Editorial / archive</option></select></div>'+
 '<div class="field"><label for="minutes">Target runtime</label><select id="minutes" name="target_minutes"><option value="5">5 minutes</option><option value="10" selected>10 minutes</option><option value="20">20 minutes</option><option value="30">30 minutes</option><option value="45">45 minutes</option><option value="60">60 minutes</option><option value="90">90 minutes</option></select></div>'+
 '<div class="field"><label for="pace">Narration pace</label><select id="pace" name="words_per_minute"><option value="90">Very slow · 90 wpm</option><option value="110" selected>Gentle · 110 wpm</option><option value="130">Measured · 130 wpm</option><option value="150">Natural · 150 wpm</option></select></div>'+
 '<div class="field"><label for="voice">Narrator</label><select id="voice" name="voice"><option value="Zoey">Zoey · warm and soft</option></select></div></div>'+
 '<div class="form-footer"><span class="hint">First: research and an outline. Nothing is rendered until you approve the creative plan.</span><button class="primary" type="submit">Research & build outline →</button></div></form>';
}
function rail(active){
 const names=["Idea","Outline","Script","Visual direction","Film"];
 return '<div class="stage-rail">'+names.map((n,i)=>'<div class="stage '+(i+1<active?"done":i+1===active?"active":"")+'"><span class="stage-icon">'+(i+1<active?"✓":("0"+(i+1)).slice(-2))+'</span>'+n+'</div>').join("")+'</div>';
}
function outlineView(p){
 return '<section class="detail-card"><div class="eyebrow">YOUR FIRST CREATIVE REVIEW</div><h2>'+esc(p.working_title||p.topic)+'</h2><p class="lead">'+esc(p.creative_direction||"The studio researched the topic and mapped the story. Review the chapters before the narration is written.")+'</p>'+
 (p.outline||[]).map((c,i)=>'<div class="outline-row"><div class="ordinal">'+("0"+(i+1)).slice(-2)+'</div><div><strong>'+esc(c.title)+'</strong><p>'+esc(c.brief)+'</p></div></div>').join("")+
 '<div class="review-callout"><div><strong>Does this feel like the right film?</strong><p>Approve the story plan. The writer drafts each chapter and checks it against the collected sources.</p></div><button class="primary" data-approve="outline">Approve outline & write script →</button></div></section>';
}
function scriptView(p){
 return '<section class="detail-card"><div class="eyebrow">THE WRITING ROOM</div><h2>Read the narration, not a prompt.</h2><p class="lead">Each chapter was written against the research and the story so far. Expand any chapter to read it. You can adjust words if something does not sound right; there is no animation or editing work here.</p>'+
 (p.chapters||[]).map(c=>'<details class="chapter"><summary><span><strong>'+("0"+c.position).slice(-2)+' · '+esc(c.title)+'</strong><small>　'+c.word_count+' words</small></span><span>⌄</span></summary><div class="chapter-body"><p>'+esc(c.narration)+'</p><div class="source-list">'+(c.sources||[]).slice(0,5).map(s=>'<a class="source-link" href="'+esc(s.url)+'" target="_blank" rel="noopener">'+esc(s.domain||s.title)+'</a>').join("")+'</div><button class="quiet" style="margin-top:12px" data-edit="'+esc(c.id)+'">Edit this narration</button></div></details>').join("")+
 '<button class="secondary" data-download-script>↓ Download complete screenplay</button><div class="review-callout"><div><strong>Ready to direct the visuals?</strong><p>Once approved, every paragraph becomes a scene automatically. The studio handles images, movement, animation and timing.</p></div><button class="primary" data-approve="script">Approve script & direct film →</button></div></section>';
}
function storyboardView(p){
 const scenes=p.scenes||[];
 return '<section class="detail-card"><div class="eyebrow">THE DIRECTOR’S PLAN</div><h2>The studio has directed the scenes.</h2><p class="lead">This is a visual preview, not an editing timeline. The agent matched narration beats with scene directions and reusable imagery where available. You do not need to adjust frames, assets, keyframes or animation. The same visual system is applied automatically to the film.</p><div class="scene-grid">'+scenes.slice(0,18).map(s=>'<article class="scene-card">'+(s.image_url?'<img loading="lazy" src="'+esc(s.image_url)+'" alt="'+esc(s.visual_direction)+'">':'<div class="scene-placeholder">ORIGINAL MOTION SCENE</div>')+'<div class="scene-copy"><strong>SCENE '+("0"+s.position).slice(-2)+' · CHAPTER '+s.chapter_position+'</strong><p>'+esc(s.visual_direction)+'</p>'+(s.image_credit?'<small class="hint">Image: '+esc(s.image_credit.artist||s.image_credit.title||"Wikimedia Commons")+' · '+esc(s.image_credit.license||"Licence information unavailable")+(s.image_credit.source_url?' · <a class="source-link" href="'+esc(s.image_credit.source_url)+'" target="_blank" rel="noopener">Source</a>':'')+'</small>':'')+'</div></article>').join("")+'</div>'+
 (scenes.length>18?'<p class="hint" style="margin-top:13px">Showing 18 preview scenes. The film contains '+scenes.length+' directed scenes.</p>':'')+
 '<div class="review-callout"><div><strong>Happy with the overall visual direction?</strong><p>One approval starts narration, automatic scene animation, soundtrack, captions, thumbnail and final assembly.</p></div><button class="primary" data-approve="storyboard">Approve direction & make the film →</button></div></section>';
}
function finalView(p){
 const k=p.publish_kit||{},complete=p.status==="complete";
 return '<section class="detail-card"><div class="eyebrow">'+(complete?"APPROVED MASTER":"FINAL CUT · REVIEW")+'</div><h2>'+(complete?"Your film is finished.":"The film is ready to watch.")+'</h2><p class="lead">'+(complete?"The final cut has your approval. Your complete publishing pack is below.":"Watch the finished master. Captions, thumbnail and upload metadata are already prepared.")+'</p>'+
 '<div class="final-grid"><div><video class="video-player" controls playsinline preload="metadata" src="'+esc(p.final_video_url)+'"></video><div class="form-footer" style="margin-top:13px"><span class="hint">Final MP4 · stored in your existing video bucket</span><a class="secondary" href="'+esc(p.final_video_url)+'" target="_blank" rel="noopener" download>↓ Save MP4</a></div></div><div>'+
 (p.thumbnail_url?'<img class="preview-image" src="'+esc(p.thumbnail_url)+'" alt="Video thumbnail">':'')+
 '<div class="asset-card" style="margin-top:10px"><strong>Captions</strong><small>Timed SRT subtitles generated from narration.</small><a class="source-link" href="'+esc(p.captions_url)+'" target="_blank" download>↓ Download captions</a></div>'+
 '<div class="asset-card"><strong>Thumbnail</strong><small>Ready-to-upload 16:9 cover image.</small><a class="source-link" href="'+esc(p.thumbnail_url)+'" target="_blank" download>↓ Download thumbnail</a></div></div></div>'+
 '<div class="section-heading"><div><h2>Publishing kit</h2><p>Metadata, description and source notes are ready too.</p></div></div>'+
 '<div class="asset-card"><strong>Suggested title</strong><div class="publish-box" id="kit-title">'+esc(k.title||p.topic)+'</div><button class="quiet" style="margin-top:8px" data-copy="kit-title">Copy title</button></div>'+
 '<div class="asset-card"><strong>Description and chapters</strong><div class="publish-box" id="kit-description">'+esc(k.description||"")+'</div><button class="quiet" style="margin-top:8px" data-copy="kit-description">Copy description</button></div>'+
 '<div class="asset-card"><strong>Tags</strong><div class="publish-box" id="kit-tags">'+esc((k.tags||[]).join(", "))+'</div><button class="quiet" style="margin-top:8px" data-copy="kit-tags">Copy tags</button></div><button class="secondary" data-download-script>↓ Download screenplay</button>'+
 (complete?'<div class="review-callout"><div><strong>Approved and ready.</strong><p>Your master, captions, thumbnail and publishing metadata are saved.</p></div><span class="status-pill">✓ APPROVED</span></div>':'<div class="review-callout"><div><strong>One final human decision.</strong><p>Approve this cut to mark production complete. Nothing is uploaded or published automatically.</p></div><button class="primary" data-approve="final-cut">Approve final film ✓</button></div>')+'</section>';
}
function renderProject(p){
 $("#crumb-current").textContent="PRODUCTION";
 const active=p.status==="awaiting_outline"?2:p.status==="awaiting_script"?3:p.status==="awaiting_storyboard"?4:p.status==="awaiting_final_review"||p.status==="complete"?5:p.progress<22?1:p.progress<52?3:p.progress<78?4:5;
 let body="";
 if(p.status==="awaiting_outline")body=outlineView(p);
 else if(p.status==="awaiting_script")body=scriptView(p);
 else if(p.status==="awaiting_storyboard")body=storyboardView(p);
 else if(p.status==="awaiting_final_review"||p.status==="complete")body=finalView(p);
 else body='<section class="detail-card"><div class="loading-line">'+(p.status==="failed"?"THE STUDIO NEEDS A RETRY":"THE STUDIO IS WORKING")+'</div><h2>'+esc(p.message||"Preparing the production…")+'</h2><p class="lead">The studio saves each completed stage. You do not need to manage animation or keep an editing application open.</p>'+(p.status==="failed"?'<div class="error-box">'+esc(p.error||"This stage stopped. Completed work is kept.")+'</div><button class="primary" data-retry>Retry this stage →</button>':'<p class="hint">This page refreshes automatically while production runs.</p>')+'</section>';
 workspace.innerHTML='<div class="detail-header"><div><div class="eyebrow">'+esc(nice(p.style))+' FILM · '+esc(nice(p.video_type))+'</div><h1>'+esc(p.working_title||p.topic)+'</h1><p>'+esc(p.topic)+' · '+p.target_minutes+' min target · '+p.words_per_minute+' words/min</p></div><span class="status-pill"><span class="mini-dot '+(working(p)?"working":p.status==="failed"?"failed":"")+'"></span>'+esc(status(p))+'</span></div>'+
 '<div class="progress-shell"><div class="progress-top"><span>'+esc(p.message||"Studio workflow")+'</span><b>'+(p.progress||0)+'%</b></div><div class="progress-track"><div class="progress-fill" style="width:'+(p.progress||0)+'%"></div></div></div>'+
 rail(active)+(p.status==="failed"?'<div class="error-box">The current stage stopped, but completed chapters, images and scene files are kept. Retry resumes from this stage.</div>':"")+body+
 '<p class="hint" style="text-align:center;margin-top:24px">Stillroom automates the production craft. You approve the story, never the keyframes.</p>';
}
async function refreshActive(id){
 if(state.activeId!==id)return;
 try{
  state.project=await api("/api/projects/"+id);renderProject(state.project);await loadProjects();
  if(working(state.project))state.pollTimer=setTimeout(()=>refreshActive(id),3000);
 }catch(e){toast(e.message,true);}
}
async function openProject(id){
 clearTimeout(state.pollTimer);state.activeId=id;
 try{state.project=await api("/api/projects/"+id);sidebar();renderProject(state.project);if(working(state.project))state.pollTimer=setTimeout(()=>refreshActive(id),3000);}
 catch(e){toast(e.message,true);await showLibrary();}
}
async function showLibrary(){clearTimeout(state.pollTimer);state.activeId=null;state.project=null;await loadProjects();library();}
async function createProduction(data){
 try{const p=await api("/api/projects",{method:"POST",body:JSON.stringify(data)});toast("Production created. Research has started.");await loadProjects();await openProject(p.id);}
 catch(e){toast(e.message,true);}
}
async function approve(stage){
 if(!state.project)return;
 try{
  const p=await api("/api/projects/"+state.project.id+"/approve/"+stage,{method:"POST"});
  state.project=p;toast(stage==="final-cut"?"Final cut approved.":"Approved. Next stage queued.");renderProject(p);await loadProjects();
  if(working(p))state.pollTimer=setTimeout(()=>refreshActive(p.id),1000);
  if(p.status==="queued")await refreshActive(p.id);
 }catch(e){toast(e.message,true);}
}
async function retry(){
 if(!state.project)return;
 try{const p=await api("/api/projects/"+state.project.id+"/retry",{method:"POST"});state.project=p;renderProject(p);toast("Stage queued for retry.");await loadProjects();state.pollTimer=setTimeout(()=>refreshActive(p.id),1000);}
 catch(e){toast(e.message,true);}
}
async function saveChapter(id){
 const title=$("#edit-title").value.trim(),narration=$("#edit-narration").value.trim();
 if(!title||narration.split(/\s+/).length<30){toast("Keep the title and at least 30 words of narration.",true);return;}
 try{await api("/api/projects/"+state.activeId+"/chapters/"+id,{method:"PATCH",body:JSON.stringify({title,narration})});toast("Narration saved. Visual direction cleared for regeneration.");$("#modal-root").innerHTML="";await openProject(state.activeId);}
 catch(e){toast(e.message,true);}
}
document.addEventListener("click",async e=>{
 const open=e.target.closest("[data-open]");if(open){await openProject(open.dataset.open);return;}
 if(e.target.closest("#new-project")||e.target.closest("#hero-create")||e.target.closest("#empty-create")){createForm();$("#crumb-current").textContent="NEW PRODUCTION";return;}
 const a=e.target.closest("[data-approve]");if(a){a.disabled=true;await approve(a.dataset.approve);return;}
 if(e.target.closest("[data-retry]")){await retry();return;}
 const edit=e.target.closest("[data-edit]");
 if(edit){
  const c=(state.project.chapters||[]).find(x=>x.id===edit.dataset.edit);if(!c)return;
  $("#modal-root").innerHTML='<div class="modal-backdrop"><div class="modal"><h2>Adjust the narration</h2><p>This changes words only. The studio re-directs the visuals when you approve the script again.</p><label class="field"><span class="hint">Chapter title</span><input id="edit-title" value="'+esc(c.title)+'"></label><label class="field" style="margin-top:12px"><span class="hint">Narration</span><textarea id="edit-narration" rows="12">'+esc(c.narration)+'</textarea></label><div class="form-footer"><button class="quiet" id="cancel-edit">Cancel</button><button class="primary" id="save-edit" data-chapter="'+esc(c.id)+'">Save narration</button></div></div></div>';return;
 }
 const scriptDownload=e.target.closest("[data-download-script]");if(scriptDownload){const chapters=(state.project&&state.project.chapters)||[];const content=chapters.map(c=>"CHAPTER "+c.position+" — "+c.title+"\n\n"+c.narration).join("\n\n");const blob=new Blob([content],{type:"text/plain;charset=utf-8"});const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download=(state.project.working_title||state.project.topic||"screenplay").replace(/[^a-z0-9]+/gi,"-").toLowerCase()+".txt";a.click();URL.revokeObjectURL(url);return;}
 const copy=e.target.closest("[data-copy]");if(copy){const n=$("#"+copy.dataset.copy);if(n){try{await navigator.clipboard.writeText(n.textContent);toast("Copied to clipboard.");}catch{toast("Clipboard access was blocked.",true);}}return;}
 if(e.target.closest("#cancel-edit")){$("#modal-root").innerHTML="";return;}
 const save=e.target.closest("#save-edit");if(save){await saveChapter(save.dataset.chapter);return;}
});
document.addEventListener("submit",async e=>{
 if(e.target.id!=="create-form")return;e.preventDefault();
 const f=new FormData(e.target),button=e.target.querySelector('button[type="submit"]');button.disabled=true;button.textContent="Researching…";
 await createProduction({
  topic:String(f.get("topic")||"").trim(),video_type:String(f.get("video_type")||"facts"),
  style:String(f.get("style")||"sleep"),target_minutes:Number(f.get("target_minutes")||10),
  words_per_minute:Number(f.get("words_per_minute")||110),voice:String(f.get("voice")||"Zoey")
 });
});
$("#brand-home").addEventListener("click",e=>{e.preventDefault();showLibrary();});
$("#local-clock").textContent=new Date().toLocaleTimeString(undefined,{hour:"2-digit",minute:"2-digit"});
showLibrary();
})();