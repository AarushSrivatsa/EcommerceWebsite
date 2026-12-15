"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";

export function ThreeScenePreview({seed=1,prompt="Cinematic motion scene"}:{seed?:number;prompt?:string}) {
  const host=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    const root=host.current;
    if(!root) return;
    let renderer:THREE.WebGLRenderer|undefined;
    let frame=0;
    let disposed=false;
    try {
      const scene=new THREE.Scene();
      scene.background=new THREE.Color("#111a24");
      scene.fog=new THREE.FogExp2("#111a24",0.055);
      const camera=new THREE.PerspectiveCamera(48,1,0.1,100);
      camera.position.set(0,0,8);
      renderer=new THREE.WebGLRenderer({antialias:true,alpha:false,powerPreference:"low-power"});
      renderer.setPixelRatio(Math.min(window.devicePixelRatio,1.5));
      renderer.setSize(root.clientWidth,root.clientHeight);
      root.appendChild(renderer.domElement);
      scene.add(new THREE.AmbientLight(0xffffff,1.5));
      const light=new THREE.PointLight(0xa5e6d2,48,35);
      light.position.set(3,4,5);
      scene.add(light);
      const group=new THREE.Group();
      const geometry=seed%2?new THREE.TorusKnotGeometry(1.25,.035,160,12,2,3):new THREE.IcosahedronGeometry(1.3,2);
      const color=new THREE.Color().setHSL((seed%100)/100,.48,.62);
      const mesh=new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({color,metalness:.62,roughness:.3,wireframe:seed%3===0}));
      group.add(mesh);
      scene.add(group);
      const pointsGeometry=new THREE.BufferGeometry();
      const count=220;
      const positions=new Float32Array(count*3);
      let randomState=seed||1;
      const random=()=>{randomState=(randomState*1664525+1013904223)>>>0;return randomState/4294967296;};
      for(let i=0;i<count;i++){positions[i*3]=(random()-.5)*13;positions[i*3+1]=(random()-.5)*8;positions[i*3+2]=(random()-.5)*8;}
      pointsGeometry.setAttribute("position",new THREE.BufferAttribute(positions,3));
      const points=new THREE.Points(pointsGeometry,new THREE.PointsMaterial({color:"#bfeee0",size:.028,transparent:true,opacity:.7}));
      scene.add(points);
      const clock=new THREE.Clock();
      const animate=()=>{
        if(disposed||!renderer)return;
        frame=requestAnimationFrame(animate);
        const t=clock.getElapsedTime();
        group.rotation.set(t*.09,t*.16,t*.04);
        points.rotation.y=t*.012;
        camera.position.x=Math.sin(t*.12)*.38;
        camera.position.y=Math.cos(t*.1)*.2;
        camera.lookAt(0,0,0);
        renderer.render(scene,camera);
      };
      animate();
      const resize=new ResizeObserver(()=>{
        if(!renderer||!root.clientWidth||!root.clientHeight)return;
        camera.aspect=root.clientWidth/root.clientHeight;
        camera.updateProjectionMatrix();
        renderer.setSize(root.clientWidth,root.clientHeight);
      });
      resize.observe(root);
      return ()=>{
        disposed=true;cancelAnimationFrame(frame);resize.disconnect();
        geometry.dispose();mesh.material instanceof THREE.Material&&mesh.material.dispose();
        pointsGeometry.dispose();(points.material as THREE.Material).dispose();renderer?.dispose();renderer?.domElement.remove();
      };
    } catch(error){console.warn("Three.js preview could not initialize",error);}
    return ()=>{disposed=true;cancelAnimationFrame(frame);renderer?.dispose();renderer?.domElement.remove();};
  },[seed]);
  return <div className="three-preview-wrap">
    <div className="three-preview" ref={host}/>
    <div className="three-caption"><span>THREE.JS SCENE PREVIEW</span><p>{prompt}</p></div>
  </div>;
}
