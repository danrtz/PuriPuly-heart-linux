import SwiftUI

struct Mark: View {
    var size: CGFloat
    var body: some View {
        Image(nsImage:NSApplication.shared.applicationIconImage)
            .resizable().aspectRatio(contentMode:.fit).frame(width:size,height:size).accessibilityHidden(true)
    }
}

struct SourcePicker: View {
    var name: String
    @Binding var language: String
    var excluding: String
    let icon: String
    var tint: Color
    var body: some View {
        HStack(spacing:11) {
            Image(systemName:icon).foregroundStyle(tint).font(.system(size:17,weight:.medium))
                .frame(width:36,height:36).background(tint.opacity(0.11),in:Circle())
            VStack(alignment:.leading,spacing:2) {
                Text(name).fixedSize().font(.callout).foregroundStyle(.secondary)
                Menu {
                    ForEach(languages.keys.sorted { languages[$0]! < languages[$1]! },id:\.self) { code in
                        Button(languages[code]!) { language = code }.disabled(code == excluding)
                    }
                } label: {
                    HStack(spacing:6) {
                        Text(languages[language] ?? language).font(.system(size:17,weight:.semibold))
                        Image(systemName:"chevron.down").font(.caption.bold())
                    }
                }.menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize()
            }
        }
    }
}

struct Choice: View {
    @Bindable var studio: Studio
    var body: some View {
        HStack(spacing:25) {
            SourcePicker(name:"You",language:$studio.prefs.me,excluding:studio.prefs.peer,icon:"mic.fill",tint:.rose)
            Button {
                var p = studio.prefs
                swap(&p.me,&p.peer)
                studio.prefs = p
            } label: {
                Image(systemName:"arrow.left.arrow.right").font(.system(size:14,weight:.medium))
                    .foregroundStyle(.secondary).frame(width:32,height:32).background(.quaternary,in:Circle())
            }.buttonStyle(.plain).help("Swap languages")
            SourcePicker(name:"Conversation",language:$studio.prefs.peer,excluding:studio.prefs.me,icon:"waveform",tint:.iris)
        }.disabled(studio.live || studio.sample)
    }
}

struct Welcome: View {
    @Bindable var studio: Studio
    @Environment(\.colorScheme) var scheme
    var body: some View {
        HStack(spacing:50) {
            VStack(alignment:.leading,spacing:19) {
                Mark(size:90).padding(.leading,-6)
                Text("PuriPuly Heart").font(.system(size:36,weight:.bold,design:.rounded)).tracking(-1)
                Text("Follow both sides of a conversation in VRChat. Read what you hear and practice what to say next.")
                    .font(.system(size:17)).lineSpacing(4).foregroundStyle(.secondary).fixedSize(horizontal:false,vertical:true)
                Choice(studio:studio).padding(.vertical,9)
                HStack(spacing:12) {
                    Button("Get started") { studio.finishWelcome() }
                        .buttonStyle(.borderedProminent).tint(Color.rose).keyboardShortcut(.defaultAction)
                    Button("Try a sample") {
                        studio.finishWelcome()
                        studio.page = 1
                        studio.fixture("ja")
                    }.disabled(!studio.ready || studio.prefs.me != "en" || studio.prefs.peer != "ja").help("Try the Japanese sample privately")
                }.controlSize(.large)
                Label("No recording starts during setup.",systemImage:"lock.fill").font(.callout).foregroundStyle(.secondary)
            }.frame(maxWidth:420,alignment:.leading)
            VStack(alignment:.leading,spacing:25) {
                let coral = Color.rose
                let purple = Color.iris
                HStack {
                    Image(systemName:"waveform").foregroundStyle(purple)
                    Text("Conversation").font(.headline)
                }
                VStack(alignment:.leading,spacing:9) {
                    Guided(text:"一緒に遊ぼう！",parts:[Ruby(text:"一緒",reading:"いっしょ"),Ruby(text:"に",reading:""),Ruby(text:"遊",reading:"あそ"),Ruby(text:"ぼう！",reading:"")],font:25,accent:purple)
                    Text("Let’s play together!").font(.system(size:25,weight:.medium)).foregroundStyle(purple)
                }
                Divider()
                Label("Conversation Assist",systemImage:"heart.text.square.fill").font(.headline).foregroundStyle(coral)
                VStack(alignment:.leading,spacing:6) {
                    Text("いいね、何して遊ぶ？").font(.system(size:19,weight:.medium))
                    Text("いいね、なにしてあそぶ？").font(.system(size:15)).foregroundStyle(.secondary)
                    Text("Sure! What should we play?").font(.system(size:15))
                }
                Label("Only visible to you",systemImage:"lock").foregroundStyle(.secondary)
            }.padding(32).frame(minWidth:300,maxWidth:365,alignment:.leading)
                .background(.background.opacity(0.8),in:.rect(cornerRadius:28))
                .shadow(color:purpleShadow,radius:28,x:0,y:16)
        }.padding(42).frame(maxWidth:.infinity,maxHeight:.infinity)
    }
    var purpleShadow: Color { Color.iris.opacity(scheme == .light ? 0.12:0.05) }
}

