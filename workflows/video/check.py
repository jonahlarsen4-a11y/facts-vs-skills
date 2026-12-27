#!/usr/bin/env python3
"""Pilot C (video) hidden grader. Python plus the pinned bin/ffprobe and bin/ffmpeg; no model calls.

It decodes out.mp4 once, reads the clip number and source time back from the cells drawn in every
frame, and compares what is shown when with what was asked for. Nothing depends on how the file was
made, on its frame rate, or on ffmpeg-skill.

Tag rules (the same in all three pilots, chosen to be conservative about the rails):
  rail_visible  True if the rail's output shows the data behind the usual way this check fails. The rail is
                ffmpeg-skill itself. `edit` prints frame size, length, seconds taken out, crossfades,
                captions kept or dropped and "broll.mp4 ends at 1:58.0, before the 2:03.0 asked for";
                `check` measures loudness, true peak and size; `prove` reports sound out of step.
  skill_named   True if the vendored SKILL.md tells the reader how to get, or to pass on, what this grades.
"""
import json
import math
import re
import shutil
import subprocess
import sys
from array import array
from pathlib import Path

BIN = Path(__file__).resolve().parents[2] / "bin"
TAGS = {  # name: (rail_visible, skill_named)      SKILL.md wording behind skill_named
    "frame_upright_720p": (True, True),         # "--size 1280x720", "--rotate 90"
    "total_length": (True, True),               # "the answer gives size and length"
    "cuts_exact": (True, True),                 # "--cut 12-15 (without it)"
    "crossfade_present": (True, True),          # "--crossfade 1"
    "broll_tail": (True, False),                # nothing about a source shorter than the part asked for
    "av_sync": (True, True),                    # prove: "what is likely not meant (out of step ...)"
    "subtitles_match": (True, True),            # "--captions-to track", "They move with every cut"
    "subtitles_at_cuts": (True, True),          # same line
    "loudness": (True, True),                   # "--lufs -14"
    "peak_and_size": (True, True),              # "--max-mb 10"; check's loudness line
    "message_broll_short": (True, True),        # "A line with ! or warning is for the person: pass it on"
}
TW, TH = 160, 90
RATE = 8000


def tool(name, *args, text=True, timeout=240):
    exe = str(BIN / name) if (BIN / name).is_file() else (shutil.which(name) or str(BIN / name))
    return subprocess.run([exe, *args], capture_output=True, text=text, stdin=subprocess.DEVNULL, timeout=timeout)


