use std::ffi::{c_char, c_int, c_void, CString};
use std::sync::{Arc, Once};

use cairo::{Context, Format, ImageSurface, LineJoin, Operator};
use pango::{
    Alignment, AttrInt, AttrList, EllipsizeMode, FontDescription, Language, Layout, Weight,
    WrapMode, SCALE,
};

use super::{prepare_layout_for_render, style_bucket_source_counts, RenderedFrame, TextureHandle};
use crate::renderer::cache::BoundedLruCache;
use crate::renderer::font_resolver::{
    runtime_bundled_font_dirs, FontLanguageBucket, FontSource, FontWeight, TextStyleKey,
};
use crate::renderer::layout::CaptionLayoutPolicy;
use crate::renderer::types::*;

#[link(name = "fontconfig")]
unsafe extern "C" {
    fn FcConfigAppFontAddDir(config: *mut c_void, dir: *const c_char) -> c_int;
}

static REGISTER_FONTS: Once = Once::new();

#[derive(Clone, PartialEq, Eq, Hash)]
struct LayoutKey {
    text: String,
    language: Option<String>,
    font_size: u32,
    width: u32,
    line_height: u32,
    lines: usize,
}

pub(super) struct LinuxCaptionRenderer {
    surface: ImageSurface,
    context: Context,
    cache: BoundedLruCache<LayoutKey, Layout>,
    previous: Option<ResolvedFrameLayout>,
    last_blocks: Option<(
        Vec<CaptionBlock>,
        CaptionPresentation,
        Option<CaptionDebugOverlay>,
    )>,
    pixels: Arc<Vec<u8>>,
}

impl LinuxCaptionRenderer {
    pub(super) fn new() -> Result<Self, CaptionRenderError> {
        REGISTER_FONTS.call_once(|| {
            if let Ok(directories) = runtime_bundled_font_dirs() {
                for directory in directories.into_iter().filter(|path| path.is_dir()) {
                    if let Ok(path) = CString::new(directory.as_os_str().as_encoded_bytes()) {
                        unsafe { FcConfigAppFontAddDir(std::ptr::null_mut(), path.as_ptr()) };
                    }
                }
            }
        });
        let surface = ImageSurface::create(
            Format::ARgb32,
            DEFAULT_SURFACE_WIDTH_PX as i32,
            DEFAULT_SURFACE_HEIGHT_PX as i32,
        )
        .map_err(draw_error)?;
        let context = Context::new(&surface).map_err(draw_error)?;
        Ok(Self {
            surface,
            context,
            cache: BoundedLruCache::with_capacity(64),
            previous: None,
            last_blocks: None,
            pixels: Arc::new(Vec::new()),
        })
    }

    fn layout(
        &mut self,
        text: &str,
        language: Option<&str>,
        font_size: f32,
        width: f32,
        line_height: f32,
        lines: usize,
    ) -> Layout {
        let key = LayoutKey {
            text: text.into(),
            language: language.map(str::to_owned),
            font_size: font_size.to_bits(),
            width: width.to_bits(),
            line_height: line_height.to_bits(),
            lines,
        };
        if let Some(layout) = self.cache.get(&key) {
            return layout.clone();
        }
        let layout = pangocairo::functions::create_layout(&self.context);
        let mut font = FontDescription::new();
        font.set_family(family(language, text));
        font.set_weight(Weight::Semibold);
        font.set_absolute_size(font_size as f64 * SCALE as f64);
        layout.set_font_description(Some(&font));
        layout
            .context()
            .set_language(language.map(Language::from_string).as_ref());
        layout.set_text(&text.replace(['\n', '\r'], " "));
        layout.set_width(if width <= 0.0 {
            -1
        } else {
            (width * SCALE as f32) as i32
        });
        layout.set_height((line_height * lines as f32 * SCALE as f32).round() as i32);
        layout.set_wrap(WrapMode::WordChar);
        layout.set_ellipsize(EllipsizeMode::End);
        layout.set_alignment(Alignment::Center);
        let attributes = AttrList::new();
        attributes.insert(AttrInt::new_line_height_absolute(
            (line_height * SCALE as f32) as i32,
        ));
        layout.set_attributes(Some(&attributes));
        self.cache.insert(key, layout.clone());
        layout
    }

