"""오락실 소리 합성: resources/sounds/<id>.wav (22,050Hz·모노·16비트). 표준 라이브러리만 씀.

    uv run python scripts/sound/make_sounds.py            # 모두 다시 만듦
    uv run python scripts/sound/make_sounds.py df_kill    # 몇 개만

씨앗을 고정해 늘 같은 파일이 나옵니다. 소리 id 목록은 src/ssalmeok/view/sound.py 의 SFX·MUSIC 과 같아야 합니다(시험이 확인).
효과음은 MCI waveaudio 로 내서 크기를 바꿀 수 없으므로, 크기(최고점)를 여기서 정합니다. 설계 docs/plans/2026-12-21-오락실-소리.md"""
import math
import random
import sys
import wave
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "resources" / "sounds"
SR = 22050
TAU = math.tau


# ── 소리 조각 ─────────────────────────────────────────────
def osc(kind, phase, duty=0.5):
    """phase 는 0~1 (한 주기 안의 자리)"""
    if kind == "square":
        return 1.0 if phase < duty else -1.0
    if kind == "tri":
        return 4 * phase - 1 if phase < 0.5 else 3 - 4 * phase
    if kind == "saw":
        return 2 * phase - 1
    return math.sin(TAU * phase)


def tone(buf, start, dur, f0, f1=None, kind="square", vol=0.5, duty=0.5, attack=0.004, decay=None, vib=0.0):
    """buf 에 음 하나를 더함. f0 -> f1 로 미끄러짐(지수), decay 가 있으면 지수로 줄어듦(초), 없으면 끝에서 짧게 줄어듦"""
    n = int(dur * SR)
    i0 = int(start * SR)
    f1 = f0 if f1 is None else f1
    phase = 0.0
    rel = min(0.02, dur / 3)
    for k in range(n):
        t = k / SR
        f = f0 * (f1 / f0) ** (t / dur) if f0 != f1 else f0
        if vib:
            f *= 1 + vib * math.sin(TAU * 6 * t)
        phase = (phase + f / SR) % 1.0
        env = min(1.0, t / attack) if attack else 1.0
        if decay:
            env *= math.exp(-t / decay)
        if t > dur - rel:
            env *= max(0.0, (dur - t) / rel)
        j = i0 + k
        if j < len(buf):
            buf[j] += osc(kind, phase, duty) * vol * env


def noise(buf, start, dur, vol=0.5, decay=0.05, rng=None, lowpass=1.0, attack=0.001):
    """잡음 (lowpass 0~1: 1 이면 그대로, 작을수록 먹먹함)"""
    rng = rng or random.Random(1)
    n = int(dur * SR)
    i0 = int(start * SR)
    y = 0.0
    for k in range(n):
        t = k / SR
        y += lowpass * (rng.uniform(-1, 1) - y)
        env = min(1.0, t / attack) * math.exp(-t / decay) if decay else 1.0
        j = i0 + k
        if j < len(buf):
            buf[j] += y * vol * env


def blank(seconds):
    return [0.0] * int(seconds * SR)


def note(name):
    """'C5', 'F#4', 'Bb3' -> Hz"""
    names = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
    semi = names[name[0]]
    rest = name[1:]
    if rest[0] == "#":
        semi, rest = semi + 1, rest[1:]
    elif rest[0] == "b":
        semi, rest = semi - 1, rest[1:]
    midi = 12 * (int(rest) + 1) + semi
    return 440.0 * 2 ** ((midi - 69) / 12)


def midi_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def arp(buf, start, notes, step, kind="square", vol=0.4, duty=0.5, hold=None, decay=None):
    for i, n in enumerate(notes):
        tone(buf, start + i * step, hold or step * 1.2, note(n), kind=kind, vol=vol, duty=duty, decay=decay)