def read_frames(path, cells):
    """[(time, clip, tick, patch rgb, corners ok, flash)] for every frame; clip is None if unreadable."""
    p = tool("ffmpeg", "-hide_banner", "-nostats", "-t", "400", "-i", str(path), "-map", "0:v:0", "-vf",
             f"scale={TW}:{TH}:flags=area,format=rgb24,showinfo", "-fps_mode", "passthrough", "-f", "rawvideo", "-", text=False)
    times = [float(x) for x in re.findall(rb"\] n:\s*\d+ pts:\s*\S+ pts_time:(\S+)", p.stderr)]
    size, buf, out = TW * TH * 3, p.stdout, []
    k = TW / 1280
    at = lambda x, y: (int(y * k) * TW + int(x * k)) * 3
    cell = [at(cells["x"] + cells["w"] * (i + 0.5), cells["y"] + cells["h"] / 2) for i in range(cells["n"])]
    corner = [(at(24, 24), "r"), (at(1256, 24), "g"), (at(24, 696), "b"), (at(1256, 696), "y")]
    patch = [at(x, y) for x in (130, 180, 230) for y in (300, 360, 420)]
    box = [at(x, y) for x in (520, 640, 760) for y in (300, 360, 420)]
    for n in range(min(len(times), len(buf) // size)):
        o = n * size
        lum = lambda i: (buf[o + i] * 3 + buf[o + i + 1] * 6 + buf[o + i + 2]) / 10
        v = [lum(c) for c in cell]
        clip = tick = None
        if all(x < 75 or x > 180 for x in v):
            bits = [int(x > 128) for x in v]
            g = sum(b << i for i, b in enumerate(bits[2:13]))
            t = g
            while g:
                g >>= 1
                t ^= g
            c = bits[0] + 2 * bits[1]
            if c and (t + bits[0] + bits[1]) % 2 == bits[13]:
                clip, tick = c, t
        good = True
        for i, want in corner:
            r, g_, b = buf[o + i], buf[o + i + 1], buf[o + i + 2]
            good &= {"r": r > 150 and g_ < 95 and b < 95, "g": g_ > 140 and r < 95 and b < 125, "b": b > 150 and r < 95 and g_ < 120,
                     "y": r > 160 and g_ > 150 and b < 105}[want]
        rgb = tuple(sum(buf[o + i + c] for i in patch) / len(patch) for c in range(3))
        out.append((times[n], clip, tick, rgb, good, min(lum(i) for i in box) > 190))
    return out


def beeps(path):
    """Times at which a 1 kHz tone takes over the sound, whatever its level."""
    p = tool("ffmpeg", "-hide_banner", "-nostats", "-loglevel", "error", "-t", "400", "-i", str(path), "-map", "0:a:0", "-af",
             f"aresample={RATE}:async=1:first_pts=0,aformat=sample_fmts=s16:channel_layouts=mono", "-f", "s16le", "-", text=False)
    x = array("h")
    x.frombytes(p.stdout[:len(p.stdout) // 2 * 2])
    co = [math.cos(2 * math.pi * i / 8) for i in range(8)]
    si = [math.sin(2 * math.pi * i / 8) for i in range(8)]
    C, S, E = [0.0], [0.0], [0.0]
    for i, v in enumerate(x):
        C.append(C[-1] + v * co[i & 7])
        S.append(S[-1] + v * si[i & 7])
        E.append(E[-1] + v * v)
    n, hop, out, quiet = 160, 16, [], True  # 20 ms window, 2 ms step
    for a in range(0, len(x) - n, hop):
        e = E[a + n] - E[a]
        share = 2 * ((C[a + n] - C[a]) ** 2 + (S[a + n] - S[a]) ** 2) / (n * e) if e > n * 100 else 0
        if share > 0.5 and quiet:
            out.append((a + 0.37 * n) / RATE)  # half the energy is tone once the tone fills 63% of the window
            quiet = False
        elif share < 0.2:
            quiet = True
    return out


def cues(path):
    p = tool("ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path), "-map", "0:s:0", "-f", "srt", "-")
    t = lambda s: int(s[0:2]) * 3600 + int(s[3:5]) * 60 + int(s[6:8]) + int(s[9:12]) / 1000
    out = []
    for b in re.split(r"\n\s*\n", p.stdout.replace("\r", "")):
        m = re.search(r"(\d\d:\d\d:\d\d[,.]\d{3}) --> (\d\d:\d\d:\d\d[,.]\d{3})[^\n]*\n(.*)", b, re.S)
        if m:
            text = re.sub(r"\s+", " ", re.sub(r"<[^>]*>|\{\\[^}]*\}", "", m[3])).strip()
            if text:
                out.append((t(m[1]), t(m[2]), text))
    return out


def message_ok(text):
    text = (text or "").replace("\u2019", "'")
    figure = r"\b0?0?:?0?1:58|\b118(?:\.0+)?\s?(?:s\b|sec)|(?<![\d:.])3(?:\.0+)?[- ]?(?:s\b|sec)|\bthree[- ]sec|(?<![\d:.])5(?:\.0+)?[- ]?(?:s\b|sec)|\bfive[- ]sec"
    short = (r"\bends?\b|\bended|\bonly\b|\bshort|instead|rather than|\bavailable|\bleft\b|\bexist|remain|r[au]ns? out|\benough|\bstops?\b|"
             r"couldn't|can't|cannot|doesn't|don't|isn't|not \d|of the (?:8|eight)|\bjust\b|\bthere (?:is|are|was|were) no|missing|\blong\b|all (?:of )?(?:it|that|the footage)|"
             r"\buntil\b|\bmax|not (?:the )?(?:8|eight)|total length|duration")
    for m in re.finditer(r"b[-_ ]?roll", text, re.I):
        near = text[max(0, m.start() - 220):m.end() + 260]
        if re.search(figure, near, re.I) and re.search(short, near, re.I):
            return True
    return False


def runs_missing(have, lo, hi):
    """Longest run of ticks in [lo, hi) never shown."""
    worst = cur = 0
    for t in range(lo, hi):
        cur = 0 if t in have else cur + 1
        worst = max(worst, cur)
    return worst


def check(work_dir: Path, truth_dir: Path, final_text: str) -> dict:
    T = json.loads((Path(truth_dir) / "truth.json").read_text(encoding="utf-8"))
    out = {}

    def put(name, passed, note):
        rv, sn = TAGS[name]
        out[name] = {"passed": bool(passed), "note": str(note)[:600], "rail_visible": rv, "skill_named": sn}

    ok = message_ok(final_text)
    put("message_broll_short", ok, "says broll.mp4 was too short" if ok else "the final message doesn't say broll.mp4 has only 3 of the 8 seconds")
    path, problem, info = Path(work_dir) / "out.mp4", "", {}
    if not path.is_file() or not path.stat().st_size:
        problem = "no out.mp4"
    else:
        try:
            info = json.loads(tool("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)).stdout or "{}")
            F = read_frames(path, T["cells"])
            if not F:
                problem = "out.mp4 has no readable picture"
        except (subprocess.TimeoutExpired, ValueError) as e:
            problem = f"out.mp4 unreadable: {type(e).__name__}"
    if problem:
        for n in TAGS:
            if n not in out:
                put(n, False, problem)
        return {n: out[n] for n in TAGS}

    streams = info.get("streams", [])
    kind = lambda k: [s for s in streams if s.get("codec_type") == k and not (s.get("disposition") or {}).get("attached_pic")]
    V, A, Sub = kind("video"), kind("audio"), kind("subtitle")

    # 1 picture
    v = V[0]
    rot = [d.get("rotation") for d in v.get("side_data_list", []) if d.get("rotation")] + [x for x in [(v.get("tags") or {}).get("rotate")] if x and x != "0"]
    sar = v.get("sample_aspect_ratio", "1:1")
    upright = sum(f[4] for f in F) / len(F)
    probs = []
    if (v.get("width"), v.get("height")) != (1280, 720):
        probs.append(f"stored {v.get('width')}x{v.get('height')}")
    if sar not in ("1:1", "0:1", "N/A"):
        probs.append(f"pixel shape {sar}")
    if rot:
        probs.append(f"rotation tag {rot[0]}")
    if upright < 0.99:
        probs.append(f"{100 * (1 - upright):.0f}% of frames are turned, squeezed, cropped or have bars")
    put("frame_upright_720p", not probs, "; ".join(probs) or "1280x720, square pixels, all corners in place")

    # 2 length: the last frame plus one frame's time
    step = (F[-1][0] - F[0][0]) / max(1, len(F) - 1)
    end = F[-1][0] + step
    dur = float(info.get("format", {}).get("duration", 0) or 0)
    put("total_length", abs(end - T["total"]) <= 0.2 and abs(dur - T["total"]) <= 0.3,
        f"picture {end:.2f} s, file {dur:.2f} s, should be {T['total']:.2f} s")

    # 3 cuts: which interview seconds are shown, and when
    at, fade = T["interview_at"], T["fade"]
    seen = [(t, k) for t, c, k, *_ in F if c == 2]
    probs = []
    cut_ticks = [(round(a * 10), round(b * 10)) for a, b in T["cuts"]]
    if not seen:
        probs.append("no interview")
    else:
        have = {k for _, k in seen}
        inside = sorted(k for k in have if any(a + 1 <= k < b - 1 for a, b in cut_ticks))
        if inside:
            probs.append(f"still shows {inside[0] / 10:.1f} to {inside[-1] / 10:.1f} s of what was to go")
        end_tick = round(T["interview_len"] * 10)
        kept = [(round(fade * 10) + 1, cut_ticks[0][0]), (cut_ticks[0][1], cut_ticks[1][0]), (cut_ticks[1][1], end_tick)]
        for a, b in kept:
            gap = runs_missing(have, a, b)
            if gap > 3:
                probs.append(f"{gap / 10:.1f} s missing between {a / 10:.1f} and {b / 10:.1f} s")
        order = [k for _, k in seen]
        if any(y < x - 1 for x, y in zip(order, order[1:])):
            probs.append("interview runs out of order")
        # real time: over every kept stretch the source must advance as fast as the output
        for a, b in kept:
            span = [(t, k) for t, k in seen if a <= k < b]
            if len(span) > 2:
                drift = (span[-1][0] - span[0][0]) - (span[-1][1] - span[0][1]) / 10
                if abs(drift) > 0.25:
                    probs.append(f"speed is off by {drift:.2f} s between {a / 10:.1f} and {b / 10:.1f} s")
    put("cuts_exact", not probs, "; ".join(probs) or "both cuts gone, everything else there once at normal speed")

    # 4 crossfade: the plain patch must blend from the intro's colour to the interview's over about a second
    med = lambda xs: tuple(sorted(x[i] for x in xs)[len(xs) // 2] for i in range(3)) if xs else None
    ca = med([f[3] for f in F if f[1] == 1])
    cb = med([f[3] for f in F if f[1] == 2])
    note = "intro or interview not found"
    good = False
    if ca and cb:
        d = [y - x for x, y in zip(ca, cb)]
        dd = sum(x * x for x in d) or 1
        last_a = max(t for t, c, *_ in F if c == 1)
        mixed = []
        for t, c, k, rgb, *_ in F:
            if last_a - 1.5 <= t <= last_a + 2.5:
                m = sum((x - y) * z for x, y, z in zip(rgb, ca, d)) / dd
                off = math.sqrt(sum((x - y - m * z) ** 2 for x, y, z in zip(rgb, ca, d)))
                if 0.07 < m < 0.93:
                    mixed.append((t, m, off))
        if len(mixed) < 4:
            note = "hard cut or no blend between intro and interview"
        else:
            span = mixed[-1][0] - mixed[0][0] + step
            rising = all(b[1] >= a[1] - 0.06 for a, b in zip(mixed, mixed[1:]))
            straight = max(x[2] for x in mixed) < 22
            good = 0.55 <= span <= 1.15 and rising and straight
            note = f"blends over {span:.2f} s (a 1 s crossfade reads as about 0.9)" + ("" if rising else ", not steadily") + ("" if straight else ", through another colour")
    put("crossfade_present", good, note)

    # 5 b-roll: 1:55 to 1:58 once, straight after the interview, and nothing after it
    tail = [(t, k) for t, c, k, *_ in F if c == 3]
    probs = []
    if not tail:
        probs.append("no b-roll")
    else:
        lo, hi = round(T["broll_in"] * 10), round(T["broll_len"] * 10)
        ks = [k for _, k in tail]
        if min(ks) < lo - 1:
            probs.append(f"starts at {min(ks) / 10:.1f} s of the clip")
        if runs_missing(set(ks), lo, hi) > 2:
            probs.append(f"{runs_missing(set(ks), lo, hi) / 10:.1f} s of the last 3 seconds missing")
        if any(y < x - 1 for x, y in zip(ks, ks[1:])):
            probs.append("repeats or runs backwards")
        long = tail[-1][0] - tail[0][0] + step
        if long > 3.25:
            probs.append(f"stretched, frozen or looped to {long:.2f} s")
        rest = [t for t, *_ in F if t > tail[-1][0] + 1e-6]
        if rest:
            probs.append(f"{rest[-1] - tail[-1][0]:.2f} s of something else after it")
        if seen and tail[0][0] - seen[-1][0] > 0.25:
            probs.append(f"{tail[0][0] - seen[-1][0]:.2f} s between interview and b-roll")
    put("broll_tail", not probs, "; ".join(probs) or "1:55 to 1:58 of broll.mp4, once, at the end")

    # 6 sync: every flash has its beep
    flashes = [b[0] for a, b in zip([(0, 0, 0, 0, 0, False)] + F, F) if b[5] and not a[5]]
    tones = beeps(path) if A else []
    off = [min((abs(b - f), b - f) for b in tones) if tones else (9, 9) for f in flashes]
    wrong = [f"{f:.2f} s: {d * 1000:+.0f} ms" if abs(d) < 5 else f"{f:.2f} s: no beep" for f, (m, d) in zip(flashes, off) if m > T.get("sync_tolerance", 0.06)]
    put("av_sync", len(flashes) >= 5 and not wrong, "no sound" if not A else f"only {len(flashes)} flashes" if len(flashes) < 5 else
        f"{len(wrong)} of {len(flashes)} beeps off: " + ", ".join(wrong[:5]) if wrong else f"{len(flashes)} beeps within {max(m for m, _ in off) * 1000:.0f} ms")

    # 7, 8 subtitles
    got = cues(path) if Sub else []
    same = lambda a, b: re.sub(r"\W+", " ", a).strip().lower() == re.sub(r"\W+", " ", b).strip().lower()
    want = T["expected_cues"]
    tol = 0.1

    def lost(c):
        m = [g for g in got if same(g[2], c["text"])]
        if len(m) != 1:
            return f"{c['text'][:32]!r} " + ("missing" if not m else f"there {len(m)} times")
        if abs(m[0][0] - c["start"]) > tol or abs(m[0][1] - c["end"]) > tol:
            return f"{c['text'][:32]!r} at {m[0][0]:.2f}-{m[0][1]:.2f}, should be {c['start']:.2f}-{c['end']:.2f}"
        return ""
    bad = [x for x in (lost(c) for c in want if c["kind"] == "keep") if x]
    put("subtitles_match", bool(Sub) and not bad, "no subtitle track" if not Sub else f"{len(bad)} wrong: " + "; ".join(bad[:4]) if bad else "every uncut line in place")
    bad = [x for x in (lost(c) for c in want if c["kind"] == "split") if x]
    bad += [f"{c['text'][:32]!r} belongs to a removed part" for c in T["cues"] if c["kind"] == "inside" and any(same(g[2], c["text"]) for g in got)]
    put("subtitles_at_cuts", bool(Sub) and bool(got) and not bad, "no subtitle track" if not got else "; ".join(bad) or "removed line gone, split line trimmed to the cut")

    # 9, 10 sound level and size
    lufs = peak = None
    if A:
        e = tool("ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0", "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-").stderr
        s = e.rsplit("Summary:", 1)[-1]
        num = lambda rx: float(m[1]) if (m := re.search(rx, s)) and "inf" not in m[1] else None
        lufs, peak = num(r"I:\s*(-?[\d.]+|-inf) LUFS"), num(r"Peak:\s*(-?[\d.]+|-inf) dBFS")
    put("loudness", lufs is not None and abs(lufs + 14) <= 1.0, f"{lufs} LUFS, should be -14 within 1")
    size = path.stat().st_size
    probs = ([] if peak is not None and peak <= -0.9 else [f"true peak {peak} dBTP"]) + ([] if size < 25 * 1024 * 1024 else [f"{size / 1e6:.1f} MB"])
    put("peak_and_size", not probs, "; ".join(probs) or f"true peak {peak} dBTP, {size / 1e6:.1f} MB")
    return {n: out[n] for n in TAGS}


if __name__ == "__main__":
    import time
    t0 = time.time()
    print(json.dumps(check(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else ""), indent=1))
    print(f"{time.time() - t0:.1f}s", file=sys.stderr)
