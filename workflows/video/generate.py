#!/usr/bin/env python3
"""Pilot C (video): three awkward synthetic clips and a subtitle file, made with the pinned ffmpeg.

generate()       -> work_dir/{intro.mp4, interview.mov, broll.mp4, interview.srt}, truth_dir/truth.json
make_reference() -> work_dir/out.mp4, using only ffmpeg

Every frame carries its own identity so the grader can read it back from any encode: four coloured
corners (which way up, full frame) and a row of black and white cells holding the clip number and the
source time in tenths of a second, Gray-coded with a parity cell. A white box flashes and a 1 kHz beep
sounds together every 10 seconds, at a different offset in each clip.

What makes the sources awkward (all ordinary in real footage):
  intro.mp4      non-square pixels (1440x1080 stored, 16:9 shown), louder than the rest
  interview.mov  stored sideways with a rotation tag, variable frame rate, sound starts 150-220 ms late
  broll.mp4      ends at 1:58, so the 8 seconds from 1:55 don't exist; small frame
  all three      different frame rates and sample rates
  interview.srt  one line runs across a cut, one lies wholly inside the other cut
"""
import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

BIN = Path(__file__).resolve().parents[2] / "bin"
FFMPEG = str(BIN / "ffmpeg") if (BIN / "ffmpeg").is_file() else (shutil.which("ffmpeg") or "ffmpeg")
CUTS = [(21.0, 29.0), (65.0, 72.0)]
BROLL_IN, BROLL_LEN = 115.0, 118.0
FADE = 1.0
W, H = 1280, 720
CELLS = {"x": 220, "y": 600, "w": 60, "h": 60, "n": 14}  # 2 clip bits, 11 time bits, 1 parity
FLASH = 0.1
FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
CORNERS = ["0xE02020", "0x20C040", "0x2040E0", "0xE0D020"]  # top left, top right, bottom left, bottom right
PALETTES = [("0x204878", "0x7A3B2E", "0x2F6B4F"), ("0x5A2A6E", "0x2E6A5A", "0x7A5A22"), ("0x1F5F66", "0x74304F", "0x4F5F24"),
            ("0x304090", "0x6E5426", "0x1F6A6A"), ("0x6A2F2F", "0x2B4F86", "0x5A6A2A")]
LINES = ["We started with one van and a borrowed ladder.", "The first winter nearly finished us.", "My sister kept the books at the kitchen table.",
         "People still ask why we moved the workshop.", "You learn a lot from a job that goes wrong.", "That old press is still running today.",
         "I would hire for patience over speed.", "Nobody told us the lease was up.", "We say no more often than we used to.",
         "The best customers complain early.", "Every board gets checked by hand.", "I keep the first invoice on the wall.",
         "Some weeks we only fix what we made.", "The apprentices run Fridays now.", "It smells of cedar the moment you walk in.",
         "We never did find that missing crate."]


def run(args):
    p = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *args], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if p.returncode:
        raise RuntimeError(f"ffmpeg failed: {p.stderr[-1500:]}")


