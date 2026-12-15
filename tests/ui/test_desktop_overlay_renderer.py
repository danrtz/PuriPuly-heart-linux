from __future__ import annotations

from dataclasses import replace

import flet as ft

from puripuly_heart.core.overlay.furigana import japanese_readings
from puripuly_heart.core.overlay.protocol import (
    OverlayPresentationBlock,
    OverlayPresentationSnapshot,
)
from puripuly_heart.ui import desktop_overlay


def _block(
    block_id: str,
    *,
    channel: str,
    block_variant: str,
    appearance_seq: int,
    primary_text: str,
    secondary_text: str = "",
    secondary_enabled: bool = False,
    primary_language: str | None = None,
    secondary_language: str | None = None,
    speaker_style: str | None = None,
) -> OverlayPresentationBlock:
    return OverlayPresentationBlock(
        id=block_id,
        occupant_key=f"{channel}:{block_id}",
        appearance_seq=appearance_seq,
        channel=channel,  # type: ignore[arg-type]
        block_variant=block_variant,  # type: ignore[arg-type]
        primary_text=primary_text,
        secondary_text=secondary_text,
        secondary_enabled=secondary_enabled,
        primary_language=primary_language,
        secondary_language=secondary_language,
        speaker_style=speaker_style,  # type: ignore[arg-type]
    )


def test_full_desktop_captions_fit_both_languages_with_the_same_size():
    japanese = "日本語の文章を最後まで読みます。" * 10
    english = ("This longer translated caption includes the whole sentence. " * 7).strip()
    block = replace(
        _block(
            "synthetic",
            channel="peer",
            block_variant="finalized",
            appearance_seq=1,
            primary_text=english,
            secondary_text=japanese,
            secondary_enabled=True,
            primary_language="en",
            secondary_language="ja",
        ),
        secondary_ruby=japanese_readings(japanese, "ja"),
    )
    plan = desktop_overlay.fit_full_caption_text(
        desktop_overlay.build_desktop_caption_plan(
            OverlayPresentationSnapshot(blocks=[block]), window_width=1344, window_height=336
        )
    )
    first, second = plan.lines
    assert {first.text, second.text} == {english, japanese}
    assert first.show_full_text and second.show_full_text
    assert first.font_size == second.font_size > 12
    assert plan.primary_region_height + plan.secondary_region_height <= (
        plan.slot_height - 2 * plan.padding_vertical
    )


def _walk_control_tree(control: object) -> list[object]:
    seen: list[object] = [control]
    for attr in ("content", "leading", "trailing"):
        child = getattr(control, attr, None)
        if child is not None:
            seen.extend(_walk_control_tree(child))
    children = getattr(control, "controls", None)
    if isinstance(children, list | tuple):
        for child in children:
            seen.extend(_walk_control_tree(child))
    return seen


def _caption_text_control(control: object, text: str) -> ft.Text:
    for item in _walk_control_tree(control):
        if isinstance(item, ft.Text) and item.value == text:
            return item
    raise AssertionError(f"caption text control not found: {text}")


def test_furigana_remains_readable_and_inside_both_caption_regions() -> None:
    from puripuly_heart.core.overlay.furigana import japanese_readings

    block = _block(
        "ruby",
        channel="peer",
        block_variant="finalized",
        appearance_seq=1,
        primary_text="今日は東京で食べる。",
        secondary_text="日本語を勉強しています。",
        primary_language="ja",
        secondary_language="ja",
        secondary_enabled=True,
    )
    block = replace(
        block,
        primary_ruby=japanese_readings(block.primary_text, "ja"),
        secondary_ruby=japanese_readings(block.secondary_text, "ja"),
    )
    plan = desktop_overlay.build_desktop_caption_plan(
        OverlayPresentationSnapshot(revision=1, blocks=[block])
    )
    surface = desktop_overlay.build_desktop_caption_surface(plan)
    readings = [_caption_text_control(surface, reading) for reading in ("きょう", "にほん")]
    assert readings[0].size >= 19
    assert readings[1].size >= 12
    for cell in _walk_control_tree(surface):
        if isinstance(cell, ft.Column) and len(cell.controls) == 2:
            base, ruby = cell.controls
            if (
                isinstance(base, ft.Container)
                and isinstance(ruby, ft.Container)
                and isinstance(base.content, ft.Text)
                and isinstance(ruby.content, ft.Text)
            ):
                assert base.height + ruby.height <= base.content.size * 1.81
                assert ruby.content.size >= base.content.size * 0.7


def test_retained_surface_swaps_upstream_readings_for_plain_text():
    from puripuly_heart.core.readings import ReadingAnnotation, ReadingSpan
    from puripuly_heart.ui.desktop_overlay_surface import renderer

    block = _block(
        "guide",
        channel="peer",
        block_variant="finalized",
        appearance_seq=1,
        primary_text="Tokyo",
        secondary_text="東京",
        secondary_enabled=True,
        primary_language="en",
        secondary_language="ja",
    )
    guide = ReadingAnnotation("東京", (ReadingSpan(0, 2, "東京", "とうきょう", "ja", "furigana"),))

    def plan(item):
        return renderer.fit_full_caption_text(
            renderer.build_desktop_caption_plan(OverlayPresentationSnapshot(blocks=[item]))
        )

    model = renderer._build_retained_desktop_caption_surface(
        ft,
        plan(replace(block, secondary_readings=guide)),
        empty_lock_label="Lock",
        on_empty_lock=None,
        preview=False,
    )
    assert _caption_text_control(model.root, "とうきょう").visible
    renderer._apply_retained_desktop_caption_plan(ft, model, plan(block), empty_lock_label="Lock")
    assert _caption_text_control(model.root, "東京").visible
    assert not any(
        isinstance(item, ft.Text) and item.value == "とうきょう"
        for item in _walk_control_tree(model.root)
    )