struct Meter: View {
    let volume: Float
    let tint: Color
    var body: some View {
        HStack(spacing:2) {
            ForEach(0..<7,id:\.self) { n in
                Capsule().fill(volume.squareRoot() * 12 > Float(n) ? tint:Color.secondary.opacity(0.18))
                    .frame(width:3,height:CGFloat([5,9,14,19,13,9,5][n]))
            }
        }.accessibilityLabel("Audio level").accessibilityValue("\(Int(volume * 100)) percent")
    }
}

struct Timeline: View {
    @Bindable var studio: Studio
    @Environment(\.accessibilityReduceMotion) var reduce
    var body: some View {
        VStack(spacing:0) {
            HStack {
                Button { withAnimation(reduce ? nil:.easeInOut(duration:0.18)) { studio.expanded.toggle() } } label:{
                    HStack(spacing:7) {
                        Image(systemName:studio.expanded ? "chevron.down":"chevron.right").font(.caption.bold())
                        Text(studio.expanded ? "Conversation history":"Latest caption").font(.headline)
                        if !studio.history.isEmpty {
                            Text("\(studio.history.count)").font(.caption.weight(.medium)).foregroundStyle(.secondary)
                        }
                    }
                }.buttonStyle(.plain)
                Spacer()
                if !studio.stage.isEmpty {
                    ProgressView().controlSize(.small)
                    Text(studio.stage).font(.callout).foregroundStyle(.secondary)
                }
                Button { studio.clear() } label:{ Image(systemName:"trash") }
                    .disabled(studio.history.isEmpty).buttonStyle(.plain).help("Clear this conversation and reset Assist")
            }.padding(.bottom,12)
            if studio.history.isEmpty && studio.pending.isEmpty {
                Spacer()
                VStack(spacing:12) {
                    Mark(size:72)
                    Text(studio.live ? "Listening…":"Ready when you are").font(.system(size:22,weight:.semibold,design:.rounded))
                    Text(studio.live ? "Captions appear here as you speak.":"Start with your microphone and an app, or try a private sample.")
                        .multilineTextAlignment(.center).foregroundStyle(.secondary).frame(maxWidth:310)
                    if !studio.live && studio.prefs.me == "en" && studio.prefs.peer == "ja" && studio.prefs.outgoing == "ja" && studio.prefs.incoming == "en" {
                        HStack {
                            Button("Japanese sample") { studio.fixture("ja") }
                            Button("English sample") { studio.fixture("en") }
                        }.disabled(!studio.ready || studio.sample).padding(.top,4)
                    }
                }
                Spacer()
            } else {
                ScrollViewReader { proxy in
                    ScrollView {
                        LazyVStack(alignment:.leading,spacing:0) {
                            ForEach(studio.expanded ? studio.history : Array(studio.history.suffix(1))) { line in
                                Caption(line:line,font:studio.prefs.font,guides:studio.prefs.readings)
                                    .padding(.vertical,16).id(line.id)
                                if line.id != studio.current?.id { Divider() }
                            }
                            if !studio.pending.isEmpty { Text(studio.pending).font(.system(size:studio.prefs.font)).foregroundStyle(.secondary) }
                            Color.clear.frame(height:3).id("end")
                        }.padding(.trailing,8)
                    }
                    .onChange(of:studio.current?.id,initial:true) { proxy.scrollTo("end",anchor:.bottom) }
                    .onChange(of:studio.pending) { proxy.scrollTo("end",anchor:.bottom) }
                }
            }
            HStack {
                Picker("Speaker",selection:$studio.typedPeer) {
                    Text("Them").tag(true)
                    Text("You").tag(false)
                }.labelsHidden().pickerStyle(.segmented).frame(width:110)
                TextField("Type a private translation",text:$studio.draft).textFieldStyle(.plain)
                    .onSubmit { submit() }
                Button { submit() } label: { Image(systemName:"arrow.up.circle.fill").font(.title2) }
                    .buttonStyle(.plain).foregroundStyle(Color.rose)
                    .disabled(studio.draft.isEmpty || !studio.ready).help("Translate privately")
            }.padding(9).background(.quaternary.opacity(0.55),in:.rect(cornerRadius:12))
        }.padding(19).background(.background.opacity(0.77),in:.rect(cornerRadius:20))
    }
    func submit() { studio.type(studio.draft,peer:studio.typedPeer) }
}

struct ConversationView: View {
    @Bindable var studio: Studio
    var body: some View {
        HStack(alignment:.top,spacing:14) {
            Timeline(studio:studio)
            if studio.showAssist {
                ScrollView {
                    Assist(studio:studio).padding(16)
                }.frame(width:316).background(Color.heartSurface,in:.rect(cornerRadius:16))
            } else {
                Button { studio.showAssist = true } label: {
                    Image(systemName:"heart.text.square.fill").font(.title).foregroundStyle(Color.rose)
                }.buttonStyle(.plain).help("Show Conversation Assist")
            }
        }.padding(16)
    }
}
