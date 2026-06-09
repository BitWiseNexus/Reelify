"""
Reelify — Automated Video Shorts Generator & Auto-Captioner
CLI entry point.

Usage:
  python main.py generate <youtube_url> [OPTIONS]
  python main.py --help
"""

import json
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import print as rprint

console = Console()


def _banner():
    console.print(
        Panel.fit(
            "[bold magenta]Reelify[/bold magenta]  "
            "[dim]Automated Video Shorts Generator[/dim]",
            border_style="magenta",
        )
    )


@click.group()
def cli():
    """Reelify — turn any YouTube video into viral short-form clips."""
    pass


@cli.command()
@click.argument("url")
@click.option("--skip-download", is_flag=True, help="Use existing temp/raw_video.mp4")
@click.option("--skip-transcribe", is_flag=True, help="Use existing data/transcript.json")
@click.option("--skip-analyze", is_flag=True, help="Use existing data/segments.json")
@click.option("--no-captions", is_flag=True, help="Skip caption rendering")
@click.option("--no-crop", is_flag=True, help="Skip 9:16 face-crop (output landscape)")
@click.option(
    "--provider",
    default=None,
    type=click.Choice(["gemini", "groq"]),
    help="Override LLM provider from config.yaml",
)
@click.option(
    "--model-size",
    default=None,
    help="Whisper model size override (tiny/base/small/medium/large-v3)",
)
@click.option("--max-segments", default=None, type=int, help="Max clips to generate")
@click.option("--clean-temp", is_flag=True, help="Delete temp files after completion")
def generate(
    url,
    skip_download,
    skip_transcribe,
    skip_analyze,
    no_captions,
    no_crop,
    provider,
    model_size,
    max_segments,
    clean_temp,
):
    """
    Full pipeline: download > transcribe > analyze > crop > caption > output.

    URL is a YouTube video URL (or any yt-dlp-supported URL).
    """
    _banner()

    # ── Lazy imports (keep startup fast) ─────────────────────────────────────
    from src.utils.file_manager import ensure_dirs, clean_temp as _clean_temp
    from src.utils.config import get_config
    from src.utils.logger import get_logger

    log = get_logger("reelify")
    ensure_dirs()

    config = get_config()

    # Apply CLI overrides to config
    if provider:
        config["llm"]["provider"] = provider
    if model_size:
        config["whisper"]["model_size"] = model_size
    if max_segments:
        config["llm"]["max_segments"] = max_segments

    # ── Step 1: Download ──────────────────────────────────────────────────────
    if not skip_download:
        from src.ingestion.downloader import download, get_video_metadata
        log.info("[bold]Step 1/5:[/bold] Fetching video metadata…")
        try:
            meta = get_video_metadata(url)
            _print_metadata(meta)
        except Exception as e:
            log.warning(f"Metadata fetch failed (non-fatal): {e}")

        log.info("[bold]Step 1/5:[/bold] Downloading video & audio…")
        video_path, audio_path = download(url)
    else:
        from src.utils.file_manager import temp_path
        video_path = temp_path("raw_video.mp4")
        audio_path = temp_path("raw_audio.m4a")
        log.info("[yellow]Skipping download — using existing files.[/yellow]")

    # ── Step 2: Transcribe ────────────────────────────────────────────────────
    if not skip_transcribe:
        from src.transcription.transcriber import transcribe
        log.info("[bold]Step 2/5:[/bold] Transcribing audio…")
        transcript = transcribe(audio_path)
    else:
        from src.transcription.transcriber import load_transcript
        transcript = load_transcript()
        log.info("[yellow]Skipping transcription — using existing transcript.[/yellow]")

    # ── Step 3: LLM Segment Analysis ─────────────────────────────────────────
    if not skip_analyze:
        from src.analysis.segment_picker import pick_segments
        log.info("[bold]Step 3/5:[/bold] Analyzing transcript for viral segments…")
        segments = pick_segments(transcript)
    else:
        from src.analysis.segment_picker import load_segments
        segments = load_segments()
        # Re-attach words from transcript
        words = transcript.get("words", [])
        for seg in segments:
            if "words" not in seg or not seg["words"]:
                seg["words"] = [
                    w for w in words
                    if w["start"] >= seg["start"] and w["end"] <= seg["end"]
                ]
        log.info("[yellow]Skipping analysis — using existing segments.[/yellow]")

    _print_segments(segments)

    # ── Steps 4+5: Per-segment crop & caption ────────────────────────────────
    output_files = []
    for seg in segments:
        i = seg["index"]
        log.info(
            f"\n[bold magenta]━━ Segment {i}: {seg['title']} "
            f"[{seg['start']:.1f}s → {seg['end']:.1f}s] ━━[/bold magenta]"
        )

        # 4a. Extract clip
        from src.processing.clipper import extract_clip
        log.info(f"[bold]Step 4/5:[/bold] Extracting clip {i}…")
        clip_path = extract_clip(video_path, seg["start"], seg["end"], i)

        # 4b. Face-track & crop to 9:16
        if not no_crop:
            from src.processing.cropper import crop_to_916
            log.info(f"[bold]Step 4/5:[/bold] Face-tracking & cropping clip {i}…")
            clip_path = crop_to_916(clip_path, i)

        # 5. Render captions
        if not no_captions:
            from src.captions.renderer import render_captions
            log.info(f"[bold]Step 5/5:[/bold] Rendering captions for clip {i}…")
            final_path = render_captions(clip_path, seg, i)
        else:
            from src.utils.file_manager import output_path
            import shutil
            final_path = output_path(f"reel_{i}.mp4")
            shutil.copy(clip_path, final_path)

        output_files.append(final_path)

    # ── Cleanup ───────────────────────────────────────────────────────────────
    if clean_temp:
        _clean_temp()
        log.info("Temp files cleaned.")

    # ── Summary ───────────────────────────────────────────────────────────────
    _print_summary(output_files, segments)