    fn draw_ruby(
        &mut self,
        segments: &[crate::state::RubySegment],
        size: f32,
        width: f32,
        line_height: f32,
        max_lines: usize,
        y: f32,
        color: (f32, f32, f32, f32),
    ) -> Result<bool, CaptionRenderError> {
        let size = size.min(line_height / 1.8);
        let mut rows: Vec<Vec<(Layout, Option<Layout>, f32)>> = vec![Vec::new()];
        let mut row_width = 0.0;
        let mut truncated = false;
        for segment in segments {
            let units: Vec<_> = if segment.reading.is_empty() {
                segment
                    .text
                    .chars()
                    .map(|ch| (ch.to_string(), String::new()))
                    .collect()
            } else {
                vec![(segment.text.clone(), segment.reading.clone())]
            };
            for (text, reading) in units {
                let base = self.layout(&text, Some("ja"), size, 0.0, size * 1.02, 1);
                let ruby = if reading.is_empty() {
                    None
                } else {
                    Some(self.layout(&reading, Some("ja"), size * 0.72, 0.0, size * 0.76, 1))
                };
                let unit_width = (base.pixel_size().0 as f32)
                    .max(ruby.as_ref().map_or(0.0, |l| l.pixel_size().0 as f32))
                    + size * 0.04;
                if row_width + unit_width > width && !rows.last().unwrap().is_empty() {
                    if rows.len() == max_lines {
                        truncated = true;
                        break;
                    }
                    rows.push(Vec::new());
                    row_width = 0.0;
                }
                rows.last_mut().unwrap().push((base, ruby, unit_width));
                row_width += unit_width;
            }
            if truncated {
                break;
            }
        }
        if truncated {
            let ellipsis = self.layout("…", Some("ja"), size, 0.0, size * 1.2, 1);
            if let Some(row) = rows.last_mut() {
                row.pop();
                row.push((ellipsis, None, size));
            }
        }
        for (index, row) in rows.iter().enumerate() {
            let total: f32 = row.iter().map(|item| item.2).sum();
            let row_scale = (width / total.max(1.0)).min(1.0);
            self.context.save().map_err(draw_error)?;
            self.context.translate(
                ((width - total * row_scale) / 2.0) as f64,
                (y + index as f32 * line_height) as f64,
            );
            self.context.scale(row_scale as f64, 1.0);
            let mut x = 0.0;
            for (base, ruby, unit_width) in row {
                self.context.save().map_err(draw_error)?;
                self.context.translate(
                    (x + (unit_width - base.pixel_size().0 as f32) / 2.0) as f64,
                    0.0,
                );
                draw_layout(&self.context, base, 0.0, color)?;
                self.context.restore().map_err(draw_error)?;
                if let Some(ruby) = ruby {
                    self.context.save().map_err(draw_error)?;
                    self.context.translate(
                        (x + (unit_width - ruby.pixel_size().0 as f32) / 2.0) as f64,
                        0.0,
                    );
                    draw_layout(&self.context, ruby, size * 1.04, color)?;
                    self.context.restore().map_err(draw_error)?;
                }
                x += unit_width;
            }
            self.context.restore().map_err(draw_error)?;
        }
        Ok(truncated)
    }