# ── 효과음 ───────────────────────────────────────────────
def sfx(sid):
    """id -> (샘플 목록, 최고점)"""
    r = random.Random(sid)
    if sid == "ui_pick":
        b = blank(0.08); tone(b, 0, 0.07, 880, 1320, duty=0.25, vol=0.6); return b, 0.45
    if sid == "ui_start":
        b = blank(0.32); arp(b, 0, ["C5", "E5", "G5", "C6"], 0.06, duty=0.25); return b, 0.55
    if sid == "pause":
        b = blank(0.18); tone(b, 0, 0.07, 660, duty=0.5); tone(b, 0.08, 0.09, 440, duty=0.5); return b, 0.4
    if sid == "over":
        b = blank(0.9)
        for i, n in enumerate(["G4", "E4", "C4", "G3"]):
            tone(b, i * 0.15, 0.18 if i < 3 else 0.4, note(n), kind="square", duty=0.5, vol=0.4)
            tone(b, i * 0.15, 0.18 if i < 3 else 0.4, note(n) / 2, kind="tri", vol=0.5)
        return b, 0.6
    if sid == "best":
        b = blank(0.9); arp(b, 0, ["C5", "E5", "G5", "C6", "E6"], 0.07, duty=0.25, vol=0.4)
        tone(b, 0.38, 0.45, note("G6"), duty=0.25, vol=0.35, vib=0.01, decay=0.3); return b, 0.6
    if sid == "wr_ok":
        b = blank(0.1); tone(b, 0, 0.09, 700, 1400, duty=0.25); return b, 0.45
    if sid == "wr_miss":
        b = blank(0.14); tone(b, 0, 0.13, 170, 150, duty=0.5); return b, 0.4
    if sid == "wr_land":
        b = blank(0.25); noise(b, 0, 0.22, decay=0.06, rng=r, lowpass=0.15); tone(b, 0, 0.22, 140, 70, kind="sine", decay=0.07)
        return b, 0.55
    if sid == "wr_stage":
        b = blank(0.32); arp(b, 0, ["E5", "G#5", "B5"], 0.08, duty=0.25); return b, 0.5
    if sid == "wh_hit":
        b = blank(0.14); tone(b, 0, 0.12, 320, 110, kind="sine", decay=0.05, vol=0.9); noise(b, 0, 0.02, decay=0.006, rng=r)
        return b, 0.65
    if sid == "wh_helmet":
        b = blank(0.2)
        for f in (1180, 1630, 2400):
            tone(b, 0, 0.18, f, kind="square", duty=0.5, vol=0.2, decay=0.05)
        noise(b, 0, 0.02, decay=0.005, rng=r); return b, 0.5
    if sid == "wh_chick":
        b = blank(0.16)
        tone(b, 0, 0.06, 1800, 2300, kind="sine"); tone(b, 0.08, 0.06, 1800, 2300, kind="sine"); return b, 0.45
    if sid == "wh_combo":
        b = blank(0.18); tone(b, 0, 0.06, note("A5"), duty=0.25); tone(b, 0.07, 0.09, note("E6"), duty=0.25); return b, 0.45
    if sid == "nf_shot":
        b = blank(0.1); noise(b, 0, 0.08, decay=0.02, rng=r, lowpass=0.6); tone(b, 0, 0.07, 240, 80, duty=0.5, vol=0.5)
        return b, 0.45
    if sid in ("nf_hit", "df_hit"):
        b = blank(0.04); noise(b, 0, 0.03, decay=0.008, rng=r, lowpass=0.7); tone(b, 0, 0.03, 900, 600, duty=0.5, vol=0.3)
        return b, (0.32 if sid == "nf_hit" else 0.22)
    if sid in ("nf_kill", "df_kill"):
        b = blank(0.12)
        if sid == "df_kill":
            tone(b, 0, 0.08, 520, 200, kind="sine", decay=0.04, vol=0.9); noise(b, 0, 0.015, decay=0.004, rng=r, vol=0.4)
            return b, 0.38
        tone(b, 0, 0.11, 620, 150, duty=0.5, decay=0.06); noise(b, 0, 0.05, decay=0.015, rng=r, lowpass=0.5, vol=0.3)
        return b, 0.45
    if sid == "nf_boom":
        b = blank(0.5); noise(b, 0, 0.45, decay=0.14, rng=r, lowpass=0.12); tone(b, 0, 0.35, 90, 40, kind="sine", decay=0.12)
        return b, 0.6
    if sid in ("nf_hurt", "df_hurt"):
        b = blank(0.22)
        tone(b, 0, 0.2, 200, 120, duty=0.5, vol=0.4); tone(b, 0, 0.2, 207, 125, duty=0.5, vol=0.4)
        noise(b, 0, 0.05, decay=0.015, rng=r, lowpass=0.4, vol=0.3); return b, 0.55
    if sid == "nf_pickup":
        b = blank(0.14); tone(b, 0, 0.05, note("E6"), duty=0.25); tone(b, 0.05, 0.08, note("B6"), duty=0.25); return b, 0.42
    if sid == "nf_wave":
        b = blank(0.55); arp(b, 0, ["C5", "G5", "C6", "E6"], 0.09, duty=0.25, vol=0.35); return b, 0.5
    if sid in ("nf_boss", "df_boss"):
        b = blank(0.95)
        hi, lo = (440, 330) if sid == "nf_boss" else (392, 294)
        for i in range(6):
            tone(b, i * 0.15, 0.14, hi if i % 2 == 0 else lo, duty=0.5, vol=0.35)
            tone(b, i * 0.15, 0.14, (hi if i % 2 == 0 else lo) / 2, kind="tri", vol=0.4)
        return b, 0.6
    if sid in ("nf_pick", "df_card"):
        b = blank(0.12); tone(b, 0, 0.05, note("G5"), duty=0.25); tone(b, 0.05, 0.06, note("D6"), duty=0.25); return b, 0.45
    if sid in ("nf_dawn", "df_dusk"):
        b = blank(1.4)
        seq = ["C5", "E5", "G5", "C6", "G5", "C6", "E6"] if sid == "nf_dawn" else ["E5", "D5", "C5", "G4", "A4", "E4", "C4"]
        for i, n in enumerate(seq):
            tone(b, i * 0.14, 0.5, note(n), kind="tri", vol=0.5, decay=0.25)
            tone(b, i * 0.14, 0.3, note(n), duty=0.25, vol=0.15, decay=0.12)
        return b, 0.6
    if sid == "df_boss_down":
        b = blank(0.8); noise(b, 0, 0.5, decay=0.15, rng=r, lowpass=0.15); tone(b, 0, 0.3, 110, 45, kind="sine", decay=0.1)
        arp(b, 0.2, ["G5", "C6", "E6", "G6"], 0.07, duty=0.25, vol=0.3); return b, 0.6
    if sid == "df_gem":
        b = blank(0.05); tone(b, 0, 0.045, 1500, 2100, duty=0.25); return b, 0.25
    if sid == "df_item":
        b = blank(0.15); tone(b, 0, 0.06, note("C6"), duty=0.25); tone(b, 0.06, 0.08, note("G6"), duty=0.25); return b, 0.42
    if sid == "df_level":
        b = blank(0.45); arp(b, 0, ["C5", "E5", "G5", "C6"], 0.07, duty=0.125, vol=0.4); return b, 0.55
    if sid == "df_chest":
        b = blank(0.6)
        for i in range(8):
            tone(b, i * 0.06, 0.08, midi_hz(84 + r.choice((0, 4, 7, 12))), duty=0.25, vol=0.3, decay=0.05)
        return b, 0.45
    if sid == "df_stage":
        b = blank(0.5); tone(b, 0, 0.25, 120, 45, kind="sine", decay=0.1, vol=0.9); noise(b, 0, 0.08, decay=0.03, rng=r, lowpass=0.3)
        tone(b, 0.12, 0.3, 220, 440, duty=0.5, vol=0.3); return b, 0.6
    if sid == "df_surge":
        b = blank(0.8)
        n = int(0.75 * SR)
        phase = 0.0
        for k in range(n):
            t = k / SR
            f = 500 + 300 * math.sin(TAU * t / 0.75 * 2 - math.pi / 2)
            phase = (phase + f / SR) % 1
            env = min(1, t / 0.02) * min(1, (0.75 - t) / 0.05)
            b[k] += osc("square", phase, 0.5) * 0.35 * env
        return b, 0.5
    if sid == "gd_drop":
        b = blank(0.12); tone(b, 0, 0.1, 520, 330, kind="sine", decay=0.04, vol=0.8); return b, 0.3
    if sid in ("gd_merge1", "gd_merge2", "gd_merge3"):         # 통통한 '뽁'. 클수록 낮고 길게
        f, dur, peak = {"gd_merge1": (430, 0.16, 0.45), "gd_merge2": (270, 0.24, 0.55), "gd_merge3": (150, 0.42, 0.65)}[sid]
        b = blank(dur + 0.04)
        tone(b, 0, dur, f, f * 1.9, kind="sine", decay=dur * 0.45, vol=0.9)
        tone(b, 0.02, dur * 0.8, f * 2, f * 3, kind="tri", decay=dur * 0.25, vol=0.25)
        noise(b, 0, 0.03, decay=0.008, rng=r, lowpass=0.35, vol=0.4)
        if sid == "gd_merge3":
            tone(b, 0, 0.3, 90, 55, kind="sine", decay=0.12, vol=0.8)
        return b, peak
    if sid == "gd_chain":
        b = blank(0.3); arp(b, 0, ["E5", "A5", "C#6"], 0.055, kind="tri", vol=0.5, decay=0.1); return b, 0.4
    if sid == "gd_danger":
        b = blank(0.34)
        for i in range(2):
            tone(b, i * 0.16, 0.12, 370, 340, kind="tri", vol=0.6, decay=0.09)
        return b, 0.42
    if sid == "gd_mole":                                    # 바닥을 '쿵': 낮게 떨어지는 음과 흙 튀는 소리
        b = blank(0.5)
        tone(b, 0, 0.42, 130, 44, kind="sine", vol=0.9, decay=0.13)
        noise(b, 0, 0.2, vol=0.5, decay=0.05, rng=r, lowpass=0.25)
        return b, 0.68
    if sid == "gd_wind":                                    # 휘잉: 부풀었다 잦아드는 낮은 바람
        b = blank(0.7)
        noise(b, 0, 0.7, vol=0.8, decay=0.22, rng=r, lowpass=0.12, attack=0.22)
        return b, 0.34
    if sid == "ct_ok":                                      # 합이 10: 짧고 맑은 두 음 (자주 나므로 작게)
        b = blank(0.16)
        tone(b, 0, 0.06, midi_hz(76), kind="tri", vol=0.6, decay=0.05)
        tone(b, 0.045, 0.11, midi_hz(83), kind="tri", vol=0.6, decay=0.06)
        return b, 0.34
    if sid == "ct_no":                                      # 틀림: 낮게 툭
        b = blank(0.14)
        tone(b, 0, 0.13, 190, 130, kind="tri", vol=0.7, decay=0.06)
        return b, 0.32
    if sid == "ct_crate":                                   # 담기: 통통 뛰어든 뒤 뚜껑이 탁 (화면의 0.44초에 맞춤)
        b = blank(0.62)
        for i, n in enumerate((67, 71, 74)):
            tone(b, 0.06 + i * 0.09, 0.09, midi_hz(n), kind="tri", vol=0.4, decay=0.05)
        noise(b, 0.42, 0.06, vol=0.6, decay=0.02, rng=r, lowpass=0.5)
        tone(b, 0.42, 0.12, 210, 120, kind="tri", vol=0.8, decay=0.05)
        tone(b, 0.47, 0.14, midi_hz(86), kind="tri", vol=0.3, decay=0.08)
        return b, 0.58
    if sid == "ct_mix":                                     # 섞기: 와르르 떠올랐다 내려앉음
        b = blank(0.95)
        noise(b, 0.1, 0.7, vol=0.35, decay=0.3, rng=r, lowpass=0.3, attack=0.15)
        for i, n in enumerate((60, 64, 67, 72, 67, 64, 60)):
            tone(b, 0.18 + i * 0.09, 0.1, midi_hz(n), kind="tri", vol=0.5, decay=0.06)
        return b, 0.5
    if sid == "ct_clock":                                   # 시계: 따르릉
        b = blank(0.5)
        for i in range(6):
            tone(b, i * 0.05, 0.06, midi_hz(88 if i % 2 else 84), kind="square", duty=0.25, vol=0.4, decay=0.05)
        tone(b, 0.3, 0.2, midi_hz(91), kind="tri", vol=0.5, decay=0.1)
        return b, 0.42
    if sid == "ct_tick":                                    # 마지막 10초: 똑
        b = blank(0.08)
        tone(b, 0, 0.07, 1050, 880, kind="tri", vol=0.8, decay=0.02)
        return b, 0.4
    raise KeyError(sid)


