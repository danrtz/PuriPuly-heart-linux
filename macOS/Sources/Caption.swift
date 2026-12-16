import SwiftUI

extension Color {
    static func adaptive(_ light: Int, _ dark: Int) -> Color {
        Color(
            nsColor: NSColor(name: nil) { appearance in
                let hex = appearance.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? dark : light
                return NSColor(
                    srgbRed: Double((hex >> 16) & 255) / 255,
                    green: Double((hex >> 8) & 255) / 255, blue: Double(hex & 255) / 255, alpha: 1)
            })
    }
    static let heartPaper = adaptive(0xfdf9f8, 0x2c2836)
    static let heartStrong = adaptive(0xa84045, 0xf8b2c0)
}
extension Color {
    static let rose = adaptive(0xff6b6b, 0xf396a8)
    static let iris = adaptive(0x855f5b, 0xe4c7d1)
    static let jade = Color(red: 0.10, green: 0.61, blue: 0.50)
}

struct Flow: Layout {
    var gap: CGFloat
    func arrange(_ size: CGFloat, _ views: Subviews) -> ([CGPoint], CGSize) {
        var x = CGFloat(0)
        var y = CGFloat(0)
        var row = CGFloat(0)
        var width = CGFloat(0)
        var origins = [CGPoint]()
        for view in views {
            let s = view.sizeThatFits(.unspecified)
            if x > 0 && x + s.width > size {
                x = 0
                y += row + gap
                row = 0
            }
            origins.append(CGPoint(x: x, y: y))
            x += s.width
            width = max(width, x)
            row = max(row, s.height)
        }
        return (origins, CGSize(width: width, height: y + row))
    }
    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        arrange(proposal.width ?? .infinity, subviews).1
    }
    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (v, origin) in zip(subviews, arrange(bounds.width + 0.5, subviews).0) {
            v.place(at: CGPoint(x: bounds.minX + origin.x, y: bounds.minY + origin.y), proposal: .unspecified)
        }
    }
}

struct Guided: View {
    let text: String
    let parts: [Ruby]
    let font: CGFloat
    var accent: Color
    private var units: [Ruby] {
        parts.flatMap { part -> [Ruby] in
            if part.reading.isEmpty && part.text.count > 1 {
                return part.text.map { Ruby(text: String($0), reading: "") }
            }
            return [part]
        }
    }
    var body: some View {
        if parts.contains(where: { !$0.reading.isEmpty }) {
            let u = units
            Flow(gap: 5) {
                ForEach(u.indices, id: \.self) { i in
                    let part = u[i]
                    VStack(spacing: 1) {
                        Text(verbatim: part.reading.isEmpty ? " " : part.reading)
                            .font(.system(size: max(11, font * 0.59), weight: .medium))
                            .foregroundStyle(accent)
                        Text(verbatim: part.text).font(.system(size: font, weight: .medium))
                    }.fixedSize().padding(.horizontal, part.reading.isEmpty ? 0 : 1)
                }
            }
            .accessibilityElement(children: .ignore).accessibilityLabel(text)
        } else {
            Text(verbatim: text).font(.system(size: font, weight: .medium)).fixedSize(
                horizontal: false, vertical: true
            )
            .lineSpacing(3).textSelection(.enabled)
        }
    }
}

