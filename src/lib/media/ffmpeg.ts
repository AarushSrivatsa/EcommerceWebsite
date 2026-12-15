import { spawn } from "node:child_process";

export function runBinary(command: string, args: string[], timeoutMs = 60 * 60 * 1000) {
  return new Promise<void>((resolve, reject) => {
    const child = spawn(command, args, { stdio: ["ignore", "ignore", "pipe"], windowsHide: true });
    let stderr = "";
    const timer = setTimeout(() => {
      child.kill("SIGKILL");
      reject(new Error(command + " timed out after " + Math.round(timeoutMs / 60000) + " minutes."));
    }, timeoutMs);
    child.stderr.on("data", (chunk: Buffer) => { stderr = (stderr + chunk.toString()).slice(-6000); });
    child.on("error", (error) => { clearTimeout(timer); reject(error); });
    child.on("close", (code) => {
      clearTimeout(timer);
      if (code === 0) resolve();
      else reject(new Error(command + " exited with code " + code + ": " + stderr));
    });
  });
}
