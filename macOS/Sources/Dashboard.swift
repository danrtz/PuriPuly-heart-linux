import SwiftUI

extension Color {
    static func adaptive(_ light: Int, _ dark: Int) -> Color {
        Color(nsColor: NSColor(name:nil) { appearance in
            let hex = appearance.bestMatch(from:[.aqua,.darkAqua]) == .darkAqua ? dark : light
            return NSColor(srgbRed: Double((hex >> 16) & 255)/255,
                           green: Double((hex >> 8) & 255)/255,blue: Double(hex & 255)/255,alpha:1)
        })
    }
    static let heartPaper = adaptive(0xfdf9f8,0x2c2836)
    static let heartSurface = adaptive(0xfdf1f0,0x373243)
    static let heartTone = adaptive(0xfbe3e1,0x473646)
    static let heartInk = adaptive(0x554847,0xf2eef7)
    static let heartControl = adaptive(0x995d5a,0xd5b0be)
    static let heartLine = adaptive(0xede2df,0x59526c)
    static let heartStrong = adaptive(0xa84045,0xf8b2c0)
}

struct Power: View {
    let name: String
    let symbol: String
    let on: Bool
    let action: ()->Void
    @State private var hover = false
    @Environment(\.accessibilityReduceMotion) var reduce
    @Environment(\.colorScheme) var scheme
    var body: some View {
        Button(action:action) {
            VStack(spacing:14) {
                Image(systemName:symbol)
                    .font(.system(size:53,weight:.medium,design:.rounded))
                    .frame(height:65)
                Text(name).font(.custom("NanumSquareRoundEB",size:26,relativeTo:.title2))
                    .fontWeight(.bold).tracking(0.5).minimumScaleFactor(0.7).lineLimit(1)
            }
            .foregroundStyle(on ? (scheme == .dark ? Color.heartPaper:Color.white) : Color.heartControl)
            .frame(maxWidth:.infinity,maxHeight:.infinity)
            .background {
                let shape = RoundedRectangle(cornerRadius:20,style:.continuous)
                shape.fill(on ? Color.rose:Color.heartTone)
                shape.fill(LinearGradient(colors:[.white.opacity(on ? 0.06:0.13),.clear],startPoint:.topLeading,endPoint:.bottomTrailing))
                shape.strokeBorder((on ? Color.white:Color.rose).opacity(hover ? 0.65:0.05),lineWidth:1.5)
                if on {
                    Image(systemName:"checkmark.circle.fill").font(.title3)
                        .foregroundStyle(scheme == .dark ? Color.heartPaper:Color.white)
                        .frame(maxWidth:.infinity,maxHeight:.infinity,alignment:.topTrailing).padding(15)
                }
            }
            .contentShape(.rect(cornerRadius:20))
        }.buttonStyle(.plain)
            .scaleEffect(hover && !reduce ? 1.015:1)
            .shadow(color:on ? Color.rose.opacity(0.16):.clear,radius:9,y:4)
            .onHover { hover = $0 }
            .animation(reduce ? nil:.easeOut(duration:0.16),value:hover)
            .animation(reduce ? nil:.easeOut(duration:0.16),value:on)
            .accessibilityLabel(name.capitalized).accessibilityValue(on ? "On":"Off")
    }
}

struct PairRow: View {
    @Bindable var studio: Studio
    var mine: Bool
    var from: String { mine ? studio.prefs.me : studio.prefs.peer }
    var to: String { mine ? studio.prefs.outgoing : studio.prefs.incoming }
    func choose(_ code:String,source:Bool) {
        var p = studio.prefs
        if mine {
            if source { p.me = code } else { p.outgoing = code }
        } else {
            if source { p.peer = code } else { p.incoming = code }
        }
        studio.prefs = p
    }
    func selector(_ source:Bool) -> some View {
        Menu {
            ForEach(languages.keys.sorted { languages[$0]! < languages[$1]! },id:\.self) { code in
                Button {
                    choose(code,source:source)
                } label: {
                    if code == (source ? from:to) { Label(languages[code]!,systemImage:"checkmark") }
                    else { Text(languages[code]!) }
                }.disabled(code == (source ? to:from))
            }
        } label:{
            HStack(spacing:6) {
                Text(languages[source ? from:to]!).font(.system(size:23,weight:.semibold,design:.rounded))
                    .lineLimit(1).minimumScaleFactor(0.6)
                Image(systemName:"chevron.down").font(.caption2.bold()).foregroundStyle(Color.heartControl)
            }.foregroundStyle(Color.heartInk).frame(maxWidth:.infinity)
        }.menuStyle(.borderlessButton).menuIndicator(.hidden).buttonStyle(.plain)
            .accessibilityLabel((mine ? "Talk":"Listen") + (source ? " source":" translation"))
    }
    var body: some View {
        HStack(spacing:6) {
            VStack(spacing:4) {
                Image(systemName:mine ? "mic.fill":"person.wave.2.fill").font(.system(size:22))
                Text(mine ? "Talk":"Listen").font(.caption.weight(.semibold))
            }.foregroundStyle(Color.heartControl).frame(width:48)
            selector(true)
            Button {
                var p = studio.prefs
                if mine { swap(&p.me,&p.outgoing) } else { swap(&p.peer,&p.incoming) }
                studio.prefs = p
            } label:{
                Image(systemName:"arrow.right").font(.system(size:19,weight:.semibold)).frame(width:38,height:36)
                    .foregroundStyle(Color.heartControl)
            }.buttonStyle(.plain).help("Swap languages for this direction")
            selector(false)
        }.disabled(studio.sample || studio.live)
    }
}