@cli.command()
def info():
    """Show current config and environment status."""
    _banner()
    from src.utils.config import get_config
    import os, shutil

    config = get_config()

    console.print("\n[bold]Config:[/bold]")
    console.print_json(json.dumps(config, indent=2))

    console.print("\n[bold]Environment:[/bold]")
    ffmpeg_ok = shutil.which("ffmpeg") is not None
    ytdlp_ok = shutil.which("yt-dlp") is not None
    gemini_key = bool(os.getenv("GEMINI_API_KEY", "").strip().replace("your_gemini_api_key_here", ""))
    groq_key = bool(os.getenv("GROQ_API_KEY", "").strip().replace("your_groq_api_key_here", ""))

    status = {
        "ffmpeg": "ok" if ffmpeg_ok else "MISSING (install FFmpeg and add to PATH)",
        "yt-dlp": "ok" if ytdlp_ok else "MISSING (pip install yt-dlp)",
        "GEMINI_API_KEY": "ok - set" if gemini_key else "MISSING - not set",
        "GROQ_API_KEY": "ok - set" if groq_key else "MISSING - not set",
    }
    for k, v in status.items():
        color = "green" if v.startswith("ok") else "red"
        console.print(f"  [{color}]{v}[/{color}]  {k}")


def _print_metadata(meta: dict):
    console.print(
        f"\n[bold]Video:[/bold] {meta['title']}\n"
        f"[dim]Duration: {meta['duration']}s  |  Views: {meta['view_count']:,}  |  "
        f"By: {meta['uploader']}[/dim]\n"
    )


def _print_segments(segments: list[dict]):
    table = Table(title="Identified Segments", show_lines=True)
    table.add_column("#", style="dim", width=4)
    table.add_column("Title", style="bold")
    table.add_column("Start", justify="right")
    table.add_column("End", justify="right")
    table.add_column("Dur", justify="right")
    table.add_column("Score", justify="right", style="yellow")

    for s in segments:
        table.add_row(
            str(s["index"]),
            s["title"],
            f"{s['start']:.1f}s",
            f"{s['end']:.1f}s",
            f"{s['duration']:.1f}s",
            f"{s['score']:.1f}",
        )
    console.print(table)


def _print_summary(output_files: list[Path], segments: list[dict]):
    console.print(
        Panel.fit(
            f"[bold green]Done![/bold green]  "
            f"{len(output_files)} reel(s) generated in [cyan]output/[/cyan]",
            border_style="green",
        )
    )
    for f, seg in zip(output_files, segments):
        console.print(f"  [cyan]{f.name}[/cyan]  [dim]{seg['title']}[/dim]")


if __name__ == "__main__":
    cli()
