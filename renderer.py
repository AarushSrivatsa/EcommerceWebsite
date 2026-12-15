from pathlib import Path
import subprocess
import textwrap
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter
from config import RENDER_WIDTH, RENDER_HEIGHT, RENDER_FPS

def _font(size, bold=False):
    paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    for path in paths:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            pass
    return ImageFont.load_default()

def make_scene_canvas(image_path: Path | None, output: Path, chapter_title: str, line: str, style: str, beat: int):
    w, h = RENDER_WIDTH, RENDER_HEIGHT
    if image_path and image_path.exists():
        with Image.open(image_path) as source:
            source = source.convert("RGB")
            source.thumbnail((w * 2, h * 2))
            image = Image.new("RGB", (w, h), (10, 14, 24))
            ratio = max(w / source.width, h / source.height)
            resized = source.resize((int(source.width * ratio), int(source.height * ratio)), Image.Resampling.LANCZOS)
            x = (resized.width - w) // 2
            y = (resized.height - h) // 2
            image.paste(resized.crop((x, y, x + w, y + h)), (0, 0))
        image = ImageEnhance.Brightness(image).enhance(0.66 if style != "sleep" else 0.36)
    else:
        image = Image.new("RGB", (w, h), (13, 21, 37))
        draw = ImageDraw.Draw(image, "RGBA")
        for radius in range(470, 40, -30):
            alpha = max(2, 18 - radius // 40)
            draw.ellipse((w * .57-radius, h * .43-radius, w*.57+radius, h*.43+radius), fill=(105, 132, 190, alpha))
        for k in range(16):
            x = (k * 191 + beat * 61) % w
            y = (k * 107 + 90) % h
            draw.ellipse((x, y, x+3, y+3), fill=(190, 205, 229, 100))
    overlay = Image.new("RGBA", (w, h), (0,0,0,0))
    draw = ImageDraw.Draw(overlay)
    # Soft lower vignette preserves the subject while making understated labels legible.
    for i in range(230):
        y = h - 230 + i
        alpha = int(175 * (i / 230) ** 1.6)
        draw.line((0, y, w, y), fill=(4, 7, 13, alpha))
    image = Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")
    if style != "sleep":
        draw = ImageDraw.Draw(image, "RGBA")
        draw.rounded_rectangle((62, h-145, 82, h-125), radius=8, fill=(211, 185, 137, 255))
        title = chapter_title[:90]
        draw.text((102, h-157), title, font=_font(30, True), fill=(248, 246, 240))
        short = " ".join(line.split())
        short = textwrap.shorten(short, width=100, placeholder="…")
        draw.text((102, h-105), short, font=_font(19), fill=(219, 224, 235, 235))
        draw.text((w-90, h-54), f"{beat:02}", font=_font(17, True), fill=(225, 225, 225, 160))
    else:
        # The sleep look is intentionally almost motionless and contains no startling text.
        draw = ImageDraw.Draw(image, "RGBA")
        draw.rectangle((0, h-5, w, h), fill=(202, 190, 163, 110))
    image.save(output, "JPEG", quality=88, optimize=True)

def render_scene(canvas: Path, audio: Path, output: Path):
    probe = subprocess.run(
        ["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(audio)],
        capture_output=True, text=True, check=True,
    )
    duration = max(1.0, float(probe.stdout.strip()))
    vf = (
        f"scale={RENDER_WIDTH}:{RENDER_HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={RENDER_WIDTH}:{RENDER_HEIGHT},"
        f"zoompan=z='min(zoom+0.00018,1.045)':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d=1:s={RENDER_WIDTH}x{RENDER_HEIGHT}:fps={RENDER_FPS},format=yuv420p"
    )
    command = [
        "ffmpeg","-y","-hide_banner","-loglevel","error",
        "-loop","1","-framerate",str(RENDER_FPS),"-i",str(canvas),
        "-i",str(audio),"-vf",vf,"-t",f"{duration:.3f}",
        "-c:v","libx264","-preset","ultrafast","-tune","stillimage",
        "-crf","28","-threads","1","-filter_threads","1",
        "-c:a","aac","-b:a","96k","-shortest","-movflags","+faststart",str(output),
    ]
    subprocess.run(command, check=True, timeout=max(180, duration * 10))
    return duration

def concat_scenes(files: list[Path], output: Path):
    manifest = output.with_suffix(".concat.txt")
    manifest.write_text("".join("file '" + f.resolve().as_posix().replace("'","'\\''") + "'\n" for f in files), encoding="utf-8")
    try:
        subprocess.run(
            ["ffmpeg","-y","-hide_banner","-loglevel","error","-f","concat","-safe","0","-i",str(manifest),"-c","copy","-movflags","+faststart",str(output)],
            check=True, timeout=7200,
        )
    finally:
        manifest.unlink(missing_ok=True)

def mix_ambience(video: Path, ambient: Path, output: Path):
    subprocess.run([
        "ffmpeg","-y","-hide_banner","-loglevel","error","-i",str(video),
        "-stream_loop","-1","-i",str(ambient),
        "-filter_complex","[0:a]volume=1.0[voice];[1:a]volume=0.035[bed];[voice][bed]amix=inputs=2:duration=first:dropout_transition=4,alimiter=limit=0.90[a]",
        "-map","0:v:0","-map","[a]","-c:v","copy","-c:a","aac","-b:a","112k",
        "-shortest","-movflags","+faststart",str(output),
    ], check=True, timeout=7200)

def make_thumbnail(title: str, output: Path, style: str):
    w, h = 1280, 720
    image = Image.new("RGB", (w, h), (9, 17, 31))
    draw = ImageDraw.Draw(image, "RGBA")
    for y in range(h):
        t = y / h
        draw.line((0,y,w,y), fill=(int(12+24*t), int(22+20*t), int(42+35*t),255))
    draw.ellipse((870, 80, 1220, 430), fill=(185, 167, 126, 32))
    draw.ellipse((940, 145, 1150, 355), fill=(185, 167, 126, 25))
    draw.rounded_rectangle((76, 85, 94, 103), radius=7, fill=(205, 177, 129, 255))
    draw.text((122, 80), "A QUIET FILM", font=_font(19, True), fill=(206, 197, 178))
    words = textwrap.wrap(title.strip()[:100], width=25)
    if len(words) > 3:
        words = words[:3]
        words[-1] = textwrap.shorten(words[-1], width=23, placeholder="…")
    y = 230 if len(words) <= 2 else 190
    for line in words:
        draw.text((76,y), line, font=_font(62, True), fill=(247,245,239), stroke_width=1, stroke_fill=(0,0,0,90))
        y += 82
    draw.text((80, 610), style.replace("_"," ").upper(), font=_font(17, True), fill=(180,190,208))
    image.save(output, "JPEG", quality=92, optimize=True)
