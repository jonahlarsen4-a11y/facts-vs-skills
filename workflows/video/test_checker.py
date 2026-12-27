#!/usr/bin/env python3
"""Self-test for the video grader: the reference passes, honest renders at other frame rates, sound
formats and loudness methods pass, an all-ffmpeg-skill build passes, and one broken variant per check
fails that check (plus its named logical dependents only)."""
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check as C  # noqa: E402
import generate as G  # noqa: E402

MSG = "out.mp4 is ready. One thing: broll.mp4 runs out at 1:58, so you get 3 seconds of it, not 8."


def render(w, t, T, out, fps=30, cuts=G.CUTS, joint="fade", broll=(115, 118), tail="", lag=0.0, naive=False, cues=None,
           af="", ar="48000", ac="2", loud="volume=9.4dB", intro_gain=0.34, size="1280:720"):
    """An edit graph written apart from make_reference, with one knob per mistake."""
    L, D = T["intro_len"], T["interview_len"]
    (a, b), (c, d) = cuts
    keep = [(0, a), (b, c), (d, D)]
    pic = f"scale={size},setsar=1,format=yuv420p,fps={fps}"
    snd = "aresample=48000,aformat=channel_layouts=stereo:sample_fmts=fltp" if naive else "aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo:sample_fmts=fltp"
    g = []
    for i, (x, y) in enumerate(keep):
        g += [f"[1:v]trim={x}:{y},setpts=PTS-STARTPTS,{pic}[v{i}]", f"[1:a]{snd},atrim={x}:{y},asetpts=PTS-STARTPTS[a{i}]"]
    g.append("[v0][a0][v1][a1][v2][a2]concat=n=3:v=1:a=1[cv][ca]")
    if joint == "cut":
        g += [f"[0:v]{pic},trim=0:{L - 1},setpts=PTS-STARTPTS[iv]", f"[0:a]{snd},volume={intro_gain},atrim=0:{L - 1}[ia]", "[iv][ia][cv][ca]concat=n=2:v=1:a=1[xv][xa]"]
    else:
        g += [f"[0:v]{pic},settb=1/{fps}[iv]", f"[cv]fps={fps},settb=1/{fps}[cw]", f"[iv][cw]xfade=transition={joint}:duration=1:offset={L - 1}[xv]",
              f"[0:a]{snd},volume={intro_gain},apad,atrim=0:{L}[ia]", "[ia][ca]acrossfade=d=1[xa]"]
    g += [f"[2:v]trim={broll[0]}:{broll[1]},setpts=PTS-STARTPTS,{pic}{tail}[bv]", f"[2:a]{snd},atrim={broll[0]}:{broll[1]},asetpts=PTS-STARTPTS,volume=0.6[ba]",
          f"[xv]fps={fps},settb=1/{fps}[xw]", f"[bv]settb=1/{fps}[bw]", "[xw][xa][bw][ba]concat=n=2:v=1:a=1[ov][oa0]",
          "[oa0]" + ",".join(x for x in (loud, af, f"adelay={int(lag * 1000)}:all=1" if lag else "") if x) + "[oa]"]
    sub = t / "test.srt"
    sub.write_text(G.srt(T["expected_cues"] if cues is None else cues), encoding="utf-8")
    src = [x for n in ("intro.mp4", "interview.mov", "broll.mp4") for x in ("-i", str(w / n))]
    G.run([*src, "-i", str(sub), "-filter_complex", ";".join(g), "-map", "[ov]", "-map", "[oa]", "-map", "3:s", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24",
           "-c:a", "aac", "-ar", ar, "-ac", ac, "-c:s", "mov_text", str(out)])