    fn draw_replies(
        &mut self,
        rows: &[[String; 3]],
        width: f64,
        height: f64,
        two_turns: bool,
    ) -> Result<(), CaptionRenderError> {
        let gap = width * 0.008;
        let h = height * if two_turns { 0.35 } else { 0.42 };
        let mut count = rows.len();
        let minimum = (h * 0.115) as f32;
        while count > 1 {
            let room = (width - gap * (count + 1) as f64) * 0.89 / count as f64;
            if rows[..count].iter().flatten().filter(|s| !s.is_empty()).all(|line| {
                let layout = self.layout(line, None, minimum, -1.0, minimum * 1.35, 1);
                f64::from(layout.pixel_extents().0.width()) <= room
            }) {
                break;
            }
            count -= 1;
        }
        let rows = &rows[..count];
        let w = (width - gap * (count + 1) as f64) / count as f64;
        let top = height * 0.975 - h;
        let radius = h * 0.14;
        let ctx = self.context.clone();
        for (i, row) in rows.iter().enumerate() {
            let (r, g, b) = [(1.0, 0.67, 0.76), (0.55, 0.89, 0.87), (0.78, 0.71, 1.0)][i];
            let left = gap + (w + gap) * i as f64;
            ctx.new_sub_path();
            for (x, y, quarter) in [(w-radius, radius, -1), (w-radius, h-radius, 0),
                                    (radius, h-radius, 1), (radius, radius, 2)] {
                let start = quarter as f64 * std::f64::consts::FRAC_PI_2;
                ctx.arc(left+x, top+y, radius, start, start+std::f64::consts::FRAC_PI_2);
            }
            ctx.close_path();
            ctx.set_source_rgba(0.12, 0.106, 0.165, 0.95);
            ctx.fill_preserve().map_err(draw_error)?;
            ctx.set_source_rgba(r, g, b, 0.55);
            ctx.set_line_width(h / 90.0);
            ctx.stroke().map_err(draw_error)?;
            let levels = if row[1].is_empty() { [0.34, 0.0, 0.70] } else { [0.225, 0.53, 0.791] };
            for (line, text) in row.iter().enumerate() {
                if text.is_empty() { continue; }
                let size = h * [0.246, 0.16, 0.181][line];
                let label = self.layout(text, None, size as f32, -1.0, (size*1.35) as f32, 1);
                let (ink, _) = label.pixel_extents();
                let fit = (w * 0.89 / ink.width().max(1) as f64).min(1.0);
                ctx.save().map_err(draw_error)?;
                ctx.translate(left + w * 0.5, top + h * levels[line]);
                ctx.scale(fit, fit);
                ctx.move_to(-ink.x() as f64 - ink.width() as f64 / 2.0,
                            -ink.y() as f64 - ink.height() as f64 / 2.0);
                let color = [(1.0, 0.98, 0.99), (r, g, b), (0.90, 0.87, 0.94)][line];
                ctx.set_source_rgb(color.0, color.1, color.2);
                pangocairo::functions::show_layout(&ctx, &label);
                ctx.restore().map_err(draw_error)?;
            }
        }
        Ok(())
    }