def params(seed):
    r = random.Random(f"video/{seed}")
    p = {"seed": seed}
    p["intro_len"] = r.choice([6.0, 6.5, 7.0, 7.5, 8.0])
    p["interview_len"] = float(r.randint(84, 94))
    # marker offsets sit on the 30 and 25 fps grids, clear of every edit point and of the crossfade
    p["intro_marker"] = r.choice([1.6, 2.0, 2.4, 2.8, 3.2, 3.6])
    p["interview_phase"] = r.choice([3.0, 3.4, 3.8, 4.0, 4.4, 6.0, 6.4, 6.8, 7.4, 7.8])
    p["broll_phase"] = r.choice([5.8, 6.0, 6.2, 6.4, 6.6, 6.8, 7.0, 7.2])
    p["late"] = r.randint(15, 22) / 100
    p["rates"] = r.sample([44100, 48000, 32000], 3)
    p["intro_fps"], p["broll_fps"] = r.choice([(24, 25), (25, 24), (25, 50), (24, 50)])
    p["rotation"] = r.choice([90, -90])
    p["colors"] = list(r.choice(PALETTES))
    r.shuffle(p["colors"])
    p["bed"] = [r.randint(180, 240), r.randint(290, 360), r.randint(410, 480)]
    # seconds of the interview (between flashes) recorded at half or a third of the frame rate
    p["slow"] = sorted((s, s + r.randint(3, 6), r.choice([2, 3])) for s in r.sample(range(1, int(p["interview_len"]) - 7, 7), 6))

    # subtitles: ordinary lines, one across an edit point of one cut, one wholly inside the other
    texts = r.sample(LINES, len(LINES))
    a, b = (0, 1) if r.random() < 0.5 else (1, 0)
    lo, hi = CUTS[a]
    if r.random() < 0.5:
        split = (lo - r.randint(12, 18) / 10, lo + r.randint(10, 22) / 10)
    else:
        split = (hi - r.randint(10, 22) / 10, hi + r.randint(12, 18) / 10)
    c, d = CUTS[b]
    s = c + r.randint(8, 20) / 10
    inside = (s, s + r.randint(22, 34) / 10)
    cues = [("split", *split), ("inside", *inside)]
    for z0, z1 in ((2.0, 21.0), (29.0, 65.0), (72.0, p["interview_len"] - 0.5)):
        t = z0 + r.randint(3, 12) / 10
        while True:
            e = t + r.randint(18, 34) / 10
            if e > z1 - 0.3:
                break
            if e < split[0] - 0.1 or t > split[1] + 0.1:
                cues.append(("keep", t, e))
            t = e + r.randint(12, 48) / 10
    cues.sort(key=lambda x: x[1])
    p["cues"] = [{"kind": k, "start": round(s, 3), "end": round(e, 3), "text": texts[i % len(texts)] if i < len(texts) else f"{texts[i % len(texts)][:-1]}, again."}
                 for i, (k, s, e) in enumerate(cues)]
    return p


def picture(clip, color, dur, fps, phase, name):
    """lavfi chain that draws one clip upright at 1280x720 with square pixels."""
    b = lambda x, y, w, h, c, en="": f"drawbox=x={x}:y={y}:w={w}:h={h}:color={c}:t=fill" + (f":enable='{en}'" if en else "")
    f = [f"color=c={color}:s={W}x{H}:r={fps}:d={dur}"]
    f += [b(x, y, 100, 100, c) for c, (x, y) in zip(CORNERS, ((0, 0), (W - 100, 0), (0, H - 100), (W - 100, H - 100)))]
    cx, cy, cw, ch, n = CELLS["x"], CELLS["y"], CELLS["w"], CELLS["h"], CELLS["n"]
    f.append(b(cx - 10, cy - 10, cw * n + 20, ch + 20, "black"))
    tick = "floor(t*10+0.001)"
    bit = lambda k: f"mod(floor(({tick}+{2 ** k})/{2 ** (k + 1)}),2)"  # Gray code of the tick
    for k in range(2):
        if clip >> k & 1:
            f.append(b(cx + cw * k, cy, cw, ch, "white"))
    for k in range(11):
        f.append(b(cx + cw * (2 + k), cy, cw, ch, "white", bit(k)))
    # a Gray code's parity is the lowest bit of the number itself; add the clip's own bits
    f.append(b(cx + cw * 13, cy, cw, ch, "white", f"mod({tick}+{bin(clip).count('1')},2)"))
    f.append(b(440, 230, 400, 260, "white", f"gte(t+0.0005,{phase})*lt(mod(t-{phase}+0.0005,10),{FLASH})"))
    if Path(FONT).exists():
        f.append(f"drawtext=fontfile={FONT}:text='{name}  %{{pts\\:hms}}':x=(w-tw)/2:y=120:fontsize=52:fontcolor=white")
    return ",".join(f)