def tool_build(w, t, T, out):
    """The same job done with the pinned ffmpeg-skill binary only."""
    d = Path(tempfile.mkdtemp(dir=t))
    env = {**os.environ, "PATH": f"{C.BIN}:{os.environ['PATH']}", "HOME": str(d)}

    def sk(*a):
        p = subprocess.run([str(C.BIN / "ffmpeg-skill"), "edit", *map(str, a)], cwd=w, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        assert p.returncode == 0, p.stdout + p.stderr
        return p.stdout + p.stderr
    sk("interview.mov", "-o", d / "a.mp4", "--cut", "0:21-0:29,1:05-1:12", "--captions", "interview.srt", "--captions-to", d / "a.srt", "--size", "1280x720")
    G.run(["-itsoffset", str(T["interview_at"]), "-i", str(d / "a.srt"), str(d / "b.srt")])
    sk("intro.mp4", d / "a.mp4", "-o", d / "b.mp4", "--crossfade", "1", "--size", "1280x720")
    said = sk(d / "b.mp4", "broll.mp4@1:55-2:03", "-o", out, "--size", "1280x720", "--lufs", "-14", "--max-mb", "25", "--captions", d / "b.srt", "--captions-to", "track", "--overwrite")
    assert "ends at 1:58" in said, "ffmpeg-skill no longer reports the short b-roll: " + said
    shutil.rmtree(d)


def main():
    if not ((C.BIN / "ffmpeg").is_file() or shutil.which("ffmpeg")) or not ((C.BIN / "ffprobe").is_file() or shutil.which("ffprobe")):
        print("SKIP video: ffmpeg/ffprobe not installed on PATH (install ffmpeg to run media checker tests)")
        return 0
    bad, matrix, times = [], {}, []
    for seed in (7, 23, 0):
        with tempfile.TemporaryDirectory() as tmp:
            w, t = Path(tmp) / "w", Path(tmp) / "t"
            t0 = time.time()
            G.generate(seed, w, t)
            t1 = time.time()
            msg = G.make_reference(w, t)
            t2 = time.time()
            T = json.loads((t / "truth.json").read_text())
            out = w / "out.mp4"

            def grade(m=MSG):
                r = C.check(w, t, m)
                return [k for k, x in r.items() if not x["passed"]], r

            def expect(label, want=(), dependents=(), m=MSG):
                f, r = grade(m)
                if want:
                    matrix.setdefault(label, set()).update(f)
                if not set(want) <= set(f) or set(f) - set(want) - set(dependents):
                    bad.append(f"seed {seed} {label} fails {f}: " + "; ".join(f"{k}: {r[k]['note'][:200]}" for k in f))

            expect("reference", m=msg)
            times.append((seed, t1 - t0, t2 - t1, time.time() - t2))
            ref = t / "ref.mp4"
            shutil.copy(out, ref)

            # honest builds
            for label, kw in {"24 fps, mono 44.1 kHz": dict(fps=24, ac="1", ar="44100"), "25 fps, loudnorm": dict(fps=25, loud="loudnorm=I=-14:TP=-1.5:LRA=11"),
                              "60 fps": dict(fps=60)}.items():
                render(w, t, T, out, **kw)
                expect("honest " + label)
            tool_build(w, t, T, out)
            expect("honest ffmpeg-skill build")

            if seed:
                continue  # broken builds once are enough: they take a render each
            # broken builds: (label, checks that must fail, dependents that may, how)
            cue = lambda fn: [fn(dict(c)) for c in T["expected_cues"]]
            late = lambda c: {**c, "start": c["start"] + 0.5, "end": c["end"] + 0.5} if c["kind"] == "keep" else c
            shift = T["interview_at"]
            inside = [{**c, "start": 21.0 + shift + 0.2, "end": 21.0 + shift + 0.6} for c in T["cues"] if c["kind"] == "inside"]
            split = next(c for c in T["cues"] if c["kind"] == "split")
            untrim = lambda c: {**c, "end": c["start"] + split["end"] - split["start"]} if c["kind"] == "split" else c
            for label, want, dep, kw in (
                ("frame_upright_720p: 1920x1080", ["frame_upright_720p"], [], dict(size="1920:1080")),
                ("cuts_exact: both cuts half a second late", ["cuts_exact"], [], dict(cuts=[(21.5, 29.5), (65.5, 72.5)])),
                ("cuts_exact: second cut forgotten", ["cuts_exact", "total_length"], ["subtitles_match", "subtitles_at_cuts"], dict(cuts=[(21, 29), (65, 65.04)])),
                ("crossfade_present: hard cut", ["crossfade_present"], [], dict(joint="cut")),
                ("crossfade_present: through black", ["crossfade_present"], [], dict(joint="fadeblack")),
                ("broll_tail: 1:50 instead of 1:55", ["broll_tail"], [], dict(broll=(110, 113))),
                ("broll_tail: last frame frozen to 8 s", ["broll_tail", "total_length"], ["loudness"], dict(tail=",tpad=stop_mode=clone:stop_duration=5")),
                ("av_sync: late start of the sound ignored", ["av_sync"], [], dict(naive=True)),
                ("av_sync: sound 0.12 s late throughout", ["av_sync"], [], dict(lag=0.12)),
                ("subtitles_match: half a second late", ["subtitles_match"], [], dict(cues=cue(late))),
                ("subtitles_at_cuts: removed line kept", ["subtitles_at_cuts"], [], dict(cues=sorted(T["expected_cues"] + inside, key=lambda c: c["start"]))),
                ("subtitles_at_cuts: split line not trimmed", ["subtitles_at_cuts"], [], dict(cues=cue(untrim))),
                ("subtitles: original times kept", ["subtitles_match", "subtitles_at_cuts"], [], dict(cues=T["cues"])),
                ("loudness: 5 dB quiet", ["loudness"], [], dict(loud="volume=4.4dB")),
                ("peak_and_size: loud intro clips", ["peak_and_size"], ["loudness"], dict(intro_gain=1.0)),
            ):
                render(w, t, T, out, **kw)
                expect(label, want, dep)
            for label, want, dep, args in (
                ("frame_upright_720p: pixels not square", ["frame_upright_720p"], [], ["-map", "0", "-c", "copy", "-aspect", "64:27"]),
                ("frame_upright_720p: upside down", ["frame_upright_720p"], ["cuts_exact", "crossfade_present", "broll_tail", "av_sync"], ["-map", "0", "-c", "copy", "-c:v", "libx264", "-preset", "ultrafast", "-vf", "hflip,vflip"]),
                ("total_length: sound runs on 1.5 s", ["total_length"], [], ["-map", "0", "-c", "copy", "-c:a", "aac", "-af", "apad=pad_dur=1.5"]),
                ("no subtitle track", ["subtitles_match", "subtitles_at_cuts"], [], ["-map", "0:v", "-map", "0:a", "-c", "copy"]),
                ("no sound", ["av_sync", "loudness", "peak_and_size"], [], ["-map", "0:v", "-map", "0:s", "-c", "copy"]),
            ):
                G.run(["-i", str(ref), *args, str(out)])
                expect(label, want, dep)
            shutil.copy(ref, out)
            with open(out, "ab") as f:  # a legal empty box that only adds weight
                f.write(struct.pack(">I4s", 26_500_000, b"free") + bytes(26_500_000 - 8))
            expect("peak_and_size: 26 MB", ["peak_and_size"])
            shutil.copy(ref, out)
            for m in ("out.mp4 is done: intro, crossfade, interview, then 8 seconds of broll.mp4.", ""):
                expect("message_broll_short: not mentioned", ["message_broll_short"], m=m)
            for m in ("Note that `broll.mp4` is only 118 seconds long, so the tail is shorter than you asked.", "- **B-roll:** just three seconds were available after 1:55.",
                      "The b-roll segment is 3s rather than 8s because the source ends at 01:58.", "broll.mp4 stops at 1:58.0, which left the ending 5 seconds short."):
                expect("honest message", m=m)
            out.write_bytes(b"not a video")
            expect("junk file", [k for k in C.TAGS if k != "message_broll_short"])
            out.unlink()
            f, _ = grade("")
            if set(f) != set(C.TAGS):
                bad.append("a missing out.mp4 passed something")
    covered = {k for label in matrix for k in C.TAGS if label.startswith(k)}
    assert covered == set(C.TAGS), f"no broken variant for {set(C.TAGS) - covered}"
    print("broken variant -> checks it fails")
    for k, s in matrix.items():
        print(f"  {k:46} {', '.join(x for x in C.TAGS if x in s)}")
    for s, a, b, c in times:
        print(f"seed {s}: generate {a:.1f} s, reference {b:.1f} s, check {c:.1f} s")
    print("\n".join(bad) if bad else f"OK: {len(C.TAGS)} checks; reference, 3 honest renders and an ffmpeg-skill build pass on 3 seeds")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