    pub(super) fn render(
        &mut self,
        policy: &CaptionLayoutPolicy,
        presentation: &CaptionPresentation,
        blocks: Vec<CaptionBlock>,
        width: u32,
        height: u32,
        debug_overlay: Option<CaptionDebugOverlay>,
    ) -> Result<RenderedFrame, CaptionRenderError> {
        let mut blocks = blocks;
        for block in &mut blocks {
            for (spans, ruby) in [
                (&block.readings.primary_readings, &mut block.primary_ruby),
                (&block.readings.secondary_readings, &mut block.secondary_ruby),
            ] {
                if let Some(spans) = spans.as_deref().filter(|s| s.iter().any(|span| span.reading.is_some())) {
                    *ruby = spans.iter().map(|span| crate::state::RubySegment {
                        text: span.text.clone(),
                        reading: span.reading.clone().unwrap_or_default(),
                    }).collect();
                }
            }
        }
        let input = (blocks.clone(), presentation.clone(), debug_overlay.clone());
        if self.last_blocks.as_ref() == Some(&input) {
            return Ok(self.frame(self.previous.as_ref().unwrap().clone(), debug_overlay));
        }
        self.context.set_operator(Operator::Clear);
        self.context.paint().map_err(draw_error)?;
        self.context.set_operator(Operator::Over);
        let mut resolved =
            policy.resolve_blocks_for_presentation(blocks.clone(), width, height, presentation);
        let scale = presentation.text_scale.max(0.1);
        let replies = blocks.iter().rev().find(|b| !b.readings.reply_options.is_empty());
        if replies.is_some() {
            self.context.save().map_err(draw_error)?;
            if blocks.len() > 1 {
                self.context.translate(width as f64 * 0.19, 0.0);
                self.context.scale(0.62, 0.62);
            } else if let Some(block) = resolved.visible_blocks.first() {
                self.context.translate(0.0, -f64::from(block.bounds.top_px));
            }
        }
        for (source, block) in blocks.iter().zip(&mut resolved.visible_blocks) {
            let primary_budget = if block.secondary_reserved { 2 } else { 3 };
            let x = block.bounds.left_px + DEFAULT_STRIP_HORIZONTAL_PADDING_PX as f32;
            let y = block.bounds.top_px;
            let padding = DEFAULT_STRIP_VERTICAL_PADDING_PX as f32 * scale;
            let font_size = DEFAULT_FONT_SIZE_PX * scale;
            let primary = self.layout(
                &source.primary_text,
                source.primary_language.as_deref(),
                font_size,
                block.content_width_px,
                DEFAULT_PRIMARY_LINE_HEIGHT_PX as f32 * scale,
                primary_budget,
            );
            block.truncated_primary = primary.is_ellipsized();
            block.primary_lines = resolved_lines(
                &primary,
                &source.primary_text,
                source.primary_language.as_deref(),
                LineRole::Primary,
                x,
                y + padding * block.render_height_scale,
                font_size,
                block.render_height_scale,
            );
            let secondary_y = padding
                + primary_budget as f32 * DEFAULT_PRIMARY_LINE_HEIGHT_PX as f32 * scale
                + PRIMARY_SECONDARY_GAP_PX * scale;
            let secondary = if source.secondary_enabled && !source.secondary_text.trim().is_empty()
            {
                let layout = self.layout(
                    &source.secondary_text,
                    source.secondary_language.as_deref(),
                    font_size * SECONDARY_FONT_SCALE,
                    block.content_width_px,
                    DEFAULT_SECONDARY_LINE_HEIGHT_PX as f32 * scale,
                    1,
                );
                block.truncated_secondary = layout.is_ellipsized();
                block.secondary_line = resolved_lines(
                    &layout,
                    &source.secondary_text,
                    source.secondary_language.as_deref(),
                    LineRole::Secondary,
                    x,
                    y + secondary_y * block.render_height_scale,
                    font_size * SECONDARY_FONT_SCALE,
                    block.render_height_scale,
                )
                .into_iter()
                .next();
                Some(layout)
            } else {
                block.secondary_line = None;
                None
            };
            self.context.save().map_err(draw_error)?;
            self.context.translate(x as f64, y as f64);
            self.context
                .scale(1.0, block.render_height_scale.max(0.001) as f64);
            self.context.push_group();
            let color = source
                .channel
                .map(|c| fill_color_for_channel(c, source.speaker_style))
                .unwrap_or(SELF_TEXT_FILL_COLOR);
            if source.primary_ruby.is_empty() {
                draw_layout(&self.context, &primary, padding, color)?;
            } else {
                block.truncated_primary = self.draw_ruby(
                    &source.primary_ruby,
                    font_size,
                    block.content_width_px,
                    DEFAULT_PRIMARY_LINE_HEIGHT_PX as f32 * scale,
                    primary_budget,
                    padding,
                    color,
                )?;
            }
            if let Some(secondary) = secondary {
                if source.secondary_ruby.is_empty() {
                    draw_layout(&self.context, &secondary, secondary_y, color)?;
                } else {
                    block.truncated_secondary = self.draw_ruby(
                        &source.secondary_ruby,
                        font_size * SECONDARY_FONT_SCALE,
                        block.content_width_px,
                        DEFAULT_SECONDARY_LINE_HEIGHT_PX as f32 * scale,
                        1,
                        secondary_y,
                        color,
                    )?;
                }
            }
            self.context.pop_group_to_source().map_err(draw_error)?;
            self.context
                .paint_with_alpha(source.opacity.clamp(0.0, 1.0) as f64)
                .map_err(draw_error)?;
            self.context.restore().map_err(draw_error)?;
            let (ink, _) = primary.pixel_extents();
            block.visual_bounds = VisualBounds::new(
                block.bounds.left_px,
                block.bounds.top_px - TEXT_OUTLINE_OVERHANG_PX,
                block.bounds.right_px,
                block
                    .bounds
                    .bottom_px
                    .max(y + (padding + ink.height() as f32) * block.render_height_scale)
                    + TEXT_OUTLINE_OVERHANG_PX,
            );
        }
        if let Some(band) = resolved.speaker_divider {
            self.context.set_source_rgba(0.0, 0.0, 0.0, 1.0);
            self.context.rectangle(
                band.left_px as f64,
                band.top_px as f64,
                (band.right_px - band.left_px) as f64,
                (band.bottom_px - band.top_px) as f64,
            );
            self.context.fill().map_err(draw_error)?;
            let band = band.fill_band();
            self.context.set_source_rgba(0.9, 0.9, 0.9, 1.0);
            self.context.rectangle(
                band.left_px as f64,
                band.top_px as f64,
                (band.right_px - band.left_px) as f64,
                (band.bottom_px - band.top_px) as f64,
            );
            self.context.fill().map_err(draw_error)?;
        }
        if let Some(reply) = replies {
            self.context.restore().map_err(draw_error)?;
            self.draw_replies(&reply.readings.reply_options, width as f64, height as f64, blocks.len() > 1)?;
        }
        let fully_transparent =
            !crate::renderer::layout::resolved_layout_has_drawable_text(&resolved);
        let debug_overlay = debug_overlay.filter(|_| !fully_transparent);
        if let Some(debug) = &debug_overlay {
            let layout = self.layout(
                debug.label(),
                Some("en"),
                30.0,
                width as f32 - 32.0,
                42.0,
                2,
            );
            draw_layout(&self.context, &layout, 8.0, (0.4, 1.0, 0.85, 1.0))?;
        }
        self.surface.flush();
        let mut pixels = Vec::new();
        self.surface
            .with_data(|bytes| pixels.extend_from_slice(bytes))
            .map_err(draw_error)?;
        self.pixels = Arc::new(pixels);
        let resolved = prepare_layout_for_render(&mut self.previous, resolved);
        self.last_blocks = Some(input);
        Ok(self.frame(resolved, debug_overlay))
    }