# ── 배경음악 (칩튠 반복 곡) ───────────────────────────────
# (bpm, 으뜸음 midi, 음계, 마디마다 화음(음계 안의 도 번호), 멜로디 듀티, 분위기 씨앗)
MAJOR = (0, 2, 4, 5, 7, 9, 11)
MINOR = (0, 2, 3, 5, 7, 8, 10)
MIXO = (0, 2, 4, 5, 7, 9, 10)
SONGS = {
    "bgm_map": (108, 60, MAJOR, (0, 5, 3, 4), 0.5, "map", 0.55),
    "bgm_word_rain": (116, 65, MAJOR, (0, 2, 3, 4), 0.25, "rain", 0.5),
    "bgm_whack": (140, 67, MAJOR, (0, 3, 4, 0), 0.25, "whack", 0.7),
    "bgm_night_farm": (126, 57, MINOR, (0, 5, 2, 6), 0.5, "night", 0.6),
    "bgm_day_field": (136, 62, MIXO, (0, 6, 3, 0), 0.25, "field", 0.7),
    "bgm_crate": (122, 67, MAJOR, (0, 4, 5, 3), 0.5, "crate", 0.5),
    "bgm_garden": (92, 65, MAJOR, (0, 3, 1, 4), 0.5, "garden", 0.45),
}
GENTLE = {"bgm_garden", "bgm_crate"}          # 느긋한 곡: 둥근 음색으로, 스네어 없이 킥은 여리게


