import flet as ft

from puripuly_heart.ui.fonts import font_for_language


def history_caption(text: str, language: str | None, size: float, color: str, ruby) -> ft.Control:
    family = font_for_language(language)
    if not ruby:
        return ft.Text(text, size=size, color=color, font_family=family)
    reading_size = max(15, size * 0.75)
    rows: list[list[ft.Control]] = [[]]
    for segment in ruby:
        units = (
            [(segment.text, segment.reading)]
            if segment.reading
            else [(char, "") for char in segment.text]
        )
        for base, reading in units:
            if base in {"\n", "\r"}:
                if base == "\n":
                    rows.append([])
                continue
            rows[-1].append(
                ft.Column(
                    [
                        ft.Text(base, size=size, color=color, font_family=family),
                        ft.Text(
                            reading or " ",
                            size=reading_size,
                            color=color,
                            font_family=family,
                        ),
                    ],
                    spacing=0,
                    tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                )
            )
    return ft.Column(
        [ft.Row(cells, wrap=True, spacing=0, run_spacing=4) for cells in rows],
        spacing=4,
        tight=True,
    )