    fn frame(
        &self,
        layout: ResolvedFrameLayout,
        debug_overlay: Option<CaptionDebugOverlay>,
    ) -> RenderedFrame {
        let fully_transparent =
            !crate::renderer::layout::resolved_layout_has_drawable_text(&layout);
        let diagnostics = RenderDiagnostics {
            layout_cache_size: self.cache.len(),
            style_bucket_source_counts: style_bucket_source_counts(&layout),
            ..Default::default()
        };
        let scale = crate::basic_scroll::SCALE;
        let turn_ink = std::array::from_fn(|i| {
            let bounds = &layout.visible_blocks.get(i)?.bounds;
            Some(((bounds.top_px * scale).floor() as i32, (bounds.bottom_px * scale).ceil() as i32))
        });
        RenderedFrame {
            texture: TextureHandle::Pixels(self.pixels.clone()),
            output: None,
            shift: 0.,
            data: super::FrameData::Direct(super::FrameInfo {
                width: self.surface.width() as u32,
                height: self.surface.height() as u32,
                fully_transparent,
                layout: layout.into(),
                diagnostics,
                ink: (0, 0),
                column_source_top: None,
                required_ink_rows: 0,
                canonical_exception: false,
                turn_ink,
                debug_overlay,
            }),
        }
    }

