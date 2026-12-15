import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import * as THREE from "three";
import { continueRender, delayRender, useCurrentFrame, useVideoConfig } from "remotion";

export function ThreeLayer({ seed, mood }: { seed:number; mood:string }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const rendererRef = useRef<THREE.WebGLRenderer|null>(null);
  const sceneRef = useRef<THREE.Scene|null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera|null>(null);
  const groupRef = useRef<THREE.Group|null>(null);
  const [handle] = useState(() => delayRender("Initialize Three.js scene"));
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();

  useEffect(() => {
    let settled = false;
    try {
      const canvas = canvasRef.current;
      if (!canvas) throw new Error("Three.js canvas was not mounted.");
      const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: "low-power" });
      renderer.setPixelRatio(1);
      renderer.setSize(width, height, false);
      renderer.setClearColor(0x000000, 0);
      const scene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 200);
      camera.position.set(0, 0, 9);
      scene.add(new THREE.AmbientLight(0xffffff, 1.5));
      const key = new THREE.PointLight(mood === "dramatic" ? 0xffaa70 : 0x8ddbc4, 28, 40);
      key.position.set(3, 4, 6); scene.add(key);
      const group = new THREE.Group();
      const hue = ((seed % 255) / 255);
      const color = new THREE.Color().setHSL(hue, 0.58, 0.68);
      const geometry = seed % 2 ? new THREE.TorusKnotGeometry(1.15, 0.025, 180, 12, 2, 3) : new THREE.IcosahedronGeometry(1.25, 2);
      const material = new THREE.MeshStandardMaterial({ color, metalness: 0.68, roughness: 0.28, wireframe: seed % 3 === 0 });
      group.add(new THREE.Mesh(geometry, material));
      const particles = new THREE.BufferGeometry();
      const count = 170;
      const positions = new Float32Array(count * 3);
      let state = seed || 1;
      const random = () => { state = (state * 1664525 + 1013904223) >>> 0; return state / 4294967296; };
      for (let i=0;i<count;i++) {
        positions[i*3] = (random()-0.5)*13;
        positions[i*3+1] = (random()-0.5)*8;
        positions[i*3+2] = (random()-0.5)*5;
      }
      particles.setAttribute("position", new THREE.BufferAttribute(positions,3));
      const points = new THREE.Points(particles,new THREE.PointsMaterial({color:0xbdebdc,size:0.025,transparent:true,opacity:0.72}));
      scene.add(group,points);
      rendererRef.current=renderer; sceneRef.current=scene; cameraRef.current=camera; groupRef.current=group;
      const t=frame/Math.max(1,fps);
      group.rotation.set(t*.11,t*.18,t*.05);
      camera.lookAt(0,0,0);
      renderer.render(scene,camera);
      settled = true; continueRender(handle);
    } catch (error) {
      console.warn("Three.js render layer unavailable:",error);
    } finally {
      if (!settled) continueRender(handle);
    }
    return () => {
      rendererRef.current?.dispose();
      rendererRef.current=null; sceneRef.current=null; cameraRef.current=null; groupRef.current=null;
    };
  }, [handle, height, mood, seed, width]);

  useLayoutEffect(() => {
    const renderer=rendererRef.current, scene=sceneRef.current, camera=cameraRef.current, group=groupRef.current;
    if (!renderer || !scene || !camera || !group) return;
    const t=frame/Math.max(1,fps);
    group.rotation.set(t*0.11,t*0.18,t*0.05);
    camera.position.x=Math.sin(t*0.12)*0.45;
    camera.position.y=Math.cos(t*0.1)*0.2;
    camera.lookAt(0,0,0);
    renderer.render(scene,camera);
  },[frame,fps]);

  return <canvas ref={canvasRef} width={width} height={height} style={{position:"absolute",inset:0,width:"100%",height:"100%",pointerEvents:"none"}} />;
}