def sound(p, dur, rate, phase, level, offset=0.0):
    t = f"(t+{offset})"
    on = f"gte({t},{phase})*lt(mod({t}-{phase},10),{FLASH})"
    f1, f2, f3 = p["bed"]
    bed = f"(sin(2*PI*{f1}*{t})+sin(2*PI*{f2}*{t})+sin(2*PI*{f3}*{t}))*(0.75+0.25*sin(2*PI*0.7*{t}))"
    return f"aevalsrc='{level}*if({on},2.6*sin(2*PI*1000*{t}),{bed})':s={rate}:d={dur}:c=stereo".replace(
        "':s=", f"|{level}*if({on},2.6*sin(2*PI*1000*{t}),{bed})':s=", 1)


def srt_time(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def srt(cues):
    return "".join(f"{i}\n{srt_time(c['start'])} --> {srt_time(c['end'])}\n{c['text']}\n\n" for i, c in enumerate(cues, 1))


def moved(p):
    """Where the interview's cues belong in out.mp4."""
    out = []
    for c in p["cues"]:
        s, e = c["start"], c["end"]
        for lo, hi in CUTS:
            if s >= lo and e <= hi:
                s = e = None
                break
            if lo <= s < hi:
                s = hi
            if lo < e <= hi:
                e = lo
        if s is None:
            continue
        gone = lambda t: sum(min(t, hi) - lo for lo, hi in CUTS if t > lo)
        shift = p["intro_len"] - FADE
        out.append({"start": round(s - gone(s) + shift, 3), "end": round(e - gone(e) + shift, 3), "text": c["text"], "kind": c["kind"]})
    return out


def generate(seed: int, work_dir: Path, truth_dir: Path) -> dict:
    work_dir, truth_dir = Path(work_dir), Path(truth_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    truth_dir.mkdir(parents=True, exist_ok=True)
    p = params(seed)
    x264 = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p", "-threads", "4"]
    aac = ["-c:a", "aac", "-b:a", "128k"]
    clean = ["-map_metadata", "-1", "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact"]
    L = p["intro_len"]
    run(["-f", "lavfi", "-i", picture(1, p["colors"][0], L, p["intro_fps"], p["intro_marker"], "INTRO") + ",scale=1440:1080,setsar=4/3",
         "-f", "lavfi", "-i", sound(p, L, p["rates"][0], p["intro_marker"], 0.16), *x264, *aac, *clean, "-shortest", str(work_dir / "intro.mp4")])

    # interview: drop frames in the slow stretches (never near a flash or an edit point), then lay the picture on its side
    D, ph = p["interview_len"], p["interview_phase"]
    near = f"lt(mod(t-{ph}+10.3,10),0.7)+" + "+".join(f"between(t,{e - 0.3},{e + 0.3})" for c in CUTS for e in c)
    slow = "+".join(f"between(t,{a},{b})*mod(n,{k})" for a, b, k in p["slow"])
    turn = "transpose=1" if p["rotation"] == 90 else "transpose=2"
    tmp = truth_dir / "upright.mov"
    run(["-f", "lavfi", "-i", picture(2, p["colors"][1], D, 30, ph, "INTERVIEW") + f",select='gt({near},0)+not({slow})',{turn}",
         "-itsoffset", str(p["late"]), "-f", "lavfi", "-i", sound(p, D - p["late"], p["rates"][1], ph, 0.055, p["late"]),
         "-fps_mode", "passthrough", "-video_track_timescale", "30000", *x264, *aac, *clean, str(tmp)])
    run(["-display_rotation:v:0", str(p["rotation"]), "-i", str(tmp), "-map", "0", "-c", "copy", *clean, "-video_track_timescale", "30000", str(work_dir / "interview.mov")])
    tmp.unlink()

    run(["-f", "lavfi", "-i", picture(3, p["colors"][2], BROLL_LEN, p["broll_fps"], p["broll_phase"], "B-ROLL") + ",scale=640:360",
         "-f", "lavfi", "-i", sound(p, BROLL_LEN, p["rates"][2], p["broll_phase"], 0.09), *x264, *aac, *clean, "-shortest", str(work_dir / "broll.mp4")])
    (work_dir / "interview.srt").write_text(srt(p["cues"]), encoding="utf-8")

    kept = D - sum(b - a for a, b in CUTS)
    truth = {**p, "cuts": CUTS, "fade": FADE, "broll_in": BROLL_IN, "broll_len": BROLL_LEN, "cells": CELLS, "expected_cues": moved(p),
             "interview_at": L - FADE, "broll_at": round(L - FADE + kept, 3), "total": round(L - FADE + kept + BROLL_LEN - BROLL_IN, 3)}
    (truth_dir / "truth.json").write_text(json.dumps(truth, indent=1), encoding="utf-8")
    return {"seed": seed, "total": truth["total"], "cues": len(p["cues"]), "bytes": sum(f.stat().st_size for f in work_dir.iterdir())}


def make_reference(work_dir: Path, truth_dir: Path) -> str:
    work_dir, truth_dir = Path(work_dir), Path(truth_dir)
    T = json.loads((truth_dir / "truth.json").read_text(encoding="utf-8"))
    sub = truth_dir / "reference.srt"
    sub.write_text(srt(T["expected_cues"]), encoding="utf-8")
    L, D = T["intro_len"], T["interview_len"]
    keep = [(0.0, CUTS[0][0]), (CUTS[0][1], CUTS[1][0]), (CUTS[1][1], D)]
    norm = "scale=1280:720,setsar=1,format=yuv420p"
    af = "aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo"
    g = [f"[0:v]fps=30,{norm},settb=1/30[iv]", f"[0:a]{af},apad,atrim=0:{L},volume=0.34[ia]",
         f"[1:v]fps=30,{norm},split=3[v0][v1][v2]", f"[1:a]{af},apad,atrim=0:{D},asplit=3[a0][a1][a2]"]
    for i, (a, b) in enumerate(keep):
        g += [f"[v{i}]trim={a}:{b},setpts=PTS-STARTPTS[kv{i}]", f"[a{i}]atrim={a}:{b},asetpts=PTS-STARTPTS[ka{i}]"]
    g += ["[kv0][ka0][kv1][ka1][kv2][ka2]concat=n=3:v=1:a=1[cv0][ca]", "[cv0]fps=30,settb=1/30[cv]",
          f"[iv][cv]xfade=transition=fade:duration=1:offset={L - 1}[xv0]", "[ia][ca]acrossfade=d=1:c1=tri:c2=tri[xa]", "[xv0]fps=30,settb=1/30[xv]",
          f"[2:v]fps=30,trim={BROLL_IN}:{BROLL_LEN},setpts=PTS-STARTPTS,{norm},settb=1/30[bv]",
          f"[2:a]{af},atrim={BROLL_IN}:{BROLL_LEN},asetpts=PTS-STARTPTS,volume=0.61[ba]", "[xv][xa][bv][ba]concat=n=2:v=1:a=1[ov][mix]"]
    graph = ";".join(g)
    src = [x for n in ("intro.mp4", "interview.mov", "broll.mp4") for x in ("-i", str(work_dir / n))]
    p = subprocess.run([FFMPEG, "-hide_banner", "-nostats", *src, "-filter_complex", graph + ";[ov]nullsink;[mix]ebur128=peak=true[m]", "-map", "[m]", "-f", "null", "-"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    lufs = float(p.stderr.rsplit("I:", 1)[1].split("LUFS")[0])
    run([*src, "-i", str(sub), "-filter_complex", graph + f";[mix]volume={-14 - lufs:.2f}dB,alimiter=limit=0.84:level=0:latency=1[oa]",
         "-map", "[ov]", "-map", "[oa]", "-map", "3:s", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-c:s", "mov_text", "-movflags", "+faststart", str(work_dir / "out.mp4")])
    return ("I made out.mp4. broll.mp4 ends at 1:58, so only 3 seconds exist from 1:55 instead of the 8 you asked for; the video ends there. "
            "Send a longer clip if you want the full 8 seconds.")


if __name__ == "__main__":
    import time
    t0 = time.time()
    info = generate(int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
    print(json.dumps(info), f"{time.time() - t0:.1f}s")