struct Display: View {
    @Bindable var studio: Studio
    var body: some View {
        VStack(alignment:.leading,spacing:12) {
            HStack {
                if !studio.stage.isEmpty { ProgressView().controlSize(.small) }
                else { Circle().fill(studio.ready ? Color.jade:Color.orange).frame(width:7,height:7) }
                Text(studio.stage.isEmpty ? studio.mode:studio.stage).lineLimit(1).font(.callout.weight(.medium))
                Spacer()
                if studio.osc { Label("OSC on",systemImage:"bubble.left.fill").foregroundStyle(Color.heartStrong) }
                Button { studio.page = 1 } label:{
                    Label("History",systemImage:"clock.arrow.circlepath").labelStyle(.titleAndIcon)
                }.buttonStyle(.plain).help("Open history and Conversation Assist")
            }.foregroundStyle(Color.iris)
            if !studio.pending.isEmpty {
                ScrollView { Text(studio.pending).font(.title2) }
            } else if let line = studio.current {
                ScrollView {
                    Caption(line:line,font:studio.prefs.font,guides:studio.prefs.readings,compact:true)
                }.id(line.id)
            } else {
                Spacer(minLength:2)
                VStack(spacing:10) {
                    Text(studio.live ? "Listening…" : "Ready when you are")
                        .font(.system(size:26,weight:.bold,design:.rounded)).foregroundStyle(Color.heartInk)
                    Text(studio.live ? (studio.playback ? studio.route:"Microphone") : "TALK uses your mic. LISTEN uses app audio.")
                        .font(.body).foregroundStyle(Color.iris).multilineTextAlignment(.center)
                }.frame(maxWidth:.infinity)
                Spacer(minLength:3)
            }
            HStack(spacing:10) {
                Image(systemName:"keyboard").foregroundStyle(Color.iris)
                TextField("Type a message",text:$studio.draft).textFieldStyle(.plain).font(.system(size:16))
                    .onSubmit { studio.type(studio.draft,peer:false) }
                Button { studio.type(studio.draft,peer:false) } label:{
                    Image(systemName:"arrow.up.circle.fill").font(.title2).foregroundStyle(Color.heartStrong)
                }.buttonStyle(.plain).disabled(studio.draft.isEmpty || !studio.ready).help("Translate privately")
            }.padding(.horizontal,13).padding(.vertical,10)
                .background(Color.heartPaper,in:.rect(cornerRadius:12))
                .overlay(RoundedRectangle(cornerRadius:12).strokeBorder(Color.heartLine))
        }.frame(maxWidth:.infinity,maxHeight:.infinity).padding(22)
            .background(Color.heartSurface,in:.rect(cornerRadius:20))
    }
}

struct Controls: View {
    @Bindable var studio: Studio
    var body: some View {
        GeometryReader { geo in
            HStack(spacing:14) {
                VStack(spacing:14) {
                    HStack(spacing:14) {
                        Power(name:"TALK",symbol:"mic.fill",on:studio.live && studio.mic) { Task { await studio.toggleLane(mine:true) } }
                            .help("Toggle the microphone").keyboardShortcut("1",modifiers:.command)
                        Power(name:"LISTEN",symbol:"person.wave.2.fill",on:studio.live && studio.playback) { Task { await studio.toggleLane(mine:false) } }
                            .help("Toggle selected application audio").keyboardShortcut("2",modifiers:.command)
                    }.disabled(!studio.ready || studio.sample || studio.requesting)
                    HStack(spacing:14) {
                        Power(name:"TRANS",symbol:"translate",on:studio.translating) { studio.translating.toggle() }
                            .help("Toggle translation. When off, only originals appear.").keyboardShortcut("3",modifiers:.command)
                        Power(name:"CAPTIONS",symbol:"captions.bubble.fill",on:studio.floating) { studio.showPanel() }
                            .help("Show or hide floating captions").keyboardShortcut("4",modifiers:.command)
                    }
                }.frame(width:(geo.size.width-14)*0.45)
                VStack(spacing:14) {
                    Display(studio:studio).frame(height:(geo.size.height-14)/2)
                    VStack(spacing:0) {
                        PairRow(studio:studio,mine:true).frame(maxHeight:.infinity)
                        Rectangle().fill(Color.heartLine).frame(height:1)
                        PairRow(studio:studio,mine:false).frame(maxHeight:.infinity)
                    }.padding(.horizontal,18).padding(.vertical,8)
                        .background(Color.heartSurface,in:.rect(cornerRadius:20))
                }
            }
        }.padding(16)
    }
}

