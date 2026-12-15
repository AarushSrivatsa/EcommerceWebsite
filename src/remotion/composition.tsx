import React from "react";
import { AbsoluteFill, Audio, Composition, Img, Sequence, useCurrentFrame, useVideoConfig } from "remotion";
import { ThreeLayer } from "./three-layer";

export type RenderScene = {
  id:string; title:string; caption:string; visualPrompt:string; motionPrompt:string;
  imageUrl:string|null; audioUrl?:string|null; durationSeconds:number; seed:number; style:string;
};
export type VideoProps = { scenes:RenderScene[]; width:number; height:number; fps:number };

const SceneClip: React.FC<{scene:RenderScene}> = ({scene}) => {
  const frame=useCurrentFrame();
  const {fps}=useVideoConfig();
  const progress=frame/Math.max(1,Math.round(scene.durationSeconds*fps));
  const zoom=1.04+progress*0.085;
  const drift=(progress-0.5)*3.5;
  const mood=/dark|mysterious|horror/i.test(scene.visualPrompt)?"mysterious":/epic|war|storm|intense/i.test(scene.visualPrompt)?"dramatic":"calm";
  return <AbsoluteFill style={{background:"#101a23",overflow:"hidden"}}>
    {scene.imageUrl ? <Img src={scene.imageUrl} style={{width:"100%",height:"100%",objectFit:"cover",transform:"scale("+zoom+") translateX("+drift+"%)",filter:"saturate(0.92) contrast(1.04)"}}/> :
      <AbsoluteFill style={{background:"radial-gradient(ellipse at 50% 38%, #314c50 0%, #16232e 50%, #080b11 100%)"}}/>}
    <ThreeLayer seed={scene.seed} mood={mood}/>
    <AbsoluteFill style={{background:"linear-gradient(180deg,rgba(0,0,0,.08) 15%,rgba(0,0,0,.18) 55%,rgba(0,0,0,.82) 100%)"}}/>
    <div style={{position:"absolute",left:72,right:72,bottom:78,color:"white",fontFamily:"Arial,sans-serif"}}>
      <div style={{fontSize:20,letterSpacing:5,textTransform:"uppercase",opacity:.78,marginBottom:18}}>{scene.title}</div>
      <div style={{fontSize:Math.min(34,Math.max(24,scene.caption.length>180?25:32)),lineHeight:1.38,fontWeight:500,maxWidth:"88%",textShadow:"0 2px 22px rgba(0,0,0,.55)"}}>{scene.caption}</div>
      <div style={{width:100,height:3,background:"#a5e6d2",marginTop:24,opacity:.9}}/>
    </div>
    {scene.audioUrl&&<Audio src={scene.audioUrl}/>}
  </AbsoluteFill>;
};

export const MainVideo: React.FC<VideoProps> = ({scenes}) => {
  const {fps}=useVideoConfig();
  let from=0;
  return <AbsoluteFill style={{background:"#080b11"}}>
    {scenes.map((scene)=>{
      const duration=Math.max(1,Math.round(scene.durationSeconds*fps));
      const current=from; from+=duration;
      return <Sequence key={scene.id} from={current} durationInFrames={duration}>
        <SceneClip scene={scene}/>
      </Sequence>;
    })}
  </AbsoluteFill>;
};

export const VideoRoot: React.FC = () => <Composition
  id="StillroomVideo"
  component={MainVideo}
  width={1280}
  height={720}
  fps={24}
  durationInFrames={240}
  defaultProps={{scenes:[],width:1280,height:720,fps:24}}
  calculateMetadata={({props}) => ({
    durationInFrames: Math.max(24, props.scenes.reduce((sum,scene)=>sum+Math.max(1,Math.round(scene.durationSeconds*(props.fps||24))),0)),
    width: props.width || 1280, height: props.height || 720, fps: props.fps || 24,
  })}
/>;