struct Caption: View {
    let line: Line
    var font: CGFloat
    var guides: Bool
    var compact = false
    @Environment(\.colorScheme) var scheme
    var tint: Color { line.mine ? .rose : .iris }
    var body: some View {
        let e = line.data
        VStack(alignment: .leading, spacing: compact ? 6 : 10) {
            HStack(spacing: 7) {
                Image(systemName: line.mine ? "mic.fill" : "waveform").foregroundStyle(tint)
                Text(line.mine ? "You" : "Conversation").fontWeight(.semibold)
                Text((e.sourceLang ?? "").uppercased() + " → " + (e.targetLang ?? "").uppercased())
                    .foregroundStyle(.secondary)
                Spacer()
                if let ms = e.ms { Text("\(ms) ms").monospacedDigit().help("Translation time") }
                Text(line.time, style: .time)
            }.font(.callout).foregroundStyle(.secondary)
            Guided(
                text: e.source ?? "", parts: guides ? e.first ?? [] : [], font: font,
                accent: scheme == .light ? tint : .pink.mix(with: .white, by: 0.40))
            if e.sourceLang != e.targetLang {
                Guided(text: e.target ?? "", parts: guides ? e.second ?? [] : [], font: font, accent: tint)
                    .foregroundStyle(
                        scheme == .light ? tint.mix(with: .black, by: 0.18) : tint.mix(with: .white, by: 0.44)
                    )
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .contextMenu {
            Button("Copy original") { copy(e.source ?? "") }
            Button("Copy translation") { copy(e.target ?? "") }
        }
    }
    func copy(_ text: String) {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(text, forType: .string)
    }
}

struct DragArea: NSViewRepresentable {
    class Handle: NSView {
        override func mouseDown(with event: NSEvent) { window?.performDrag(with: event) }
    }
    func makeNSView(context: Context) -> Handle { Handle() }
    func updateNSView(_ view: Handle, context: Context) {}
}

struct FloatingReplies: View {
    @Bindable var studio: Studio
    @Environment(\.colorScheme) var scheme
    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            HStack {
                Button {
                    studio.showAssist.toggle()
                } label: {
                    Label(
                        "Conversation Assist",
                        systemImage: studio.showAssist ? "chevron.down" : "chevron.right"
                    )
                    .font(.callout.weight(.medium))
                }.buttonStyle(.plain)
                Spacer()
                Image(systemName: "lock.fill").font(.caption2)
                Text("Private").font(.caption)
            }.foregroundStyle(.secondary)
            if studio.showAssist {
                ViewThatFits(in: .horizontal) {
                    HStack(alignment: .top, spacing: 10) { suggestions }.frame(
                        minWidth: CGFloat(studio.options.count) * 230)
                    VStack(spacing: 7) { suggestions }
                }
            }
        }
    }
    @ViewBuilder private var suggestions: some View {
        ForEach(Array(studio.options.prefix(3).enumerated()), id: \.offset) { i, row in
            let color = [Color.rose, Color.adaptive(0x087777, 0x8fe6e0), Color.adaptive(0x6f4fa6, 0xcab1ff)][
                i]
            VStack(spacing: 4) {
                Text(verbatim: row.text).font(
                    .system(size: max(16, studio.prefs.font * 0.83), weight: .semibold))
                if !row.pronunciation.isEmpty {
                    Text(verbatim: row.pronunciation).font(.system(size: 14)).foregroundStyle(
                        i == 0 && scheme == .light ? Color.heartStrong : color)
                }
                Text(verbatim: row.meaning).font(.system(size: 15))
            }.multilineTextAlignment(.center).fixedSize(horizontal: false, vertical: true)
                .padding(10).frame(maxWidth: .infinity)
                .background(Color.heartPaper.opacity(0.75), in: .rect(cornerRadius: 13))
                .overlay(RoundedRectangle(cornerRadius: 13).strokeBorder(color.opacity(0.5)))
        }
    }
}

struct Floating: View {
    @Environment(\.colorScheme) var scheme
    @Bindable var studio: Studio
    var body: some View {
        VStack(spacing: 9) {
            if studio.unlocked {
                HStack {
                    Image(systemName: "heart.fill").foregroundStyle(Color.rose)
                    Text("PuriPuly").fontWeight(.semibold)
                    ZStack {
                        Capsule().fill(.secondary.opacity(0.35)).frame(width: 54, height: 4)
                        DragArea().frame(height: 24).help("Drag to move captions")
                    }
                    Button {
                        studio.lock()
                    } label: {
                        Image(systemName: "lock.open")
                    }.help("Lock and click through. Unlock from the menu bar.")
                    Button {
                        studio.showPanel()
                    } label: {
                        Image(systemName: "xmark")
                    }.help("Hide captions")
                }.buttonStyle(.plain)
            }
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    if !studio.pending.isEmpty {
                        Text(studio.pending).font(.system(size: studio.prefs.font))
                    } else if let last = studio.current {
                        Caption(
                            line: last, font: studio.prefs.font, guides: studio.prefs.readings, compact: true)
                    } else {
                        Text("Waiting for speech…").font(.title3)
                    }
                    if studio.prefs.assist && !studio.options.isEmpty {
                        Divider()
                        FloatingReplies(studio: studio)
                    }
                }.frame(maxWidth: .infinity, alignment: .leading)
            }.id(studio.current?.id)
        }
        .padding(18)
        .background(.regularMaterial, in: .rect(cornerRadius: 20))
        .overlay(RoundedRectangle(cornerRadius: 20).stroke(.primary.opacity(0.13)))
        .preferredColorScheme(studio.prefs.colorScheme)
        .environment(\.colorScheme, studio.prefs.colorScheme ?? scheme)
    }
}