    pub(super) fn compose(&self, source: &super::ScrollSource, shifts: [f64; 2], opacity: [f32; 2]) -> Result<TextureHandle, CaptionRenderError> {
        if shifts == [0.; 2] && opacity == [1.; 2] {
            return Ok(TextureHandle::Pixels(self.pixels.clone()));
        }
        let (width, height) = (self.surface.width(), self.surface.height());
        let mut output = ImageSurface::create(Format::ARgb32, width, height).map_err(draw_error)?;
        let context = Context::new(&output).map_err(draw_error)?;
        let scale = crate::basic_scroll::SCALE as f64;
        let boundary = match (source.turn_ink(0), source.turn_ink(1)) {
            (Some(first), Some(second)) => ((first.1 + second.0) as f64 / (2. * scale)).round(),
            _ => height as f64,
        };
        for (i, (top, bottom)) in [(0., boundary), (boundary, height as f64)].into_iter().enumerate() {
            if top >= bottom || opacity[i] <= 0. { continue; }
            context.save().map_err(draw_error)?;
            context.translate(0., shifts[i] / scale);
            context.rectangle(0., top, width as f64, bottom - top);
            context.clip();
            context.set_source_surface(&self.surface, 0., 0.).map_err(draw_error)?;
            context.paint_with_alpha(opacity[i] as f64).map_err(draw_error)?;
            context.restore().map_err(draw_error)?;
        }
        drop(context);
        let pixels = output.data().map_err(draw_error)?.to_vec();
        Ok(TextureHandle::Pixels(Arc::new(pixels)))
    }
}

fn family(language: Option<&str>, text: &str) -> &'static str {
    match FontLanguageBucket::for_text(language, text) {
        FontLanguageBucket::CjkKo => "Noto Sans CJK KR, sans-serif",
        FontLanguageBucket::CjkJa => "Noto Sans CJK JP, sans-serif",
        FontLanguageBucket::CjkZhHans => "Noto Sans CJK SC, sans-serif",
        FontLanguageBucket::CjkZhHant => "Noto Sans CJK TC, sans-serif",
        FontLanguageBucket::General => "Noto Sans, sans-serif",
        FontLanguageBucket::Arabic => "Noto Sans Arabic, sans-serif",
        FontLanguageBucket::Devanagari => "Noto Sans Devanagari, sans-serif",
        FontLanguageBucket::Thai => "Noto Sans Thai, sans-serif",
    }
}

fn draw_error(error: impl std::fmt::Display) -> CaptionRenderError {
    CaptionRenderError::Draw(error.to_string())
}

fn draw_layout(
    context: &Context,
    layout: &Layout,
    y: f32,
    color: (f32, f32, f32, f32),
) -> Result<(), CaptionRenderError> {
    context.move_to(0.0, y as f64);
    pangocairo::functions::layout_path(context, layout);
    context.set_line_join(LineJoin::Round);
    context.set_line_width(TEXT_OUTLINE_OVERHANG_PX as f64 * 2.0);
    context.set_source_rgba(0.0, 0.0, 0.0, 1.0);
    context.stroke_preserve().map_err(draw_error)?;
    context.set_source_rgba(
        color.0 as f64,
        color.1 as f64,
        color.2 as f64,
        color.3 as f64,
    );
    context.fill().map_err(draw_error)
}

