import { NextResponse } from "next/server";
import { getLocalAsset } from "@/lib/storage";

export const runtime = "nodejs";
export async function GET(_request:Request,context:{params:Promise<{bucket:string;path:string[]}>}) {
  try {
    const {bucket,path}=await context.params;
    if(!["images","videos","audios"].includes(bucket)) return new NextResponse("Not found",{status:404});
    const data=await getLocalAsset(bucket,path.join("/"));
    const ext=path[path.length-1]?.split(".").pop()?.toLowerCase();
    const type=ext==="mp4"?"video/mp4":ext==="wav"?"audio/wav":ext==="srt"?"application/x-subrip":ext==="png"?"image/png":ext==="webp"?"image/webp":"image/jpeg";
    return new NextResponse(new Uint8Array(data),{headers:{"Content-Type":type,"Cache-Control":"private, max-age=3600"}});
  } catch {
    return new NextResponse("Not found",{status:404});
  }
}
