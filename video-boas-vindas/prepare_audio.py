#!/usr/bin/env python3
"""
prepare_audio.py — Pipeline completo de áudio profissional para o vídeo de
boas-vindas do Baixinha News (IFRN Campus Touros 2027.1).

Produz:
  1. Narração PT-BR via edge-tts (pt-BR-AntonioNeural) com pronúncia adaptada
     apenas para síntese, alinhamento WordBoundary (com fallback proporcional),
     corte de silêncio nas pontas (<= 60 ms) e ajuste automático de duração
     para o alvo de 62.0s–78.0s (ideal ~66–74s).
  2. Trilha original em Ré Maior da 9ª Sinfonia de Beethoven ("Ode à Alegria",
     Op. 125) em piano clássico (mido + FluidR3_GM.sf2) + cordas no clímax.
  3. Efeitos sonoros procedurais (whooshes, pops das disciplinas, riser e chime).
  4. Mixagem com auto-ducking dinâmico suavizado e masterização EBU R128
     em 2 passes (-14 LUFS, TP -1.5 dBTP, LRA 11).
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import re
import subprocess
import sys
import unicodedata
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import edge_tts
import mido
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, filtfilt, sosfilt, sosfiltfilt

# ---------------------------------------------------------------------------
# Constantes e caminhos do projeto
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
STORYBOARD_PATH = BASE_DIR / "storyboard.json"
BUILD_DIR = BASE_DIR / "build"
TTS_RAW_DIR = BUILD_DIR / "tts_raw"
OUTPUT_DIR = BASE_DIR / "output"

NARRATION_WAV = BUILD_DIR / "narration_full.wav"
SCENE_TIMINGS_JSON = BUILD_DIR / "scene_timings.json"
CAPTIONS_JSON = BUILD_DIR / "captions_timeline.json"
VOICE_ENVELOPE_JSON = BUILD_DIR / "voice_envelope.json"
SRT_PATH = OUTPUT_DIR / "boas-vindas-touros-2027.srt"

MIDI_PATH = BUILD_DIR / "beethoven_9th_piano.mid"
BGM_RAW_WAV = BUILD_DIR / "bgm_raw.wav"
SFX_WAV = BUILD_DIR / "sfx_track.wav"
PREMASTER_WAV = BUILD_DIR / "premaster_mix.wav"
MASTER_WAV = BUILD_DIR / "master_audio.wav"
AUDIO_REPORT_JSON = BUILD_DIR / "audio_report.json"

SOUNDFONT_PATH = Path("/usr/share/sounds/sf2/FluidR3_GM.sf2")

SR = 48000
FPS = 30
VOICE = "pt-BR-AntonioNeural"

INTRO_DURATION = 1.40
OUTRO_DURATION = 2.80
HARD_MIN_TOTAL = 62.0
HARD_MAX_TOTAL = 78.0
IDEAL_TARGET_TOTAL = 73.8
MIN_PAUSE = 0.32
MAX_PAUSE = 0.55
DEFAULT_PAUSE = 0.38
MAX_EDGE_MARGIN_S = 0.055  # estritamente <= 60 ms nas pontas

# Substituições aplicadas SOMENTE ao texto enviado ao sintetizador edge-tts.
# Nas legendas e no SRT os termos originais do storyboard são sempre preservados.
PRONUNCIATION_MAP: Dict[str, str] = {
    "baixinha-touros.onrender.com": "baixinha traço touros ponto on render ponto com",
    "IFRN": "I F R N",
    "Gov.br": "Gov ponto bê érre",
    "UX": "U X",
    "APIs": "A P Is",
}


# ---------------------------------------------------------------------------
# Utilitários gerais de áudio e texto
# ---------------------------------------------------------------------------
def ensure_dirs() -> None:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    TTS_RAW_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def run_cmd(cmd: List[str], check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        check=check,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def ffprobe_duration(path: Path) -> float:
    proc = run_cmd(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
    )
    return float(proc.stdout.strip())


def decode_to_mono_float(audio_path: Path, sr: int = SR) -> np.ndarray:
    tmp_wav = audio_path.with_suffix(".tmp48k.wav")
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(audio_path),
            "-ac",
            "1",
            "-ar",
            str(sr),
            "-sample_fmt",
            "s16",
            str(tmp_wav),
        ]
    )
    read_sr, data = wavfile.read(str(tmp_wav))
    tmp_wav.unlink(missing_ok=True)
    assert read_sr == sr
    if data.ndim > 1:
        data = data.mean(axis=1)
    return data.astype(np.float64) / 32768.0


def read_wav_stereo_float(path: Path, expected_sr: int = SR) -> np.ndarray:
    sr, data = wavfile.read(str(path))
    if sr != expected_sr:
        raise ValueError(f"Expected {expected_sr} Hz in {path}, got {sr} Hz")
    if data.dtype == np.int16:
        arr = data.astype(np.float64) / 32768.0
    elif data.dtype == np.int32:
        arr = data.astype(np.float64) / 2147483648.0
    elif data.dtype in (np.float32, np.float64):
        arr = data.astype(np.float64)
    else:
        raise ValueError(f"Unsupported WAV dtype {data.dtype} for {path}")
    if arr.ndim == 1:
        arr = np.column_stack([arr, arr])
    elif arr.shape[1] == 1:
        arr = np.column_stack([arr[:, 0], arr[:, 0]])
    elif arr.shape[1] > 2:
        arr = arr[:, :2]
    return arr


def write_wav_pcm16(path: Path, audio: np.ndarray, sr: int = SR) -> None:
    arr = np.asarray(audio, dtype=np.float64)
    if arr.ndim == 1:
        arr = np.column_stack([arr, arr])
    arr = np.clip(arr, -1.0, 1.0)
    pcm = np.round(arr * 32767.0).astype(np.int16)
    wavfile.write(str(path), sr, pcm)


def audio_stats(audio: np.ndarray) -> Dict[str, float]:
    arr = np.asarray(audio, dtype=np.float64)
    peak = float(np.max(np.abs(arr))) if arr.size else 0.0
    rms = float(np.sqrt(np.mean(arr * arr))) if arr.size else 0.0
    peak_db = 20.0 * math.log10(max(peak, 1e-12))
    rms_db = 20.0 * math.log10(max(rms, 1e-12))
    return {"peak_dbfs": round(peak_db, 2), "rms_dbfs": round(rms_db, 2)}


def norm_word(s: str) -> str:
    s_nfd = unicodedata.normalize("NFD", s.lower())
    s_no_acc = "".join(ch for ch in s_nfd if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]", "", s_no_acc)


def strip_outer_punct(token: str) -> Tuple[str, str, str]:
    m = re.match(r"^([^\w]*)(.*?)([^\w]*)$", token, flags=re.UNICODE)
    if not m:
        return "", token, ""
    return m.group(1), m.group(2), m.group(3)


def build_tts_text_and_map(narration: str) -> Tuple[str, List[str], List[List[str]]]:
    """
    Constrói o texto adaptado para TTS mantendo o mapeamento exato de cada
    token de exibição original (storyboard) para os tokens falados.
    """
    display_tokens = narration.strip().split()
    tts_parts: List[str] = []
    spoken_groups: List[List[str]] = []

    for tok in display_tokens:
        lead, core, trail = strip_outer_punct(tok)
        replacement = PRONUNCIATION_MAP.get(core)
        if replacement is not None:
            tts_parts.append(f"{lead}{replacement}{trail}")
            spoken_groups.append([w for w in replacement.split() if norm_word(w)])
        else:
            tts_parts.append(tok)
            parts = [w for w in re.split(r"[\s]+", core) if norm_word(w)]
            spoken_groups.append(parts if parts else [core])

    return " ".join(tts_parts), display_tokens, spoken_groups


# ---------------------------------------------------------------------------
# Etapa 1: Síntese edge-tts, trim de silêncio e alinhamento WordBoundary
# ---------------------------------------------------------------------------
@dataclass
class WordTiming:
    text: str
    start: float
    end: float


@dataclass
class SceneSynth:
    scene_id: str
    narration: str
    tts_text: str
    display_tokens: List[str]
    spoken_groups: List[List[str]]
    audio: np.ndarray  # mono float64 @ 48 kHz, trimmed
    raw_mp3_duration: float
    trim_start_s: float
    trim_end_s: float
    words: List[WordTiming]  # relativos a 0.0 do clip aparado
    timing_method: str


def trim_silence_edges(
    samples: np.ndarray, sr: int = SR, max_margin_s: float = MAX_EDGE_MARGIN_S
) -> Tuple[np.ndarray, float, float]:
    """Apara silêncio excessivo nas pontas preservando margem <= max_margin_s."""
    if samples.size == 0:
        return samples, 0.0, 0.0
    frame_len = max(1, int(sr * 0.010))  # janelas de 10 ms
    n_frames = len(samples) // frame_len
    if n_frames < 3:
        return samples, 0.0, len(samples) / sr

    trimmed_view = samples[: n_frames * frame_len].reshape(n_frames, frame_len)
    rms = np.sqrt(np.mean(trimmed_view * trimmed_view, axis=1))
    peak_rms = float(np.max(rms))
    if peak_rms < 1e-6:
        return samples, 0.0, len(samples) / sr

    thresh = max(peak_rms * 0.018, 10 ** (-50.0 / 20.0))  # ~ -35 dB abaixo do pico de RMS
    active = np.where(rms >= thresh)[0]
    if active.size == 0:
        return samples, 0.0, len(samples) / sr

    start_margin = int(sr * min(0.042, max_margin_s))
    end_margin = int(sr * min(0.052, max_margin_s))
    s_idx = max(0, int(active[0] * frame_len) - start_margin)
    e_idx = min(len(samples), int((active[-1] + 1) * frame_len) + end_margin)

    clip = samples[s_idx:e_idx].copy()
    # Fade suave de 8 ms nas pontas para evitar cliques
    fade_n = min(int(sr * 0.008), len(clip) // 4)
    if fade_n > 1:
        ramp = 0.5 - 0.5 * np.cos(np.linspace(0.0, math.pi, fade_n))
        clip[:fade_n] *= ramp
        clip[-fade_n:] *= ramp[::-1]

    return clip, s_idx / sr, e_idx / sr


def expand_word_boundaries(events: List[dict]) -> List[Tuple[str, float, float]]:
    """
    O edge-tts às vezes agrupa números com palavras (ex.: '53 aprovados',
    '12 de janeiro de 2027'). Aqui expandimos esses eventos em sub-palavras
    proporcionais ao tamanho de cada termo.
    """
    expanded: List[Tuple[str, float, float]] = []
    for ev in events:
        raw_text = str(ev.get("text", "")).strip()
        start_s = float(ev["offset"]) / 1e7
        dur_s = float(ev["duration"]) / 1e7
        end_s = start_s + max(0.01, dur_s)

        sub_tokens = [t for t in raw_text.split() if norm_word(t)]
        if not sub_tokens:
            continue
        if len(sub_tokens) == 1:
            expanded.append((sub_tokens[0], start_s, end_s))
        else:
            weights = [max(1.0, float(len(norm_word(t)))) for t in sub_tokens]
            total_w = sum(weights)
            cur = start_s
            for t, w in zip(sub_tokens, weights):
                seg = (end_s - start_s) * (w / total_w)
                expanded.append((t, cur, cur + seg))
                cur += seg
    return expanded


def proportional_word_timings(
    display_tokens: List[str],
    spoken_groups: List[List[str]],
    clip_duration: float,
    lead_pad: float = 0.02,
    tail_pad: float = 0.03,
) -> List[WordTiming]:
    usable_start = min(lead_pad, clip_duration * 0.05)
    usable_end = max(usable_start + 0.05, clip_duration - min(tail_pad, clip_duration * 0.05))
    total_span = usable_end - usable_start

    weights: List[float] = []
    for disp, spk_list in zip(display_tokens, spoken_groups):
        spk_chars = sum(max(1, len(norm_word(w))) for w in spk_list)
        pause_bonus = 0.0
        if disp.endswith((",", ";", ":")):
            pause_bonus = 2.0
        elif disp.endswith((".", "!", "?")):
            pause_bonus = 3.0
        weights.append(max(1.0, float(spk_chars) + pause_bonus))

    total_w = sum(weights)
    out: List[WordTiming] = []
    cur = usable_start
    for disp, w in zip(display_tokens, weights):
        dur = total_span * (w / total_w)
        out.append(WordTiming(text=disp, start=cur, end=cur + dur))
        cur += dur
    if out:
        out[-1].end = usable_end
    return out


def align_boundaries_to_display(
    display_tokens: List[str],
    spoken_groups: List[List[str]],
    wb_events: List[dict],
    trim_start_s: float,
    clip_duration: float,
) -> Tuple[List[WordTiming], str]:
    """
    Alinha os eventos WordBoundary (expandidos) aos tokens originais do storyboard.
    Usa fallback proporcional confiável caso a lista venha vazia ou haja divergência.
    """
    if not wb_events:
        return (
            proportional_word_timings(display_tokens, spoken_groups, clip_duration),
            "proportional_fallback (no WordBoundary events)",
        )

    expanded = expand_word_boundaries(wb_events)
    if not expanded:
        return (
            proportional_word_timings(display_tokens, spoken_groups, clip_duration),
            "proportional_fallback (empty expanded events)",
        )

    # Flatten esperado: (display_idx, normalized_spoken_word)
    flat_expected: List[Tuple[int, str]] = []
    for d_idx, spk_list in enumerate(spoken_groups):
        for w in spk_list:
            flat_expected.append((d_idx, norm_word(w)))

    ev_idx = 0
    matched_ranges: List[List[Tuple[float, float]]] = [[] for _ in display_tokens]
    exp_idx = 0
    ok = True

    while exp_idx < len(flat_expected):
        d_idx, exp_norm = flat_expected[exp_idx]
        if ev_idx >= len(expanded):
            ok = False
            break

        ev_txt, ev_s, ev_e = expanded[ev_idx]
        ev_norm = norm_word(ev_txt)

        if ev_norm == exp_norm:
            matched_ranges[d_idx].append((ev_s, ev_e))
            ev_idx += 1
            exp_idx += 1
        elif exp_norm.startswith(ev_norm) and len(ev_norm) > 0:
            # Ex.: 'prematrícula' vindo como 'pré' + 'matrícula'
            acc = ev_norm
            group_s = ev_s
            group_e = ev_e
            j = ev_idx + 1
            while j < len(expanded) and len(acc) < len(exp_norm):
                nxt_norm = norm_word(expanded[j][0])
                acc += nxt_norm
                group_e = expanded[j][2]
                j += 1
                if acc == exp_norm:
                    break
            if acc == exp_norm:
                matched_ranges[d_idx].append((group_s, group_e))
                ev_idx = j
                exp_idx += 1
            else:
                ok = False
                break
        elif ev_norm.startswith(exp_norm) and len(exp_norm) > 0:
            # Ex.: evento juntou duas palavras sem espaço (raro)
            acc_len = len(exp_norm)
            group_d = [(d_idx, len(exp_norm))]
            k = exp_idx + 1
            while k < len(flat_expected) and acc_len < len(ev_norm):
                nxt_d, nxt_n = flat_expected[k]
                if not nxt_n:
                    k += 1
                    continue
                acc_len += len(nxt_n)
                group_d.append((nxt_d, len(nxt_n)))
                k += 1
            if "".join(flat_expected[m][1] for m in range(exp_idx, k)) == ev_norm:
                total_len = float(sum(l for _, l in group_d))
                cur = ev_s
                for gd, gl in group_d:
                    seg = (ev_e - ev_s) * (gl / total_len)
                    matched_ranges[gd].append((cur, cur + seg))
                    cur += seg
                ev_idx += 1
                exp_idx = k
            else:
                ok = False
                break
        else:
            ok = False
            break

    if not ok or ev_idx != len(expanded) or any(len(r) == 0 for r in matched_ranges):
        # Fallback proporcional limpo preservando fidelidade temporal ao áudio real
        return (
            proportional_word_timings(display_tokens, spoken_groups, clip_duration),
            f"proportional_fallback (aligned {ev_idx}/{len(expanded)} events)",
        )

    words: List[WordTiming] = []
    for disp, ranges in zip(display_tokens, matched_ranges):
        raw_s = min(r[0] for r in ranges) - trim_start_s
        raw_e = max(r[1] for r in ranges) - trim_start_s
        s = max(0.0, min(clip_duration, raw_s))
        e = max(s + 0.02, min(clip_duration, raw_e))
        words.append(WordTiming(text=disp, start=s, end=e))

    # Garante monotonicidade sem sobreposição
    for i in range(1, len(words)):
        if words[i].start < words[i - 1].end:
            mid = 0.5 * (words[i].start + words[i - 1].end)
            words[i - 1].end = max(words[i - 1].start + 0.015, mid)
            words[i].start = max(words[i - 1].end, words[i].start)
        if words[i].end <= words[i].start:
            words[i].end = min(clip_duration, words[i].start + 0.02)

    return words, "WordBoundary"


async def synthesize_one_scene(
    scene_id: str, narration: str, rate: str, max_attempts: int = 3
) -> SceneSynth:
    tts_text, display_tokens, spoken_groups = build_tts_text_and_map(narration)
    mp3_path = TTS_RAW_DIR / f"{scene_id}.mp3"

    last_err: Optional[Exception] = None
    audio_bytes = bytearray()
    wb_events: List[dict] = []

    for attempt in range(1, max_attempts + 1):
        audio_bytes = bytearray()
        wb_events = []
        try:
            comm = edge_tts.Communicate(
                tts_text,
                voice=VOICE,
                rate=rate,
                boundary="WordBoundary",
            )
            async for chunk in comm.stream():
                ctype = chunk.get("type")
                if ctype == "audio":
                    audio_bytes.extend(chunk["data"])
                elif ctype == "WordBoundary":
                    wb_events.append(chunk)
            if len(audio_bytes) < 512:
                raise RuntimeError(f"Áudio vazio/insuficiente ({len(audio_bytes)} bytes) para {scene_id}")
            break
        except Exception as exc:
            last_err = exc
            if attempt < max_attempts:
                await asyncio.sleep(1.2 * attempt)
            else:
                raise RuntimeError(
                    f"Falha ao sintetizar {scene_id} após {max_attempts} tentativas: {last_err}"
                ) from last_err

    mp3_path.write_bytes(bytes(audio_bytes))
    raw_mp3_dur = ffprobe_duration(mp3_path)
    mono = decode_to_mono_float(mp3_path, SR)
    trimmed, trim_s, trim_e = trim_silence_edges(mono, SR, MAX_EDGE_MARGIN_S)
    clip_dur = len(trimmed) / SR

    words, method = align_boundaries_to_display(
        display_tokens=display_tokens,
        spoken_groups=spoken_groups,
        wb_events=wb_events,
        trim_start_s=trim_s,
        clip_duration=clip_dur,
    )

    return SceneSynth(
        scene_id=scene_id,
        narration=narration,
        tts_text=tts_text,
        display_tokens=display_tokens,
        spoken_groups=spoken_groups,
        audio=trimmed,
        raw_mp3_duration=raw_mp3_dur,
        trim_start_s=trim_s,
        trim_end_s=trim_e,
        words=words,
        timing_method=method,
    )


async def synthesize_all_scenes(scenes: List[dict], rate: str) -> List[SceneSynth]:
    results: List[SceneSynth] = []
    for sc in scenes:
        res = await synthesize_one_scene(sc["id"], sc["narration"], rate=rate)
        results.append(res)
    return results


def choose_optimal_rate_and_synth(scenes: List[dict]) -> Tuple[str, float, List[SceneSynth]]:
    """
    Testa inicialmente +4% e ajusta automaticamente a taxa de fala e a pausa
    entre cenas (0.32s..0.55s) para garantir duração total em [62.0s, 78.0s],
    idealmente ~66–74s (alvo ~72.5s), mantendo naturalidade vocal.
    """
    n_gaps = max(0, len(scenes) - 1)

    def pick_pause(voice_sum: float) -> Tuple[float, float]:
        # Prefere pausa editorial de 0.42s, ajustando em [0.32, 0.55] para mirar IDEAL_TARGET_TOTAL
        overhead_base = INTRO_DURATION + OUTRO_DURATION
        needed_pause = (IDEAL_TARGET_TOTAL - overhead_base - voice_sum) / max(1, n_gaps)
        pause = max(MIN_PAUSE, min(MAX_PAUSE, needed_pause))
        total = overhead_base + voice_sum + n_gaps * pause
        return round(pause, 3), total

    tested_rates: List[Tuple[str, float, float]] = []

    def rate_to_str(pct: int) -> str:
        return f"+{pct}%" if pct >= 0 else f"{pct}%"

    # Começa em +4%, depois tenta +8% se fora da faixa, depois calcula taxa ideal
    for pct in (4, 8):
        r_str = rate_to_str(pct)
        print(f"[TTS] Sintetizando todas as {len(scenes)} cenas com {VOICE}, rate={r_str}...")
        synths = asyncio.run(synthesize_all_scenes(scenes, r_str))
        voice_sum = sum(len(s.audio) / SR for s in synths)
        pause, total = pick_pause(voice_sum)
        tested_rates.append((r_str, voice_sum, total))
        print(f"[TTS] rate={r_str} -> soma fala={voice_sum:.2f}s, pausa={pause:.3f}s, total={total:.2f}s")
        if 66.0 <= total <= 75.5:
            return r_str, pause, synths
        if pct == 4 and total < HARD_MIN_TOTAL:
            break

    # Estima a taxa exata para mirar IDEAL_TARGET_TOTAL (com pausa confortável de 0.34s–0.42s)
    last_r_str, last_voice_sum, _ = tested_rates[-1]
    last_pct = int(last_r_str.replace("%", ""))
    last_mult = 1.0 + last_pct / 100.0
    preferred_pause = 0.34 if last_voice_sum > 68.0 else DEFAULT_PAUSE
    target_voice_sum = IDEAL_TARGET_TOTAL - (INTRO_DURATION + OUTRO_DURATION + n_gaps * preferred_pause)
    est_mult = last_mult * (last_voice_sum / max(1.0, target_voice_sum))
    est_pct = int(round((est_mult - 1.0) * 100.0))
    est_pct = max(-10, min(35, est_pct))

    candidates = [est_pct]
    # Fallbacks caso a estimativa fique levemente fora de [62, 78]
    for delta in (3, -3, 6, -6, 10, -10):
        cand = max(-10, min(40, est_pct + delta))
        if cand not in candidates:
            candidates.append(cand)

    already = {int(r.replace("%", "")) for r, _, _ in tested_rates}
    for pct in candidates:
        if pct in already:
            continue
        r_str = rate_to_str(pct)
        print(f"[TTS] Ajustando taxa para rate={r_str} (alvo ~{IDEAL_TARGET_TOTAL:.1f}s)...")
        synths = asyncio.run(synthesize_all_scenes(scenes, r_str))
        voice_sum = sum(len(s.audio) / SR for s in synths)
        pause, total = pick_pause(voice_sum)
        print(f"[TTS] rate={r_str} -> soma fala={voice_sum:.2f}s, pausa={pause:.3f}s, total={total:.2f}s")
        if HARD_MIN_TOTAL <= total <= HARD_MAX_TOTAL:
            return r_str, pause, synths

    raise RuntimeError(
        f"Não foi possível ajustar duração total para [{HARD_MIN_TOTAL}s, {HARD_MAX_TOTAL}s] automaticamente."
    )


# ---------------------------------------------------------------------------
# Etapa 2: Montagem da narração, timeline, legendas, SRT e voice_envelope
# ---------------------------------------------------------------------------
def build_narration_and_metadata(
    synths: List[SceneSynth], scene_pause: float, rate: str
) -> Tuple[np.ndarray, dict, List[dict], List[float]]:
    n_scenes = len(synths)
    voice_starts: List[float] = []
    voice_ends: List[float] = []

    cursor = INTRO_DURATION
    for i, s in enumerate(synths):
        dur = len(s.audio) / SR
        voice_starts.append(cursor)
        voice_ends.append(cursor + dur)
        cursor += dur
        if i < n_scenes - 1:
            cursor += scene_pause

    total_duration = voice_ends[-1] + OUTRO_DURATION
    total_samples = int(round(total_duration * SR))

    # Monta trilha mono da narração
    narration = np.zeros(total_samples, dtype=np.float64)
    for s, vs in zip(synths, voice_starts):
        start_idx = int(round(vs * SR))
        end_idx = min(total_samples, start_idx + len(s.audio))
        narration[start_idx:end_idx] += s.audio[: end_idx - start_idx]

    # Filtro passa-alta suave (80 Hz) para limpeza vocal + normalização de pico em -2.0 dBFS
    sos_hp = butter(2, 80.0 / (SR * 0.5), btype="highpass", output="sos")
    narration = sosfiltfilt(sos_hp, narration)
    peak = float(np.max(np.abs(narration)))
    if peak > 1e-6:
        target_peak = 10 ** (-2.0 / 20.0)
        narration *= target_peak / peak

    # Define cortes visuais contínuos na metade das pausas (sem telas pretas!)
    scenes_meta: List[dict] = []
    for i, s in enumerate(synths):
        sc_start = 0.0 if i == 0 else 0.5 * (voice_ends[i - 1] + voice_starts[i])
        sc_end = total_duration if i == n_scenes - 1 else 0.5 * (voice_ends[i] + voice_starts[i + 1])
        scenes_meta.append(
            {
                "id": s.scene_id,
                "start": round(sc_start, 3),
                "end": round(sc_end, 3),
                "duration": round(sc_end - sc_start, 3),
                "voice_start": round(voice_starts[i], 3),
                "voice_end": round(voice_ends[i], 3),
                "voice_duration": round(voice_ends[i] - voice_starts[i], 3),
                "raw_mp3_duration": round(s.raw_mp3_duration, 3),
                "trim_start_ms": round(s.trim_start_s * 1000.0, 1),
                "timing_method": s.timing_method,
            }
        )

    # Garante fechamento exato nas fronteiras após arredondamento
    for i in range(1, len(scenes_meta)):
        scenes_meta[i]["start"] = scenes_meta[i - 1]["end"]
        scenes_meta[i]["duration"] = round(scenes_meta[i]["end"] - scenes_meta[i]["start"], 3)
    scenes_meta[-1]["end"] = round(total_duration, 3)
    scenes_meta[-1]["duration"] = round(scenes_meta[-1]["end"] - scenes_meta[-1]["start"], 3)

    scene_timings = {
        "total_duration": round(total_duration, 3),
        "fps": FPS,
        "intro_duration": round(INTRO_DURATION, 3),
        "outro_duration": round(OUTRO_DURATION, 3),
        "scene_pause": round(scene_pause, 3),
        "speech_rate": rate,
        "voice": VOICE,
        "scenes": scenes_meta,
    }

    # Chunks de legenda: 2 a 4 palavras, sem sobreposição temporal
    captions = build_caption_chunks(synths, voice_starts)

    # Envelope vocal de 30 FPS para o X Falante
    envelope = compute_voice_envelope(narration, total_duration, FPS, SR)

    return narration, scene_timings, captions, envelope


def split_words_into_chunks(words: List[WordTiming]) -> List[List[WordTiming]]:
    """Agrupa palavras em chunks editoriais de 2 a 4 palavras, evitando órfãs."""
    n = len(words)
    if n <= 4:
        return [words] if words else []

    chunks: List[List[WordTiming]] = []
    i = 0
    while i < n:
        remaining = n - i
        if remaining <= 4:
            chunks.append(words[i:])
            break
        if remaining == 5:
            # Prefere 3 + 2 em vez de 4 + 1
            chunks.append(words[i : i + 3])
            chunks.append(words[i + 3 :])
            break

        # Prefere quebrar em final de frase (. ! ?) e depois vírgula/dois-pontos entre 2 e 4 palavras
        chosen = None
        for punct_set in ((".", "!", "?"), (":", ";", ",")):
            for size in (2, 3, 4):
                if i + size > n:
                    continue
                rem_after = n - (i + size)
                if rem_after == 1:
                    continue
                if words[i + size - 1].text.endswith(punct_set):
                    chosen = size
                    break
            if chosen is not None:
                break
        if chosen is None:
            # Sem pontuação próxima: prefere 3 (ou 4 se deixar múltiplo confortável)
            if remaining % 3 == 0:
                chosen = 3
            elif remaining >= 8 and remaining % 4 == 0:
                chosen = 4
            elif remaining - 3 == 1:
                chosen = 2
            else:
                chosen = 3

        chunks.append(words[i : i + chosen])
        i += chosen

    return chunks


def build_caption_chunks(synths: List[SceneSynth], voice_starts: List[float]) -> List[dict]:
    all_chunks: List[dict] = []
    prev_end = 0.0

    for synth, vs in zip(synths, voice_starts):
        abs_words = [
            WordTiming(text=w.text, start=vs + w.start, end=vs + w.end)
            for w in synth.words
        ]
        groups = split_words_into_chunks(abs_words)
        for grp in groups:
            if not grp:
                continue
            w_list: List[dict] = []
            for w in grp:
                ws = round(max(prev_end, w.start), 3)
                we = round(max(ws + 0.02, w.end), 3)
                w_list.append({"text": w.text, "start": ws, "end": we})
                prev_end = we
            all_chunks.append(
                {
                    "start": w_list[0]["start"],
                    "end": w_list[-1]["end"],
                    "scene_id": synth.scene_id,
                    "words": w_list,
                }
            )

    # Auditoria estrita anti-sobreposição
    for i in range(1, len(all_chunks)):
        if all_chunks[i]["start"] < all_chunks[i - 1]["end"]:
            all_chunks[i - 1]["end"] = all_chunks[i]["start"]
            all_chunks[i - 1]["words"][-1]["end"] = min(
                all_chunks[i - 1]["words"][-1]["end"], all_chunks[i - 1]["end"]
            )
    return all_chunks


def format_srt_timestamp(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000.0)))
    hours = ms_total // 3_600_000
    ms_total %= 3_600_000
    minutes = ms_total // 60_000
    ms_total %= 60_000
    secs = ms_total // 1000
    ms = ms_total % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def write_srt(captions: List[dict], path: Path) -> None:
    lines: List[str] = []
    for idx, ch in enumerate(captions, start=1):
        text = " ".join(w["text"] for w in ch["words"])
        s_ts = format_srt_timestamp(ch["start"])
        e_ts = format_srt_timestamp(ch["end"])
        lines.append(f"{idx}\n{s_ts} --> {e_ts}\n{text}\n")
    path.write_text("\n".join(lines), encoding="utf-8")


def compute_voice_envelope(
    narration_mono: np.ndarray, total_duration: float, fps: int = FPS, sr: int = SR
) -> List[float]:
    n_frames = math.ceil(total_duration * fps)
    rms_raw = np.zeros(n_frames, dtype=np.float64)
    samples_per_frame = sr / float(fps)

    for i in range(n_frames):
        s_idx = int(round(i * samples_per_frame))
        e_idx = int(round((i + 1) * samples_per_frame))
        e_idx = min(len(narration_mono), max(s_idx + 1, e_idx))
        if s_idx >= len(narration_mono):
            break
        seg = narration_mono[s_idx:e_idx]
        rms_raw[i] = math.sqrt(float(np.mean(seg * seg)))

    p96 = float(np.percentile(rms_raw, 96)) if rms_raw.size else 1.0
    if p96 < 1e-6:
        p96 = 1.0
    norm = np.clip(rms_raw / p96, 0.0, 1.0)

    # Suavização assimétrica: ataque rápido (0.65), release natural (0.28)
    env: List[float] = []
    cur = 0.0
    for val in norm:
        coeff = 0.65 if val > cur else 0.28
        cur = cur + coeff * (float(val) - cur)
        env.append(round(0.0 if cur < 0.004 else min(1.0, cur), 4))
    return env


# ---------------------------------------------------------------------------
# Etapa 3: Beethoven — 9ª Sinfonia ("Ode à Alegria", Op. 125) em Ré Maior
# ---------------------------------------------------------------------------
# Mapeamento MIDI em Ré Maior (F#, C#)
N = {
    "D1": 26, "G1": 31, "A1": 33, "B1": 35,
    "D2": 38, "E2": 40, "Fs2": 42, "G2": 43, "A2": 45, "B2": 47,
    "Cs3": 49, "D3": 50, "E3": 52, "Fs3": 54, "G3": 55, "A3": 57, "B3": 59,
    "Cs4": 61, "D4": 62, "E4": 64, "Fs4": 66, "G4": 67, "A4": 69, "B4": 71,
    "Cs5": 73, "D5": 74, "E5": 76, "Fs5": 78, "G5": 79, "A5": 81, "B5": 83,
    "Cs6": 85, "D6": 86, "Fs6": 90,
}

# Harmonia clássica por compasso: lista de (beat_offset, dur_beats, chord_root_bass, chord_tones_mid)
CHORD_VOICINGS = {
    "D":   (N["D3"],  [N["D3"], N["Fs3"], N["A3"]]),
    "D/Fs":(N["Fs2"], [N["D3"], N["Fs3"], N["A3"]]),
    "D/A": (N["A2"],  [N["D3"], N["Fs3"], N["A3"]]),
    "A":   (N["A2"],  [N["Cs3"], N["E3"], N["A3"]]),
    "A7":  (N["A2"],  [N["Cs3"], N["E3"], N["G3"]]),
    "Bm":  (N["B2"],  [N["D3"], N["Fs3"], N["B3"]]),
    "Em":  (N["E3"],  [N["E3"], N["G3"], N["B3"]]),
    "G":   (N["G2"],  [N["G3"], N["B3"], N["D4"]]),
    "E7":  (N["E2"],  [N["E3"], N["Gs3"] if "Gs3" in N else 56, N["B3"], N["D4"]]),
}

# Frases canônicas de "Ode à Alegria" (notas relativas a beats de 4/4)
# Cada item: (melodia [(note, beat_offset, dur_beats, accent)], harmonia [(chord, beat_offset, dur_beats)])
PHRASE_A1 = [
    ([("Fs4", 0, 1, 1.0), ("Fs4", 1, 1, 0.88), ("G4", 2, 1, 0.94), ("A4", 3, 1, 1.04)],
     [("D", 0, 4)]),
    ([("A4", 0, 1, 1.02), ("G4", 1, 1, 0.92), ("Fs4", 2, 1, 0.90), ("E4", 3, 1, 0.86)],
     [("D", 0, 1), ("G", 1, 1), ("D/Fs", 2, 1), ("A", 3, 1)]),
    ([("D4", 0, 1, 0.94), ("D4", 1, 1, 0.86), ("E4", 2, 1, 0.92), ("Fs4", 3, 1, 0.98)],
     [("Bm", 0, 2), ("Em", 2, 1), ("D/Fs", 3, 1)]),
    ([("Fs4", 0, 1.5, 1.0), ("E4", 1.5, 0.5, 0.84), ("E4", 2, 2, 0.92)],
     [("D/A", 0, 1.5), ("A", 1.5, 2.5)]),
]

PHRASE_A2 = [
    ([("Fs4", 0, 1, 1.02), ("Fs4", 1, 1, 0.88), ("G4", 2, 1, 0.95), ("A4", 3, 1, 1.06)],
     [("D", 0, 4)]),
    ([("A4", 0, 1, 1.04), ("G4", 1, 1, 0.92), ("Fs4", 2, 1, 0.90), ("E4", 3, 1, 0.88)],
     [("D", 0, 1), ("G", 1, 1), ("D/Fs", 2, 1), ("A7", 3, 1)]),
    ([("D4", 0, 1, 0.95), ("D4", 1, 1, 0.88), ("E4", 2, 1, 0.95), ("Fs4", 3, 1, 1.02)],
     [("Bm", 0, 2), ("Em", 2, 1), ("D/A", 3, 1)]),
    ([("E4", 0, 1.5, 0.98), ("D4", 1.5, 0.5, 0.86), ("D4", 2, 2, 0.96)],
     [("A7", 0, 2), ("D", 2, 2)]),
]

PHRASE_B = [
    ([("E4", 0, 1, 0.96), ("E4", 1, 1, 0.88), ("Fs4", 2, 1, 0.98), ("D4", 3, 1, 0.90)],
     [("A", 0, 2), ("D", 2, 2)]),
    ([("E4", 0, 1, 0.96), ("Fs4", 1, 0.5, 0.86), ("G4", 1.5, 0.5, 0.92), ("Fs4", 2, 1, 1.0), ("D4", 3, 1, 0.90)],
     [("A", 0, 1), ("A7", 1, 1), ("D", 2, 2)]),
    ([("E4", 0, 1, 0.98), ("Fs4", 1, 0.5, 0.88), ("G4", 1.5, 0.5, 0.94), ("Fs4", 2, 1, 1.02), ("E4", 3, 1, 0.92)],
     [("A", 0, 1), ("Em", 1, 1), ("D/A", 2, 1), ("A", 3, 1)]),
    ([("D4", 0, 1, 0.96), ("E4", 1, 1, 0.92), ("A3", 2, 2, 0.88)],
     [("Bm", 0, 1), ("E7", 1, 1), ("A", 2, 2)]),
]

# A2 modificada para preparar a resolução final sem terminar em semibreve morna
PHRASE_A2_FINALE = [
    ([("Fs4", 0, 1, 1.06), ("Fs4", 1, 1, 0.94), ("G4", 2, 1, 1.02), ("A4", 3, 1, 1.12)],
     [("D", 0, 4)]),
    ([("A4", 0, 1, 1.10), ("G4", 1, 1, 0.98), ("Fs4", 2, 1, 0.96), ("E4", 3, 1, 0.94)],
     [("D", 0, 1), ("G", 1, 1), ("D/Fs", 2, 1), ("A7", 3, 1)]),
    ([("D4", 0, 1, 1.04), ("D4", 1, 1, 0.96), ("E4", 2, 1, 1.04), ("Fs4", 3, 1, 1.10)],
     [("Bm", 0, 2), ("G", 2, 1), ("D/A", 3, 1)]),
    ([("E4", 0, 1.5, 1.08), ("D4", 1.5, 0.5, 0.96), ("E4", 2, 1, 1.02), ("Fs4", 3, 1, 1.08)],
     [("A7", 0, 2), ("A7", 2, 2)]),
]


class MidiEventBuilder:
    """Coleta eventos MIDI em tempo absoluto (segundos) e converte para ticks fixos."""

    def __init__(self, ticks_per_beat: int = 480, bpm_ref: float = 120.0):
        self.ppq = ticks_per_beat
        self.tempo_us = mido.bpm2tempo(bpm_ref)
        self.ticks_per_sec = self.ppq * (bpm_ref / 60.0)
        self.events: List[Tuple[int, int, mido.Message]] = []
        self._order = 0

    def _to_tick(self, t_s: float) -> int:
        return max(0, int(round(t_s * self.ticks_per_sec)))

    def add_msg(self, t_s: float, msg: mido.Message, priority: int = 1) -> None:
        self._order += 1
        # priority garante program/CC antes de note_on e note_off antes de note_on no mesmo tick
        self.events.append((self._to_tick(t_s), priority * 1_000_000 + self._order, msg))

    def program_change(self, t_s: float, channel: int, program: int) -> None:
        self.add_msg(t_s, mido.Message("program_change", channel=channel, program=program), priority=0)

    def cc(self, t_s: float, channel: int, control: int, value: int) -> None:
        val = max(0, min(127, int(value)))
        self.add_msg(t_s, mido.Message("control_change", channel=channel, control=control, value=val), priority=0)

    def note(self, t_start: float, t_end: float, channel: int, pitch: int, velocity: int) -> None:
        if t_end <= t_start + 0.015:
            t_end = t_start + 0.02
        p = max(12, min(108, int(pitch)))
        v = max(18, min(127, int(velocity)))
        self.add_msg(t_start, mido.Message("note_on", channel=channel, note=p, velocity=v), priority=2)
        self.add_msg(t_end, mido.Message("note_off", channel=channel, note=p, velocity=0), priority=1)

    def build_track(self, name: str) -> mido.MidiTrack:
        track = mido.MidiTrack()
        track.append(mido.MetaMessage("track_name", name=name, time=0))
        sorted_ev = sorted(self.events, key=lambda x: (x[0], x[1]))
        prev_tick = 0
        for tick, _, msg in sorted_ev:
            delta = max(0, tick - prev_tick)
            track.append(msg.copy(time=delta))
            prev_tick = tick
        track.append(mido.MetaMessage("end_of_track", time=480))
        return track


def _human_t(rng: np.random.Generator, base_t: float, sigma: float = 0.005) -> float:
    return max(0.0, base_t + float(rng.normal(0.0, sigma)))


def _add_bar(
    piano: MidiEventBuilder,
    strings: MidiEventBuilder,
    rng: np.random.Generator,
    bar_start: float,
    bar_dur: float,
    melody_spec: List[Tuple[str, float, float, float]],
    harmony_spec: List[Tuple[str, float, float]],
    style: str,
    base_vel: int,
    octave_shift: int = 0,
) -> None:
    beat_dur = bar_dur / 4.0

    # --- Pedal de sustain (CC64) com troca limpa por mudança harmônica ---
    for chord_name, h_beat, h_dur in harmony_spec:
        c_start = bar_start + h_beat * beat_dur
        c_end = c_start + h_dur * beat_dur
        piano.cc(max(0.0, c_start - 0.018), 0, 64, 0)
        piano.cc(c_start + 0.025, 0, 64, 127)
        # Re-libera ao final de trechos longos para clareza clássica
        if h_dur >= 4.0:
            piano.cc(c_end - 0.022, 0, 64, 0)

    # --- Mão direita: Melodia + vozes de apoio conforme o ato ---
    for note_name, m_beat, m_dur, accent in melody_spec:
        t0 = _human_t(rng, bar_start + m_beat * beat_dur, 0.004)
        dur_s = m_dur * beat_dur
        # Pequena articulação/legato natural de piano
        legato_factor = 0.96 if style != "climax" else 0.99
        t1 = t0 + dur_s * legato_factor
        p = N[note_name] + octave_shift
        vel = int(round(base_vel * accent + float(rng.normal(0, 2.5))))

        if style == "exposition":
            piano.note(t0, t1, 0, p, vel)
            # Leve nota harmônica quente no tempo 1 de cada compasso
            if m_beat == 0:
                piano.note(t0 + 0.008, t1 + beat_dur * 0.6, 0, p - 12 if p >= 66 else p - 5, int(vel * 0.56))

        elif style == "development":
            piano.note(t0, t1, 0, p, vel)
            # Harmonização ágil em terças/sextas nos tempos fortes (1 e 3)
            if m_beat in (0, 2):
                interval = 4 if note_name in ("Fs4", "A4", "D4", "G4") else 3
                piano.note(t0 + 0.006, t1, 0, p - interval, int(vel * 0.68))
            # Brilho sutil na oitava superior no topo das frases
            if note_name in ("A4", "G4") and m_beat in (0, 3):
                piano.note(t0 + 0.004, t1 * 0.999, 0, p + 12, int(vel * 0.55))

        elif style == "climax":
            # Oitavas brilhantes na mão direita!
            piano.note(t0, t1, 0, p, min(118, vel))
            piano.note(_human_t(rng, t0, 0.003), t1, 0, p + 12, min(122, int(vel * 1.03)))
            # Acorde cheio de reforço no tempo 1
            if m_beat == 0:
                chord_name = harmony_spec[0][0]
                _, tones = CHORD_VOICINGS[chord_name]
                for idx_t, tn in enumerate(tones):
                    # Coloca o preenchimento no registro central sem abafar a melodia
                    fill = tn + 12 if tn < 54 else tn
                    if fill < p - 2:
                        piano.note(t0 + 0.005 * idx_t, t0 + beat_dur * 1.85, 0, fill, int(vel * 0.68))

    # --- Mão esquerda: Acompanhamento clássico / arpejos ágeis / baixos oitavados ---
    for chord_name, h_beat, h_dur in harmony_spec:
        bass_p, tones = CHORD_VOICINGS[chord_name]
        c_start = bar_start + h_beat * beat_dur
        n_eighths = max(2, int(round(h_dur * 2.0)))

        if style == "exposition":
            # Acompanhamento clássico em semínimas/colcheias suaves (Alberti/quebrado)
            n_quarters = max(1, int(round(h_dur)))
            pattern = [bass_p, tones[2], tones[1], tones[2]]
            for q in range(n_quarters):
                pt = pattern[q % len(pattern)]
                qt0 = _human_t(rng, c_start + q * beat_dur, 0.005)
                qt1 = qt0 + beat_dur * (1.8 if q == 0 else 0.94)
                lv = int(base_vel * (0.66 if q == 0 else 0.50))
                piano.note(qt0, qt1, 0, pt, lv)

        elif style == "development":
            # Variação ágil em colcheias arpejadas brilhantes (energia Informática & Gastronomia!)
            arp = [bass_p, tones[1], tones[2], tones[1] + 12, tones[2], tones[1]]
            for e in range(n_eighths):
                pt = arp[e % len(arp)]
                if e == 0 and pt > 48:
                    pt = pt - 12
                et0 = _human_t(rng, c_start + e * (beat_dur * 0.5), 0.004)
                et1 = et0 + beat_dur * 0.56
                lv = int(base_vel * (0.72 if e % 2 == 0 else 0.58))
                piano.note(et0, et1, 0, pt, lv)

        elif style == "climax":
            # Baixos oitavados poderosos + arpejo orquestral em semínimas
            low_b = bass_p - 12 if bass_p >= 43 else bass_p
            n_quarters = max(1, int(round(h_dur)))
            for q in range(n_quarters):
                qt0 = _human_t(rng, c_start + q * beat_dur, 0.004)
                qt1 = qt0 + beat_dur * (1.7 if q == 0 else 0.95)
                if q == 0:
                    piano.note(qt0, qt1, 0, low_b, min(114, int(base_vel * 0.90)))
                    piano.note(qt0 + 0.004, qt1, 0, low_b + 12, min(110, int(base_vel * 0.84)))
                elif q % 2 == 1:
                    for tn in tones:
                        piano.note(qt0, qt0 + beat_dur * 0.85, 0, tn, int(base_vel * 0.66))
                else:
                    piano.note(qt0, qt1, 0, low_b + 12, int(base_vel * 0.78))
                    piano.note(qt0 + 0.005, qt1, 0, tones[2], int(base_vel * 0.68))

            # Canal 1: String Ensemble sustentando acordes largos cinematográficos!
            s_t0 = c_start
            s_t1 = c_start + h_dur * beat_dur * 0.985
            strings.note(s_t0, s_t1, 1, low_b + 12, int(base_vel * 0.72))
            for tn in tones:
                # Cordas no registro médio-alto caloroso
                sp = tn + 12 if tn < 55 else tn
                strings.note(s_t0, s_t1, 1, sp, int(base_vel * 0.66))


def compose_beethoven_midi(scene_timings: dict, midi_path: Path) -> dict:
    """
    Compõe o arranjo completo em Ré Maior sincronizado aos marcos exatos
    de `scene_timings.json` (Intro, Cenas 01–03, Cenas 04–07, Cenas 08–10 + Finale).
    """
    rng = np.random.default_rng(1824)  # Ano de estreia da 9ª Sinfonia!
    total_dur = float(scene_timings["total_duration"])
    intro_dur = float(scene_timings["intro_duration"])
    scenes = scene_timings["scenes"]

    t_s04 = float(scenes[3]["start"])   # Início de Informática (Desenvolvimento Rítmico)
    t_s08 = float(scenes[7]["start"])   # Início de Pré-Matrícula (Clímax Triunfal)
    t_s10 = float(scenes[9]["start"])   # Grand Finale
    t_resolve = max(t_s10 + 1.5, float(scenes[9]["voice_end"]) + 0.12)
    t_resolve = min(t_resolve, total_dur - 2.35)

    ppq = 480
    midi = mido.MidiFile(type=1, ticks_per_beat=ppq)

    meta_track = mido.MidiTrack()
    meta_track.append(mido.MetaMessage("track_name", name="Beethoven 9th - Ode to Joy (D Major)", time=0))
    meta_track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(120), time=0))
    meta_track.append(mido.MetaMessage("time_signature", numerator=4, denominator=4, time=0))
    meta_track.append(mido.MetaMessage("key_signature", key="D", time=0))
    meta_track.append(mido.MetaMessage("end_of_track", time=0))
    midi.tracks.append(meta_track)

    piano = MidiEventBuilder(ppq, 120.0)
    strings = MidiEventBuilder(ppq, 120.0)

    # Setup de instrumentos GM
    piano.program_change(0.0, 0, 0)       # Acoustic Grand Piano
    piano.cc(0.0, 0, 7, 114)              # Volume rico do piano
    piano.cc(0.0, 0, 10, 64)              # Centro
    piano.cc(0.0, 0, 11, 118)             # Expressão
    piano.cc(0.0, 0, 91, 48)              # Reverb de sala de concerto

    strings.program_change(0.0, 1, 48)    # String Ensemble 1
    strings.cc(0.0, 1, 7, 56)             # CC7=56 conforme direção musical
    strings.cc(0.0, 1, 10, 64)
    strings.cc(0.0, 1, 11, 0)             # Começa em silêncio (entra apenas no Clímax!)
    strings.cc(0.0, 1, 91, 64)            # Reverb sinfônico suave

    # ------------------------------------------------------------------
    # INTRO (0.0s .. 1.4s): Arpejo majestoso ascendente solo em Ré Maior
    # ------------------------------------------------------------------
    piano.cc(0.02, 0, 64, 127)
    intro_notes = [
        (N["D2"], 0.04, 78),
        (N["A2"], 0.13, 82),
        (N["D3"], 0.22, 86),
        (N["Fs3"], 0.31, 90),
        (N["A3"], 0.41, 94),
        (N["D4"], 0.51, 99),
        (N["Fs4"], 0.62, 104),
        (N["A4"], 0.74, 108),
        (N["D5"], 0.86, 114),
    ]
    for pitch, nt, vel in intro_notes:
        piano.note(nt, intro_dur + 0.05, 0, pitch, vel)
    # Brilho final agudo sutil antes da entrada da voz
    piano.note(0.98, intro_dur - 0.02, 0, N["Fs5"], 94)
    piano.cc(intro_dur - 0.02, 0, 64, 0)

    # ------------------------------------------------------------------
    # Estrutura sinfônica contínua de 36 compassos (tempo coeso ~121–128 BPM!)
    #   Ato I  (12c): A1 + A2 + B          — Exposição clássica (solo piano)
    #   Ato II (12c): A1 + B + A2          — Desenvolvimento ágil em colcheias
    #   Ponte  ( 4c): B (oitava acima)     — Crescendo & entrada das cordas
    #   Ato III( 8c): A1_climax + A2_final — Oitavas triunfais + cordas -> Ré Maior!
    # ------------------------------------------------------------------
    sections = [
        ("exposition",  PHRASE_A1 + PHRASE_A2 + PHRASE_B, 1.00, 0,  78, 86),
        ("development", PHRASE_A1 + PHRASE_B + PHRASE_A2, 0.985, 0, 84, 94),
        ("development", PHRASE_B,                         1.00, 12, 92, 98),
        ("climax",      PHRASE_A1 + PHRASE_A2_FINALE,     1.035, 0, 98, 112),
    ]
    # Calcula duração de compasso base para que os 36 compassos fechem EXATAMENTE em t_resolve
    weighted_bars = sum(len(bars) * w_mult for _, bars, w_mult, _, _, _ in sections)
    body_dur = max(20.0, t_resolve - intro_dur)
    # Adiciona leve ritardando (peso extra no último compasso)
    rit_extra = 0.22
    base_bar_dur = body_dur / (weighted_bars + rit_extra)

    bar_cursor = intro_dur
    strings_swell_start = None
    act_bpms: List[float] = []
    total_bars_written = 0

    for sec_idx, (style, bars, w_mult, oct_sh, vel_a, vel_b) in enumerate(sections):
        n_b = len(bars)
        sec_bar_dur = base_bar_dur * w_mult
        sec_bpm = 60.0 * 4.0 / sec_bar_dur
        if sec_idx in (0, 1, 3):
            act_bpms.append(round(sec_bpm, 1))

        # Swell expressivo das cordas entrando com grandeza na ponte rumo ao clímax
        if sec_idx == 2:
            strings_swell_start = bar_cursor
            for step in range(24):
                frac = step / 23.0
                strings.cc(strings_swell_start + frac * (n_b * sec_bar_dur * 0.95), 1, 11, int(round(14 + frac * 94)))

        for idx, (mel, harm) in enumerate(bars):
            dur_this = sec_bar_dur
            if sec_idx == 3 and idx == n_b - 1:
                dur_this = sec_bar_dur + rit_extra * base_bar_dur
            # Garante fechamento exato do último compasso em t_resolve
            if sec_idx == 3 and idx == n_b - 1:
                dur_this = max(1.0, t_resolve - bar_cursor)
            dyn = int(round(vel_a + (vel_b - vel_a) * (idx / max(1, n_b - 1))))
            _add_bar(piano, strings, rng, bar_cursor, dur_this, mel, harm, style, dyn, octave_shift=oct_sh)
            # Na ponte (sec_idx == 2), adiciona cama quente de cordas já preparando o clímax!
            if sec_idx == 2:
                beat_d = dur_this / 4.0
                for c_name, h_beat, h_dur in harm:
                    b_p, tones = CHORD_VOICINGS[c_name]
                    st0 = bar_cursor + h_beat * beat_d
                    st1 = st0 + h_dur * beat_d * 0.98
                    strings.note(st0, st1, 1, b_p + 12 if b_p < 48 else b_p, 62)
                    for tn in tones:
                        strings.note(st0, st1, 1, tn + 12 if tn < 55 else tn, 58)
            bar_cursor += dur_this
            total_bars_written += 1

    act1_bpm, act2_bpm, act3_bpm = act_bpms[0], act_bpms[1], act_bpms[2]

    # ------------------------------------------------------------------
    # ACORDE FINAL TRIUNFAL EM RÉ MAIOR (t_resolve .. total_dur)
    # ------------------------------------------------------------------
    piano.cc(t_resolve - 0.02, 0, 64, 0)
    piano.cc(t_resolve + 0.02, 0, 64, 127)
    end_hold = total_dur - 0.15

    final_piano_chord = [
        (N["D2"], 0.00, 116),
        (N["A2"], 0.02, 108),
        (N["D3"], 0.04, 114),
        (N["Fs3"], 0.07, 102),
        (N["A3"], 0.10, 104),
        (N["D4"], 0.13, 112),
        (N["Fs4"], 0.16, 114),
        (N["A4"], 0.19, 112),
        (N["D5"], 0.22, 118),
        (N["Fs5"], 0.26, 112),
        (N["D6"], 0.30, 106),
    ]
    for pitch, offset, vel in final_piano_chord:
        piano.note(t_resolve + offset, end_hold, 0, pitch, vel)

    # Cordas quentes resolvendo juntas com decrescendo expressivo natural
    final_strings = [N["D3"], N["A3"], N["D4"], N["Fs4"], N["A4"], N["D5"]]
    for sp in final_strings:
        strings.note(t_resolve, end_hold, 1, sp, 96)

    fade_start = t_resolve + 0.9
    fade_len = max(0.5, total_dur - fade_start - 0.08)
    for step in range(18):
        frac = step / 17.0
        val = int(round(108 * (1.0 - frac ** 1.3)))
        strings.cc(fade_start + frac * fade_len, 1, 11, val)

    piano.cc(total_dur - 0.08, 0, 64, 0)

    midi.tracks.append(piano.build_track("Acoustic Grand Piano"))
    midi.tracks.append(strings.build_track("String Ensemble"))
    midi.save(str(midi_path))

    return {
        "act1_bpm": act1_bpm,
        "act2_bpm": act2_bpm,
        "act3_bpm": act3_bpm,
        "resolve_time": round(t_resolve, 3),
        "total_bars": total_bars_written,
        "strings_swell_start": round(strings_swell_start, 3) if strings_swell_start else None,
    }


def render_midi_with_fluidsynth(midi_path: Path, raw_wav_path: Path, total_duration: float) -> np.ndarray:
    if not SOUNDFONT_PATH.exists():
        raise FileNotFoundError(f"SoundFont não encontrado: {SOUNDFONT_PATH}")

    run_cmd(
        [
            "fluidsynth",
            "-ni",
            str(SOUNDFONT_PATH),
            str(midi_path),
            "-F",
            str(raw_wav_path),
            "-r",
            str(SR),
        ]
    )

    bgm = read_wav_stereo_float(raw_wav_path, SR)
    target_n = int(round(total_duration * SR))

    if len(bgm) < target_n:
        pad = np.zeros((target_n - len(bgm), 2), dtype=np.float64)
        bgm = np.vstack([bgm, pad])
    elif len(bgm) > target_n:
        bgm = bgm[:target_n].copy()

    # Compressão RMS suave e transparente (estilo masterização de piano clássico)
    # para equilibrar Ato I e Clímax sem distorção harmônica.
    win = int(0.120 * SR)
    kernel = np.ones(win) / win
    power = np.mean(bgm * bgm, axis=1)
    env_rms = np.sqrt(np.convolve(power, kernel, mode="same") + 1e-12)
    env_db = 20.0 * np.log10(np.maximum(env_rms, 1e-6))
    thresh_db = -24.0
    ratio = 2.4
    over_db = np.maximum(0.0, env_db - thresh_db)
    gr_db = over_db * (1.0 - 1.0 / ratio)
    gain_lin = 10.0 ** (-gr_db / 20.0)
    bgm = bgm * gain_lin[:, None]

    # Fade-out natural de 1.7s no final (sem corte seco) + micro fade-in de 15ms
    fi = min(int(0.015 * SR), len(bgm) // 4)
    if fi > 1:
        bgm[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
    fo = min(int(1.7 * SR), len(bgm) // 4)
    if fo > 1:
        curve = 0.5 + 0.5 * np.cos(np.linspace(0.0, math.pi, fo))
        bgm[-fo:] *= curve[:, None]

    # Normaliza pico da BGM para -1.2 dBFS (piano rico, dinâmico e sem clipar!)
    peak = float(np.max(np.abs(bgm)))
    if peak > 1e-6:
        target_peak = 10 ** (-1.2 / 20.0)
        bgm *= target_peak / peak

    # Sobrescreve bgm_raw.wav com duração e nível exatos (48 kHz stereo PCM16)
    write_wav_pcm16(raw_wav_path, bgm, SR)
    return bgm


# ---------------------------------------------------------------------------
# Etapa 4: SFX Procedurais (NumPy / SciPy, 48 kHz stereo)
# ---------------------------------------------------------------------------
def _mix_in(dest: np.ndarray, clip: np.ndarray, start_s: float, gain: float = 1.0) -> None:
    s_idx = int(round(start_s * SR))
    if s_idx >= len(dest) or clip.size == 0:
        return
    c_start = 0
    if s_idx < 0:
        c_start = -s_idx
        s_idx = 0
    e_idx = min(len(dest), s_idx + (len(clip) - c_start))
    if e_idx <= s_idx:
        return
    seg = clip[c_start : c_start + (e_idx - s_idx)]
    dest[s_idx:e_idx] += seg * gain


def make_whoosh(rng: np.random.Generator, kind: str = "slash_wipe", dur_s: float = 0.42) -> np.ndarray:
    n = int(round(dur_s * SR))
    noise = rng.normal(0.0, 1.0, n)
    # Filtra em duas bandas com envelope deslizante (crossfade low->mid->high)
    sos_low = butter(3, [220 / (SR * 0.5), 750 / (SR * 0.5)], btype="bandpass", output="sos")
    sos_mid = butter(3, [650 / (SR * 0.5), 1850 / (SR * 0.5)], btype="bandpass", output="sos")
    sos_hi = butter(3, [1500 / (SR * 0.5), 4200 / (SR * 0.5)], btype="bandpass", output="sos")

    b_low = sosfilt(sos_low, noise)
    b_mid = sosfilt(sos_mid, noise)
    b_hi = sosfilt(sos_hi, noise)

    u = np.linspace(0.0, 1.0, n)
    w_low = np.clip(1.0 - 2.2 * u, 0.0, 1.0)
    w_mid = np.sin(math.pi * u) ** 1.4
    w_hi = np.clip(2.0 * (u - 0.35), 0.0, 1.0) * (1.0 - u) * 2.2
    swept = b_low * w_low + b_mid * w_mid + b_hi * w_hi

    env = np.sin(math.pi * u) ** 2.0
    mono = swept * env
    pk = float(np.max(np.abs(mono)))
    if pk > 1e-6:
        mono /= pk

    if kind == "flash_pink":
        t = np.arange(n) / SR
        ping = np.sin(2.0 * math.pi * 1174.66 * t) * np.exp(-t * 14.0) * 0.32  # D6 brilho
        mono = np.clip(mono * 0.8 + ping, -1.0, 1.0)
        pan = np.linspace(0.42, 0.58, n)
    elif kind == "zoom_pull":
        pan = np.linspace(0.50, 0.50, n)
        mono *= 0.90
    elif kind == "split_reveal":
        pan = 0.5 + 0.25 * np.sin(2.0 * math.pi * u)
    else:  # slash_wipe
        pan = np.linspace(0.20, 0.80, n)

    left = mono * np.cos(pan * math.pi * 0.5)
    right = mono * np.sin(pan * math.pi * 0.5)
    return np.column_stack([left, right]) * 0.65


def make_pop(freq_start: float = 980.0, freq_end: float = 1620.0, dur_s: float = 0.075) -> np.ndarray:
    n = int(round(dur_s * SR))
    t = np.arange(n) / SR
    u = t / dur_s
    # Sweep suave de frequência (plucked marimba / UI pop)
    inst_freq = freq_start + (freq_end - freq_start) * (u ** 0.55)
    phase = 2.0 * math.pi * np.cumsum(inst_freq) / SR
    sig = (np.sin(phase) + 0.25 * np.sin(2.0 * phase)) * np.sin(math.pi * np.minimum(1.0, u * 6.0)) * np.exp(-t * 42.0)
    pk = float(np.max(np.abs(sig)))
    if pk > 1e-6:
        sig /= pk
    return np.column_stack([sig, sig]) * 0.48


def make_riser(rng: np.random.Generator, dur_s: float = 2.0) -> np.ndarray:
    n = int(round(dur_s * SR))
    t = np.arange(n) / SR
    u = t / dur_s
    noise = rng.normal(0.0, 1.0, n)
    sos_a = butter(3, [260 / (SR * 0.5), 1100 / (SR * 0.5)], btype="bandpass", output="sos")
    sos_b = butter(3, [1100 / (SR * 0.5), 5200 / (SR * 0.5)], btype="bandpass", output="sos")
    n_lo = sosfilt(sos_a, noise)
    n_hi = sosfilt(sos_b, noise)
    air = n_lo * (1.0 - u) + n_hi * (u ** 1.3)

    # Shimmer harmônico ascendente em Ré maior (D4, A4, D5)
    shimmer = (
        np.sin(2.0 * math.pi * (293.66 * (1.0 + 0.015 * u)) * t) * 0.20
        + np.sin(2.0 * math.pi * 440.0 * t) * 0.16
        + np.sin(2.0 * math.pi * 587.33 * t) * 0.14
    )
    env = (u ** 2.6) * np.minimum(1.0, (1.0 - u) * 35.0)
    left = (air * 0.55 + shimmer * 0.45) * env
    right = (np.roll(air, 48) * 0.55 + shimmer * 0.45) * env
    out = np.column_stack([left, right])
    pk = float(np.max(np.abs(out)))
    if pk > 1e-6:
        out /= pk
    return out * 0.72


def make_finale_impact_chime(dur_s: float = 2.0) -> np.ndarray:
    n = int(round(dur_s * SR))
    t = np.arange(n) / SR
    # Impacto grave suave (sub-thump elegante)
    sub_f = 98.0 * np.exp(-t * 9.0) + 42.0
    sub_phase = 2.0 * math.pi * np.cumsum(sub_f) / SR
    sub = np.sin(sub_phase) * np.exp(-t * 7.5) * np.minimum(1.0, t / 0.012) * 0.70

    # Chime luminoso em Ré Maior (D5, F#5, A5, D6)
    chime_notes = [(587.33, 0.22, 2.2), (739.99, 0.18, 2.5), (880.00, 0.16, 2.8), (1174.66, 0.14, 3.2)]
    chime_l = np.zeros(n, dtype=np.float64)
    chime_r = np.zeros(n, dtype=np.float64)
    for idx, (f, amp, decay) in enumerate(chime_notes):
        delay = idx * 0.018
        mask = np.maximum(0.0, t - delay)
        active = (t >= delay).astype(np.float64)
        tone = (np.sin(2.0 * math.pi * f * mask) + 0.18 * np.sin(4.0 * math.pi * f * mask)) * np.exp(-mask * decay) * active * amp
        pan = 0.35 + 0.30 * (idx / max(1, len(chime_notes) - 1))
        chime_l += tone * math.cos(pan * math.pi * 0.5)
        chime_r += tone * math.sin(pan * math.pi * 0.5)

    out = np.column_stack([sub + chime_l, sub + chime_r])
    pk = float(np.max(np.abs(out)))
    if pk > 1e-6:
        out /= pk
    return out * 0.85


def generate_sfx_track(storyboard: dict, scene_timings: dict, total_duration: float) -> np.ndarray:
    rng = np.random.default_rng(2027)
    n_total = int(round(total_duration * SR))
    sfx = np.zeros((n_total, 2), dtype=np.float64)

    sb_scenes = storyboard["scenes"]
    t_scenes = scene_timings["scenes"]

    # Whoosh suave em cada transição de cena
    for i in range(1, len(t_scenes)):
        kind = sb_scenes[i].get("transition", "slash_wipe")
        wh = make_whoosh(rng, kind=kind, dur_s=0.42)
        _mix_in(sfx, wh, float(t_scenes[i]["start"]) - 0.19, gain=0.72)

    # Pops agudos sutis para os cards de disciplinas nas cenas 04..07
    scale_freqs = [880.0, 987.77, 1174.66, 1318.51, 1479.98]  # A5..F#6 pentatônica D
    for i in (3, 4, 5, 6):
        sc_t = t_scenes[i]
        cards = sb_scenes[i].get("cards", [])
        if not cards:
            continue
        vs = float(sc_t["voice_start"])
        ve = float(sc_t["voice_end"])
        span = max(0.5, ve - vs - 0.5)
        for c_idx in range(len(cards)):
            pop_t = vs + 0.35 + (c_idx / max(1, len(cards))) * span
            f0 = scale_freqs[c_idx % len(scale_freqs)]
            _mix_in(sfx, make_pop(f0 * 0.78, f0 * 1.15, 0.070), pop_t, gain=0.52)

    # Riser crescendo antes do Grand Finale (scene_10) + impact/chime na entrada
    finale_start = float(t_scenes[9]["start"])
    _mix_in(sfx, make_riser(rng, dur_s=2.0), finale_start - 2.0, gain=0.68)
    _mix_in(sfx, make_finale_impact_chime(dur_s=2.0), finale_start - 0.02, gain=0.78)

    # Pequeno sparkle suave na abertura (0.86s, junto do topo D5 do arpejo do piano)
    _mix_in(sfx, make_pop(1174.66 * 0.9, 1174.66 * 1.0, 0.14), 0.86, gain=0.22)

    pk = float(np.max(np.abs(sfx)))
    if pk > 0.95:
        sfx *= 0.95 / pk
    write_wav_pcm16(SFX_WAV, sfx, SR)
    return sfx


# ---------------------------------------------------------------------------
# Etapa 5: Auto-Ducking dinâmico + Masterização EBU R128 (-14 LUFS)
# ---------------------------------------------------------------------------
def compute_ducking_gain(
    narration_mono: np.ndarray,
    total_duration: float,
    full_gain: float = 0.52,
    duck_gain: float = 0.16,
) -> np.ndarray:
    """
    Gera curva de ganho em precisão de amostra:
      - ~0.52 na abertura solo, pausas entre cenas e outro final
      - ~0.16 durante a fala (~ -10.2 dB de redução suave!)
    Com lookahead de 120 ms e release suave de ~420 ms.
    """
    n_total = len(narration_mono)
    ctrl_hz = 100
    block = max(1, SR // ctrl_hz)  # 10 ms
    n_ctrl = math.ceil(n_total / block)
    rms = np.zeros(n_ctrl, dtype=np.float64)
    for i in range(n_ctrl):
        seg = narration_mono[i * block : min(n_total, (i + 1) * block)]
        rms[i] = math.sqrt(float(np.mean(seg * seg))) if seg.size else 0.0

    # Atividade vocal binária com hold curto para não "bombejar" entre sílabas
    active_thresh = max(10 ** (-40.0 / 20.0), float(np.percentile(rms, 92)) * 0.07)
    is_speech = (rms >= active_thresh).astype(np.float64)

    # Dilatação com lookahead (120 ms antes) + hold (180 ms depois)
    lookahead = int(0.12 * ctrl_hz)
    hold = int(0.18 * ctrl_hz)
    dilated = np.zeros_like(is_speech)
    active_idx = np.where(is_speech > 0.5)[0]
    for idx in active_idx:
        s_i = max(0, idx - lookahead)
        e_i = min(n_ctrl, idx + hold + 1)
        dilated[s_i:e_i] = 1.0

    # Suavização exponencial (ataque rápido ~85 ms, release elegante ~440 ms)
    target = full_gain + (duck_gain - full_gain) * dilated
    smooth = np.zeros_like(target)
    cur = full_gain
    a_down = 1.0 - math.exp(-1.0 / (0.085 * ctrl_hz))
    a_up = 1.0 - math.exp(-1.0 / (0.440 * ctrl_hz))
    for i, tv in enumerate(target):
        coeff = a_down if tv < cur else a_up
        cur += coeff * (tv - cur)
        smooth[i] = cur

    # Garante abertura solo cheia no início antes do ducking natural
    t_ctrl = (np.arange(n_ctrl) + 0.5) / ctrl_hz
    t_samp = np.arange(n_total) / float(SR)
    gain_fullres = np.interp(t_samp, t_ctrl, smooth)
    return np.clip(gain_fullres, duck_gain, full_gain)


def master_ebu_r128(premaster_wav: Path, master_wav: Path) -> Tuple[dict, dict]:
    """
    Aplica masterização EBU R128 em 2 passes via ffmpeg loudnorm
    (I=-14, TP=-1.5, LRA=11) e depois valida com ebur128.
    """
    pass1 = run_cmd(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(premaster_wav),
            "-af",
            "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
            "-f",
            "null",
            "-",
        ]
    )
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", pass1.stderr, flags=re.DOTALL)
    if not m:
        raise RuntimeError(f"Falha ao ler JSON do loudnorm pass 1:\n{pass1.stderr[-800:]}")
    stats_p1 = json.loads(m.group(0))

    filter_p2 = (
        f"loudnorm=I=-14:TP=-1.5:LRA=11:"
        f"measured_I={stats_p1['input_i']}:"
        f"measured_TP={stats_p1['input_tp']}:"
        f"measured_LRA={stats_p1['input_lra']}:"
        f"measured_thresh={stats_p1['input_thresh']}:"
        f"offset={stats_p1['target_offset']}:"
        f"linear=true:print_format=json"
    )
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(premaster_wav),
            "-af",
            filter_p2,
            "-ar",
            str(SR),
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(master_wav),
        ]
    )

    # Medição final independente via ebur128
    ebur_proc = run_cmd(
        [
            "ffmpeg",
            "-i",
            str(master_wav),
            "-filter_complex",
            "ebur128=peak=true",
            "-f",
            "null",
            "-",
        ]
    )
    ebur_tail = ebur_proc.stderr.split("Summary:")[-1] if "Summary:" in ebur_proc.stderr else ebur_proc.stderr[-600:]
    parsed_ebur: Dict[str, str] = {}
    for key, pat in [
        ("integrated_lufs", r"I:\s*([-\d.]+)\s*LUFS"),
        ("threshold_lufs", r"Threshold:\s*([-\d.]+)\s*LUFS"),
        ("lra_lu", r"LRA:\s*([-\d.]+)\s*LU"),
        ("true_peak_dbfs", r"Peak:\s*([-\d.]+)\s*dBFS"),
    ]:
        mm = re.search(pat, ebur_tail)
        if mm:
            parsed_ebur[key] = mm.group(1)

    return stats_p1, parsed_ebur


# ---------------------------------------------------------------------------
# Execução principal
# ---------------------------------------------------------------------------
def main() -> None:
    ensure_dirs()
    storyboard = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
    scenes = storyboard["scenes"]

    # 1. Síntese PT-BR com ajuste automático de rate para alvo 62–78s (ideal ~66–74s)
    chosen_rate, scene_pause, synths = choose_optimal_rate_and_synth(scenes)

    # 2. Linha do tempo, narração completa, legendas, SRT e voice envelope
    narration_mono, scene_timings, captions, envelope = build_narration_and_metadata(
        synths, scene_pause=scene_pause, rate=chosen_rate
    )
    total_duration = float(scene_timings["total_duration"])

    write_wav_pcm16(NARRATION_WAV, narration_mono, SR)
    SCENE_TIMINGS_JSON.write_text(json.dumps(scene_timings, indent=2, ensure_ascii=False), encoding="utf-8")
    CAPTIONS_JSON.write_text(json.dumps(captions, indent=2, ensure_ascii=False), encoding="utf-8")
    VOICE_ENVELOPE_JSON.write_text(json.dumps(envelope), encoding="utf-8")
    write_srt(captions, SRT_PATH)

    # 3. Composição MIDI e renderização Beethoven 9ª (FluidR3_GM.sf2)
    print(f"[BGM] Compondo 9ª Sinfonia de Beethoven (Ré Maior) para {total_duration:.2f}s...")
    music_info = compose_beethoven_midi(scene_timings, MIDI_PATH)
    print(f"[BGM] Renderizando via FluidSynth ({SOUNDFONT_PATH.name})...")
    bgm_stereo = render_midi_with_fluidsynth(MIDI_PATH, BGM_RAW_WAV, total_duration)

    # 4. Efeitos sonoros procedurais
    print("[SFX] Gerando trilha procedural de transições, pops, riser e chime...")
    sfx_stereo = generate_sfx_track(storyboard, scene_timings, total_duration)

    # 5. Mixagem com auto-ducking dinâmico e masterização EBU R128
    print("[MIX] Aplicando auto-ducking suave (0.52 <-> 0.16) e mixando...")
    duck_curve = compute_ducking_gain(narration_mono, total_duration, full_gain=0.52, duck_gain=0.16)
    narr_stereo = np.column_stack([narration_mono, narration_mono])
    bgm_ducked = bgm_stereo * duck_curve[:, None]

    mix = narr_stereo + bgm_ducked + sfx_stereo * 0.28
    mix_peak = float(np.max(np.abs(mix)))
    if mix_peak > 0.96:
        mix *= 0.96 / mix_peak
    write_wav_pcm16(PREMASTER_WAV, mix, SR)

    print("[MASTER] Masterizando em 2 passes EBU R128 (-14 LUFS / -1.5 dBTP / LRA 11)...")
    stats_p1, ebur_final = master_ebu_r128(PREMASTER_WAV, MASTER_WAV)
    master_stereo = read_wav_stereo_float(MASTER_WAV, SR)

    # Verificações finais e relatório auditável
    expected_env_len = math.ceil(total_duration * FPS)
    narr_stats = audio_stats(narration_mono)
    bgm_stats = audio_stats(bgm_stereo)
    bgm_duck_stats = audio_stats(bgm_ducked)
    sfx_stats = audio_stats(sfx_stereo)
    master_stats = audio_stats(master_stereo)

    timing_methods = {sc["id"]: sc["timing_method"] for sc in scene_timings["scenes"]}
    report = {
        "total_duration": total_duration,
        "speech_rate": chosen_rate,
        "scene_pause": scene_pause,
        "intro_duration": INTRO_DURATION,
        "outro_duration": OUTRO_DURATION,
        "caption_chunks": len(captions),
        "voice_envelope_samples": len(envelope),
        "expected_envelope_samples": expected_env_len,
        "music_info": music_info,
        "timing_methods": timing_methods,
        "levels": {
            "narration_full": narr_stats,
            "bgm_raw": bgm_stats,
            "bgm_ducked": bgm_duck_stats,
            "sfx_track": sfx_stats,
            "master_audio": master_stats,
        },
        "loudnorm_pass1": stats_p1,
        "ebur128_final": ebur_final,
    }
    AUDIO_REPORT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n" + "=" * 72)
    print("RELATÓRIO DE ÁUDIO — MAESTRO HEITOR 9ª (IFRN CAMPUS TOUROS 2027.1)")
    print("=" * 72)
    print(f"Duração total final : {total_duration:.3f}s  (faixa exigida: 62.0s..78.0s)")
    print(f"Voz / Taxa / Pausa  : {VOICE} | rate={chosen_rate} | pausa={scene_pause:.3f}s")
    print(f"Intro / Outro       : {INTRO_DURATION:.2f}s (piano solo) / {OUTRO_DURATION:.2f}s (acorde final)")
    print(f"Arranjo Beethoven   : {music_info['total_bars']} compassos | BPM atos={music_info['act1_bpm']}/{music_info['act2_bpm']}/{music_info['act3_bpm']} | acorde final em {music_info['resolve_time']}s")
    print(f"Chunks de legenda   : {len(captions)} (2–4 palavras, sem sobreposição)")
    print(f"Voice envelope      : {len(envelope)} amostras (esperado {expected_env_len} @ 30 FPS)")
    print("-" * 72)
    print("CENAS (start..end | duração visual | fala voice_start..voice_end | método):")
    for sc in scene_timings["scenes"]:
        print(
            f"  {sc['id']}: {sc['start']:6.3f}..{sc['end']:6.3f}s ({sc['duration']:5.2f}s) | "
            f"fala {sc['voice_start']:6.3f}..{sc['voice_end']:6.3f}s | {sc['timing_method']}"
        )
    print("-" * 72)
    print(f"Narração full  : RMS {narr_stats['rms_dbfs']:6.2f} dBFS | Peak {narr_stats['peak_dbfs']:6.2f} dBFS")
    print(f"BGM Beethoven  : RMS {bgm_stats['rms_dbfs']:6.2f} dBFS | Peak {bgm_stats['peak_dbfs']:6.2f} dBFS")
    print(f"BGM c/ ducking : RMS {bgm_duck_stats['rms_dbfs']:6.2f} dBFS | Peak {bgm_duck_stats['peak_dbfs']:6.2f} dBFS")
    print(f"SFX procedural : RMS {sfx_stats['rms_dbfs']:6.2f} dBFS | Peak {sfx_stats['peak_dbfs']:6.2f} dBFS")
    print(f"Master final   : RMS {master_stats['rms_dbfs']:6.2f} dBFS | Peak {master_stats['peak_dbfs']:6.2f} dBFS")
    print(f"EBU R128 final : {ebur_final}")
    print("=" * 72)


if __name__ == "__main__":
    main()