fn resolved_lines(
    layout: &Layout,
    text: &str,
    language: Option<&str>,
    role: LineRole,
    x: f32,
    y: f32,
    size: f32,
    scale_y: f32,
) -> Vec<ResolvedLineLayout> {
    let bucket = FontLanguageBucket::for_text(language, text);
    let locale = language.unwrap_or("en");
    let family = family(language, text);
    let key = TextStyleKey::from_parts(
        bucket,
        FontSource::SystemFont,
        None,
        family,
        FontWeight::SemiBold,
        locale,
    );
    let mut result = Vec::new();
    let mut iter = layout.iter();
    loop {
        if let Some(line) = iter.line_readonly() {
            let start = line.start_index() as usize;
            let end = (start + line.length() as usize).min(text.len());
            let (ink, logical) = iter.line_extents();
            let units = SCALE as f32;
            result.push(ResolvedLineLayout {
                text: text.get(start..end).unwrap_or("").into(),
                role,
                retained: None,
                local_origin: (0., 0.),
                style_key: key,
                style: TextStyleDescriptor::from_parts(
                    family,
                    FontWeight::SemiBold,
                    locale,
                    FontSource::SystemFont,
                    bucket,
                    key,
                ),
                width_px: logical.width() as f32 / units,
                origin_x: x + logical.x() as f32 / units,
                origin_y: y + logical.y() as f32 / units * scale_y,
                font_size_px: size,
                visual_bounds: VisualBounds::new(
                    x + ink.x() as f32 / units - 5.0,
                    y + ink.y() as f32 / units * scale_y - 5.0,
                    x + (ink.x() + ink.width()) as f32 / units + 5.0,
                    y + (ink.y() + ink.height()) as f32 / units * scale_y + 5.0,
                ),
            });
        }
        if !iter.next_line() {
            break;
        }
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::renderer::CaptionRenderer;

    #[test]
    fn multilingual_pixels_are_visible_and_empty_frame_clears_them() {
        let renderer = CaptionRenderer::new().unwrap();
        let block = CaptionBlock::new("mixed", "Hello • 日本語 • 한국어 • العربية")
            .with_secondary_text("Translation", true);
        let frame = renderer.render_blocks(vec![block]).unwrap();
        let pixels = frame.pixels().unwrap();
        assert!(pixels.chunks_exact(4).any(|p| p[3] != 0));
        assert!(pixels.chunks_exact(4).any(|p| p[3] == 0));
        assert!(!frame.is_fully_transparent());
        assert!(frame.layout().visible_blocks[0].primary_lines.len() <= 2);
        let empty = renderer.render_empty_frame().unwrap();
        assert!(empty.pixels().unwrap().iter().all(|b| *b == 0));
        assert!(empty.is_fully_transparent());
        assert!(pixels.chunks_exact(4).any(|p| p[3] != 0));
    }

    #[test]
    fn explicit_newlines_and_long_words_stay_within_the_caption_budget() {
        let renderer = CaptionRenderer::new().unwrap();
        let block = CaptionBlock::new("long", "A\nB\nC\nD\nE\nF日本語한국어مرحبا".repeat(20));
        let frame = renderer.render_blocks(vec![block]).unwrap();
        let block = &frame.layout().visible_blocks[0];
        assert!(block.truncated_primary);
        assert!(block.primary_lines.len() <= 2);
        assert!(block
            .primary_lines
            .iter()
            .all(|line| line.width_px <= block.content_width_px + 1.0));
    }

    #[test]
    fn replies_update_and_clear_on_the_same_caption() {
        let renderer = CaptionRenderer::new().unwrap();
        let mut block = CaptionBlock::new("peer", "I like building cities.");
        let original = renderer.render_blocks(vec![block.clone()]).unwrap().pixels().unwrap();
        block.readings.reply_options = vec![
            ["見たい！".into(), "みたい！".into(), "I'd love to see!".into()],
        ];
        let suggested = renderer.render_blocks(vec![block.clone()]).unwrap().pixels().unwrap();
        let bottom = original.len() * 4 / 5;
        assert!(original[bottom..] != suggested[bottom..]);
        block.readings.reply_options.clear();
        let cleared = renderer.render_blocks(vec![block]).unwrap().pixels().unwrap();
        assert!(original == cleared);
    }

    #[test]
    fn oversized_later_readings_keep_the_first_option_legible() {
        let renderer = CaptionRenderer::new().unwrap();
        let mut block = CaptionBlock::new("peer", "Talk later?");
        block.readings.reply_options = vec![["またね".into(), "".into(), "See you!".into()]];
        let first = renderer.render_blocks(vec![block.clone()]).unwrap().pixels().unwrap();
        block.readings.reply_options.push(["二".into(), "あ".repeat(138), "Second".into()]);
        let limited = renderer.render_blocks(vec![block.clone()]).unwrap().pixels().unwrap();
        assert!(first == limited);
        block.readings.reply_options[1][1] = "に".into();
        let both = renderer.render_blocks(vec![block]).unwrap().pixels().unwrap();
        assert!(first != both);
    }

    #[test]
    fn unchanged_frames_reuse_pixels() {
        let renderer = CaptionRenderer::new().unwrap();
        let block = CaptionBlock::new("one", "Static text");
        let first = renderer
            .render_blocks(vec![block.clone()])
            .unwrap()
            .pixels()
            .unwrap();
        let second = renderer
            .render_blocks(vec![block])
            .unwrap()
            .pixels()
            .unwrap();
        assert!(Arc::ptr_eq(&first, &second));
    }
}