def degree(scale, root, d, octave=0):
    o, i = divmod(d, len(scale))
    return root + scale[i] + 12 * (o + octave)


def motif(rng, chord, density):
    """한 마디(8분음표 8칸) 멜로디: 칸마다 음계 도 번호 또는 None(쉼)"""
    out = []
    for k in range(8):
        if rng.random() > density and k not in (0, 4):
            out.append(None)
            continue
        pick = rng.choice((0, 2, 4, 4, 2, 7) if k % 2 == 0 else (1, 2, 3, 4, 5, 6))
        out.append(chord + pick)
    return out


def song(sid):
    bpm, root, scale, chords, duty, seed, density = SONGS[sid]
    gentle = sid in GENTLE
    rng = random.Random(seed)
    beat = 60 / bpm
    eighth = beat / 2
    bars = 8
    length = int(bars * 4 * beat * SR)
    buf = [0.0] * (length + SR)          # 끝을 넘는 꼬리는 나중에 앞으로 감아 붙임
    a = [motif(rng, c, density) for c in chords]
    b = [motif(rng, c, density) for c in chords]
    form = a + b                         # 8마디: A B (반복해서 냄)
    for bar in range(bars):
        chord = chords[bar % 4]
        t0 = bar * 4 * beat
        # 멜로디
        for k, d in enumerate(form[bar]):
            if d is None:
                continue
            f = midi_hz(degree(scale, root, d, 1))
            tone(buf, t0 + k * eighth, eighth * 0.9, f, kind="tri" if gentle else "square", duty=duty,
                 vol=0.3 if gentle else 0.16, decay=0.35 if gentle else 0.25)
        # 베이스 (8분음표, 으뜸음과 5도)
        for k in range(8):
            d = chord if k % 4 != 3 else chord + 4
            f = midi_hz(degree(scale, root, d, -2))
            tone(buf, t0 + k * eighth, eighth * 0.8, f, kind="tri", vol=0.32)
        # 화음 (마디 앞 두 박, 얇게)
        if bar >= 2:
            for d in (chord, chord + 2, chord + 4):
                tone(buf, t0, beat * 1.8, midi_hz(degree(scale, root, d)), kind="square", duty=0.125, vol=0.045, decay=0.5)
        # 북: 1·3박 킥, 2·4박 스네어, 8분 하이햇
        for k in range(8):
            t = t0 + k * eighth
            if k in (0, 4):
                tone(buf, t, 0.12, 120, 45, kind="sine", vol=0.25 if gentle else 0.55, decay=0.05)
            if k in (2, 6) and not gentle:
                noise(buf, t, 0.12, vol=0.22, decay=0.04, rng=rng, lowpass=0.5)
            noise(buf, t, 0.03, vol=0.06, decay=0.008, rng=rng, lowpass=0.95)
    tail = buf[length:]
    buf = buf[:length]
    for i, v in enumerate(tail):
        buf[i] += v
    return buf, 0.6


# ── 쓰기 ─────────────────────────────────────────────────
def write(sid, samples, peak):
    top = max(1e-9, max(abs(v) for v in samples))
    scale = peak / top * 32767
    data = array("h", (max(-32768, min(32767, int(round(v * scale)))) for v in samples))
    if sys.byteorder != "little":
        data.byteswap()
    OUT.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT / f"{sid}.wav"), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes(data.tobytes())


def main(argv):
    from ssalmeok.view.sound import MUSIC, SFX
    wanted = argv or list(SFX) + list(MUSIC)
    for sid in wanted:
        samples, peak = song(sid) if sid in MUSIC else sfx(sid)
        write(sid, samples, peak)
        print(f"{sid}: {len(samples) / SR:.2f}초")


if __name__ == "__main__":
    main(sys.argv[1:])