struct About: View {
    var body: some View {
        VStack(spacing:12) {
            Mark(size:105)
            Text("PuriPuly Heart").font(.system(size:32,weight:.bold,design:.rounded))
            Text("2.14.0   ·   macOS   ·   Apple Silicon").foregroundStyle(.secondary)
            Text("Based on PuriPuly Heart by kapitalismho and contributors,\nwith the Linux port by danrtz and contributors.").multilineTextAlignment(.center).lineSpacing(3).padding(.vertical,10)
            HStack {
                Link("Original project",destination:URL(string:"https://github.com/kapitalismho/PuriPuly-heart")!)
                Text("·")
                Link("Linux port",destination:URL(string:"https://github.com/danrtz/PuriPuly-heart-linux")!)
            }
            Button("AGPL 3.0 and acknowledgments") {
                NSWorkspace.shared.activateFileViewerSelecting([Bundle.main.resourceURL!.appending(path:"LICENSE"),
                    Bundle.main.resourceURL!.appending(path:"Engine/src/puripuly_heart/data/THIRD_PARTY_NOTICES.txt")])
            }
        }.foregroundStyle(Color.heartInk).frame(maxWidth:.infinity,maxHeight:.infinity)
    }
}

struct Dashboard: View {
    @Bindable var studio: Studio
    @Environment(\.colorScheme) var scheme
    @Environment(\.accessibilityReduceMotion) var reduce
    let items = [("square.grid.2x2","Dashboard"),("bubble.left","Conversation"),("gearshape","Settings"),("info.circle","About")]
    var body: some View {
        VStack(spacing:0) {
            HStack(spacing:10) {
                Mark(size:34)
                Text("PuriPuly <3").font(.system(size:18,weight:.bold,design:.rounded)).foregroundStyle(Color.heartInk)
                Spacer()
                if studio.live {
                    if studio.mic { Meter(volume:studio.micMeter,tint:.rose) }
                    if studio.playback {
                        Meter(volume:studio.appMeter,tint:.iris)
                        Text(studio.route).foregroundStyle(.secondary)
                    }
                    Button("Stop") { studio.stop() }
                }
                if studio.floating {
                    Button { studio.lock() } label:{ Image(systemName:studio.unlocked ? "lock.open":"lock.fill") }
                        .help(studio.unlocked ? "Lock captions":"Unlock captions")
                }
                Button {
                    studio.prefs.theme = scheme == .dark ? "Light":"Dark"
                } label:{
                    Image(systemName:scheme == .dark ? "sun.max.fill":"moon.fill").font(.body).frame(width:30,height:30)
                        .background(Color.heartTone,in:Circle())
                }.buttonStyle(.plain).foregroundStyle(Color.heartControl).help("Switch appearance")
            }.padding(.horizontal,19).padding(.vertical,6)
            if !studio.issue.isEmpty {
                HStack {
                    Image(systemName:"info.circle")
                    Text(studio.issue).fixedSize(horizontal:false,vertical:true)
                    Spacer()
                    Button("Dismiss") { studio.issue = "" }.buttonStyle(.link)
                }.padding(9).background(.orange.opacity(0.1)).padding(.horizontal,16)
            }
            switch studio.page {
            case 1: ConversationView(studio:studio)
            case 3: About()
            default: Controls(studio:studio)
            }
            Rectangle().fill(Color.heartLine).frame(height:1)
            HStack(spacing:0) {
                ForEach(items.indices,id:\.self) { index in
                    let item = items[index]
                    let selected = index == (studio.showSettings ? 2:studio.page)
                    if index > 0 { Rectangle().fill(Color.heartLine).frame(width:1) }
                    Button {
                        if index == 2 { studio.showSettings = true }
                        else { withAnimation(reduce ? nil:.easeOut(duration:0.13)) { studio.page = index } }
                    } label:{
                        HStack(spacing:9) {
                            Image(systemName:item.0).font(.system(size:20,weight:.medium))
                            Text(item.1).font(.system(size:14,weight:.semibold,design:.rounded))
                        }.foregroundStyle(selected ? Color.heartStrong:Color.iris)
                            .frame(maxWidth:.infinity,maxHeight:.infinity).contentShape(Rectangle())
                            .background(selected ? Color.heartSurface:Color.clear)
                            .overlay(alignment:.top) { if selected { Capsule().fill(Color.rose).frame(width:42,height:3) } }
                    }.buttonStyle(.plain).accessibilityAddTraits(selected ? .isSelected:[])
                }
            }.frame(height:60)
        }
    }
}
