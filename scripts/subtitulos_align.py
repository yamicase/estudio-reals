"""Alineación de subtítulos con guion original (modo voz) y glosario/initial_prompt (modo camara)."""

from __future__ import annotations

import difflib
import json
import re
import unicodedata
from pathlib import Path

from proyecto import ROOT_DIR

DEFAULT_GLOSARIO_PATH = ROOT_DIR / "glosario.json"

_LEADING_PUNCT_RE = re.compile(r"^([¿¡\"'(\[]+)(.*)$")
_TRAILING_PUNCT_RE = re.compile(r"^(.*?)([,.;:?!\"')\]…]+)$")


def strip_accents(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def normalize_token(token: str) -> str:
    """Normaliza un token para comparación robusta (sin tildes, minúsculas, sin puntuación)."""
    clean = strip_accents(token.lower())
    return re.sub(r"[^a-z0-9]+", "", clean)


def normalize_phrase_tokens(text: str) -> list[str]:
    """Divide una frase en sub-tokens alfanuméricos normalizados (maneja guiones, apóstrofes y puntos)."""
    clean = strip_accents(text.lower())
    return [tok for tok in re.split(r"[^a-z0-9]+", clean) if tok]


def split_punctuation(token: str) -> tuple[str, str, str]:
    """Separa puntuación inicial y final preservando puntos internos como Next.js o .env.local."""
    lead = ""
    trail = ""
    core = token
    m_lead = _LEADING_PUNCT_RE.match(core)
    if m_lead:
        lead, core = m_lead.group(1), m_lead.group(2)
    m_trail = _TRAILING_PUNCT_RE.match(core)
    if m_trail and m_trail.group(1):
        core, trail = m_trail.group(1), m_trail.group(2)
    return lead, core, trail


def load_glossary(
    project_dir: Path | None = None,
    extra_glossary: Path | None = None,
    root_dir: Path = ROOT_DIR,
) -> dict:
    """Carga y combina glosario global (raíz), glosario del proyecto y glosario explícito CLI."""
    candidates: list[Path] = [root_dir / "glosario.json"]
    if project_dir is not None:
        candidates.append(project_dir / "glosario.json")
    if extra_glossary is not None:
        candidates.append(extra_glossary)

    fuentes: list[str] = []
    prompts: list[str] = []
    terminos_seen: set[str] = set()
    terminos: list[str] = []
    reemplazos: dict[str, str] = {}

    seen_paths: set[Path] = set()
    for path in candidates:
        if not path.is_file():
            continue
        resolved = path.resolve()
        if resolved in seen_paths:
            continue
        seen_paths.add(resolved)

        data = json.loads(resolved.read_text(encoding="utf-8"))
        fuentes.append(str(resolved))

        ip = str(data.get("initial_prompt", "")).strip()
        if ip:
            prompts.append(ip)

        for term in data.get("terminos", []):
            t = str(term).strip()
            key = t.lower()
            if t and key not in terminos_seen:
                terminos_seen.add(key)
                terminos.append(t)

        for src, dst in (data.get("reemplazos") or {}).items():
            s = str(src).strip()
            d = str(dst).strip()
            if s and d:
                reemplazos[s] = d

    return {
        "fuentes": fuentes,
        "initial_prompt": " ".join(prompts).strip(),
        "terminos": terminos,
        "reemplazos": reemplazos,
    }


def build_initial_prompt(
    glossary: dict | None = None,
    custom_prompt: str | None = None,
    max_chars: int = 800,
) -> str | None:
    """Construye el initial_prompt para Whisper a partir de glosario.json y/o prompt manual."""
    parts: list[str] = []
    if custom_prompt and custom_prompt.strip():
        parts.append(custom_prompt.strip())

    if glossary:
        base_prompt = str(glossary.get("initial_prompt", "")).strip()
        if base_prompt:
            parts.append(base_prompt)

        joined_lower = " ".join(parts).lower()
        missing_terms = [
            t for t in glossary.get("terminos", []) if t.lower() not in joined_lower
        ]
        if missing_terms:
            parts.append("Términos clave: " + ", ".join(missing_terms) + ".")

    combined = " ".join(p for p in parts if p).strip()
    if not combined:
        return None
    if len(combined) > max_chars:
        combined = combined[: max_chars - 1].rsplit(" ", 1)[0].rstrip(",;") + "."
    return combined


def _distribute_span(
    tokens: list[str],
    span_start: float,
    span_end: float,
    probability: float = 1.0,
) -> list[dict]:
    """Reparte un rango temporal [span_start, span_end] entre uno o más tokens según su longitud."""
    if not tokens:
        return []
    start = max(0.0, float(span_start))
    min_total = 0.04 * len(tokens)
    end = max(start + min_total, float(span_end))
    total_dur = end - start

    weights = [max(2, len(tok)) for tok in tokens]
    weight_sum = sum(weights)
    out: list[dict] = []
    cur = start
    for idx, (tok, w) in enumerate(zip(tokens, weights)):
        nxt = end if idx == len(tokens) - 1 else cur + total_dur * (w / weight_sum)
        out.append(
            {
                "word": tok,
                "start": round(cur, 3),
                "end": round(max(cur + 0.02, nxt), 3),
                "probability": round(float(probability), 3),
            }
        )
        cur = nxt
    return out


def _enforce_monotonic_words(words: list[dict], total_duration: float) -> list[dict]:
    """Garantiza tiempos crecientes y acotados dentro de [0, total_duration]."""
    if not words:
        return []
    dur_cap = max(float(total_duration), float(words[-1]["end"]))
    cleaned: list[dict] = []
    prev_end = 0.0
    for idx, w in enumerate(words):
        s = max(prev_end, float(w["start"]))
        e = max(s + 0.03, float(w["end"]))
        if dur_cap > 0 and e > dur_cap:
            e = dur_cap
            s = min(s, max(prev_end, e - 0.03))
        item = dict(w)
        item["start"] = round(s, 3)
        item["end"] = round(max(s + 0.01, e), 3)
        cleaned.append(item)
        prev_end = item["end"]
        # Evitar superar dur_cap cuando quedan palabras
        if idx + 1 < len(words) and prev_end >= dur_cap:
            prev_end = max(0.0, dur_cap - 0.02)
    return cleaned


def apply_glossary_to_words(
    words: list[dict],
    glossary: dict | None,
    total_duration: float = 0.0,
) -> tuple[list[dict], list[dict]]:
    """Aplica reemplazos (mono/multi-palabra) y capitalización canónica del glosario preservando tiempos."""
    if not words or not glossary:
        return [dict(w) for w in words], []

    # Expandir palabras con guiones/apóstrofes a unidades internas para detectar frases como "su pa-base" -> ["su", "pa", "base"]
    # mientras se preserva el mapa al índice original de word.
    reemplazos_raw: dict[str, str] = glossary.get("reemplazos") or {}
    rules: list[tuple[list[str], str]] = []
    for src, dst in reemplazos_raw.items():
        seq = normalize_phrase_tokens(src)
        if seq:
            rules.append((seq, dst))
    # Más largas primero para evitar coincidencias parciales prematuras
    rules.sort(key=lambda item: len(item[0]), reverse=True)

    # Mapa de capitalización canónica para términos individuales
    term_map: dict[str, str] = {}
    for term in glossary.get("terminos", []):
        if " " not in term:
            k = normalize_token(term)
            if k:
                term_map[k] = term

    # Pre-calcular sub-tokens normalizados de cada palabra de Whisper
    word_subtokens = [normalize_phrase_tokens(w["word"]) for w in words]

    result: list[dict] = []
    corrections: list[dict] = []
    i = 0
    n = len(words)

    while i < n:
        matched = False
        # Intentar coincidencia de reglas que empiecen en la palabra i cubriendo 1..k palabras completas
        for pattern_seq, replacement in rules:
            acc: list[str] = []
            j = i
            while j < n and len(acc) < len(pattern_seq):
                acc.extend(word_subtokens[j])
                j += 1
            if acc == pattern_seq:
                span_words = words[i:j]
                lead, _, _ = split_punctuation(span_words[0]["word"])
                _, _, trail = split_punctuation(span_words[-1]["word"])
                rep_tokens = replacement.split()
                if rep_tokens:
                    rep_tokens[0] = f"{lead}{rep_tokens[0]}"
                    rep_tokens[-1] = f"{rep_tokens[-1]}{trail}"

                orig_text = " ".join(w["word"] for w in span_words)
                new_text = " ".join(rep_tokens)
                avg_prob = sum(float(w.get("probability", 1.0)) for w in span_words) / len(span_words)
                span_start = float(span_words[0]["start"])
                span_end = float(span_words[-1]["end"])

                result.extend(_distribute_span(rep_tokens, span_start, span_end, probability=avg_prob))
                if orig_text != new_text:
                    corrections.append(
                        {
                            "tipo": "reemplazo_glosario",
                            "antes": orig_text,
                            "despues": new_text,
                            "start": round(span_start, 3),
                            "end": round(span_end, 3),
                        }
                    )
                i = j
                matched = True
                break

        if matched:
            continue

        # Si no hubo regla de reemplazo, aplicar capitalización canónica de `terminos`
        w = dict(words[i])
        lead, core, trail = split_punctuation(w["word"])
        norm_core = normalize_token(core)
        if norm_core in term_map:
            canonical = f"{lead}{term_map[norm_core]}{trail}"
            if canonical != w["word"]:
                corrections.append(
                    {
                        "tipo": "termino_glosario",
                        "antes": w["word"],
                        "despues": canonical,
                        "start": round(float(w["start"]), 3),
                        "end": round(float(w["end"]), 3),
                    }
                )
                w["word"] = canonical
        result.append(w)
        i += 1

    dur = total_duration or (float(words[-1]["end"]) if words else 0.0)
    return _enforce_monotonic_words(result, dur), corrections


def align_script_with_whisper_words(
    script_text: str,
    whisper_words: list[dict],
    total_duration: float,
) -> tuple[list[dict], dict]:
    """Alinea las palabras exactas del guion original (modo voz) sobre los tiempos de Whisper.

    Preserva la ortografía exacta del guion (términos técnicos, siglas, signos) y hereda
    los timestamps reales medidos por Whisper, incluso cuando Whisper parte o fusiona palabras.
    """
    orig_tokens = [tok for tok in script_text.strip().split() if tok]
    if not orig_tokens:
        return [dict(w) for w in whisper_words], {
            "alineado": False,
            "motivo": "guion_vacio",
            "palabras_guion": 0,
            "palabras_whisper": len(whisper_words),
            "palabras_ajustadas": 0,
        }

    if not whisper_words:
        distributed = _distribute_span(orig_tokens, 0.0, max(0.5, float(total_duration)))
        return distributed, {
            "alineado": True,
            "palabras_guion": len(orig_tokens),
            "palabras_whisper": 0,
            "palabras_ajustadas": len(orig_tokens),
        }

    norm_orig = [normalize_token(t) for t in orig_tokens]
    norm_wh = [normalize_token(w["word"]) for w in whisper_words]

    matcher = difflib.SequenceMatcher(None, norm_orig, norm_wh, autojunk=False)
    raw_opcodes = matcher.get_opcodes()

    # Fusionar pares adyacentes delete+insert o insert+delete en un bloque replace
    opcodes: list[tuple[str, int, int, int, int]] = []
    idx = 0
    while idx < len(raw_opcodes):
        tag, i1, i2, j1, j2 = raw_opcodes[idx]
        if idx + 1 < len(raw_opcodes):
            ntag, ni1, ni2, nj1, nj2 = raw_opcodes[idx + 1]
            if {tag, ntag} == {"delete", "insert"}:
                opcodes.append(("replace", min(i1, ni1), max(i2, ni2), min(j1, nj1), max(j2, nj2)))
                idx += 2
                continue
        opcodes.append((tag, i1, i2, j1, j2))
        idx += 1

    # Primera pasada: asignar tiempos exactos a bloques 'equal' y 'replace', marcar 'delete' como pendientes
    aligned_slots: list[dict | None] = [None] * len(orig_tokens)
    adjusted_count = 0
    equal_count = 0

    for tag, i1, i2, j1, j2 in opcodes:
        if tag == "equal":
            for offset in range(i2 - i1):
                o_idx = i1 + offset
                w = whisper_words[j1 + offset]
                orig_tok = orig_tokens[o_idx]
                if orig_tok != w["word"]:
                    adjusted_count += 1
                equal_count += 1
                aligned_slots[o_idx] = {
                    "word": orig_tok,
                    "start": round(float(w["start"]), 3),
                    "end": round(float(w["end"]), 3),
                    "probability": round(float(w.get("probability", 1.0)), 3),
                }
        elif tag == "replace":
            span_start = float(whisper_words[j1]["start"])
            span_end = float(whisper_words[j2 - 1]["end"])
            avg_prob = sum(float(w.get("probability", 0.9)) for w in whisper_words[j1:j2]) / (j2 - j1)
            dist = _distribute_span(orig_tokens[i1:i2], span_start, span_end, probability=avg_prob)
            for offset, item in enumerate(dist):
                aligned_slots[i1 + offset] = item
                adjusted_count += 1
        elif tag == "delete":
            # Se rellenan en la segunda pasada entre anclas vecinas
            adjusted_count += i2 - i1
        # 'insert': palabras extra de Whisper no existen en el guion original

    # Segunda pasada: interpolar cualquier tramo 'delete' entre las anclas vecinas
    k = 0
    n_orig = len(orig_tokens)
    dur_total = max(float(total_duration), float(whisper_words[-1]["end"]))
    while k < n_orig:
        if aligned_slots[k] is not None:
            k += 1
            continue
        k_end = k
        while k_end < n_orig and aligned_slots[k_end] is None:
            k_end += 1

        prev_anchor = aligned_slots[k - 1] if k > 0 else None
        next_anchor = aligned_slots[k_end] if k_end < n_orig else None

        gap_start = float(prev_anchor["end"]) if prev_anchor else 0.0
        gap_end = float(next_anchor["start"]) if next_anchor else dur_total
        if gap_end <= gap_start + 0.04 * (k_end - k):
            gap_end = min(dur_total, gap_start + 0.18 * (k_end - k))

        dist = _distribute_span(orig_tokens[k:k_end], gap_start, gap_end, probability=0.85)
        for offset, item in enumerate(dist):
            aligned_slots[k + offset] = item
        k = k_end

    final_words = _enforce_monotonic_words([s for s in aligned_slots if s is not None], dur_total)
    stats = {
        "alineado": True,
        "palabras_guion": len(orig_tokens),
        "palabras_whisper": len(whisper_words),
        "palabras_coincidentes_exactas": equal_count,
        "palabras_ajustadas": adjusted_count,
    }
    return final_words, stats


def rebuild_segments_from_words(words: list[dict], max_gap: float = 0.8) -> list[dict]:
    """Reconstruye segmentos coherentes (por puntuación de frase o pausa) a partir de palabras alineadas."""
    if not words:
        return []
    segments: list[dict] = []
    buf: list[dict] = []

    def flush() -> None:
        if not buf:
            return
        segments.append(
            {
                "id": len(segments) + 1,
                "start": round(float(buf[0]["start"]), 3),
                "end": round(float(buf[-1]["end"]), 3),
                "text": " ".join(w["word"] for w in buf),
                "words": list(buf),
            }
        )
        buf.clear()

    for w in words:
        if buf:
            gap = float(w["start"]) - float(buf[-1]["end"])
            prev_end_sent = buf[-1]["word"].endswith((".", "!", "?"))
            if prev_end_sent or gap >= max_gap:
                flush()
        buf.append(w)
    flush()
    return segments
