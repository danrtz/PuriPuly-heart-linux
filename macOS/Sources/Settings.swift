import AVFoundation
import SwiftUI

struct PreferencesView: View {
    @Bindable var studio: Studio
    @State private var key = ""
    @State private var feedback = ""
    @State private var tab = 0
    @State private var interests = ""

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Text("Settings").font(.title2.bold())
                Spacer()
                Button("Done") {
                    save()
                    studio.showSettings = false
                }.keyboardShortcut(.defaultAction)
            }.padding(20)
            Picker("Section", selection: $tab) {
                Text("Audio").tag(0)
                Text("Translation").tag(1)
                Text("Assist").tag(2)
                Text("Appearance").tag(3)
                Text("VRChat").tag(4)
            }.labelsHidden().pickerStyle(.segmented).padding(.horizontal, 20)
            Form {
                switch tab {
                case 0: audio
                case 1: translation
                case 2: profile
                case 3: appearance
                default: chat
                }
            }.formStyle(.grouped)
        }.frame(width: 590, height: 560).background(Color(nsColor: .windowBackgroundColor))
            .onAppear { interests = studio.prefs.interests }
            .onDisappear { save() }
    }

    func save() {
        let value = String(interests.prefix(200))
        if studio.prefs.interests != value { studio.prefs.interests = value }
    }
    var audio: some View {
        Group {
            Section("Your voice") {
                Toggle("Use the default microphone", isOn: $studio.mic)
            }.disabled(studio.live)
            Section("Conversation audio") {
                Toggle("Listen to an application", isOn: $studio.playback)
                Picker(
                    "Source",
                    selection: Binding(
                        get: { studio.selected },
                        set: { id in
                            studio.selected = id
                            studio.selectedPath = studio.sources.first { $0.id == id }?.path
                        })
                ) {
                    Text("VRChat in Obelisk · Auto").tag(UInt32(0))
                    ForEach(studio.sources) { source in
                        Text("\(source.name) · \(source.pid)").tag(source.id)
                    }
                }.disabled(!studio.playback)
                Text(
                    "Only apps playing audio appear here. Auto follows VRChat’s wsd process. There is no system-wide fallback."
                ).foregroundStyle(.secondary)
            }.disabled(studio.live)
            Section {
                Text(
                    studio.live
                        ? "Stop first to change your audio sources."
                        : "macOS asks for access when you start. To change access, open Privacy & Security."
                ).foregroundStyle(.secondary)
                HStack {
                    Button("Microphone") { privacy("Microphone") }
                    Button("System audio") { privacy("ScreenCapture") }
                    Button("Sound settings") {
                        NSWorkspace.shared.open(
                            URL(string: "x-apple.systempreferences:com.apple.Sound-Settings.extension")!)
                    }
                }
            }
        }
    }
    func privacy(_ page: String) {
        NSWorkspace.shared.open(
            URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_\(page)")!)
    }

    var translation: some View {
        Group {
            Section("Local models") {
                Picker("Translation & Assist", selection: $studio.prefs.size) {
                    Text("Fast · Qwen3 1.7B").tag("compact")
                    Text("Quality · Qwen3 4B").tag("dialogue")
                }.disabled(studio.live)
                Text(
                    "Both use Metal. Fast uses less memory and makes more translation errors. Speech recognition always runs locally with Whisper Small."
                ).foregroundStyle(.secondary)
                Button("Restart engine") { studio.retry() }
            }
            Section("Optional cloud translation") {
                SecureField("OpenAI API key", text: $key)
                HStack {
                    Button("Save in Keychain") {
                        feedback = Key.save(key) ? "Key saved." : "Could not save key."
                        key = ""
                    }.disabled(key.isEmpty || studio.preview)
                    Button("Remove key") {
                        studio.configureCloud(false)
                        feedback = Key.save("") ? "Key removed." : "Could not remove key."
                    }.disabled(studio.preview)
                    Text(feedback).foregroundStyle(.secondary)
                }
                Toggle(
                    "Use OpenAI for this session",
                    isOn: Binding(
                        get: { studio.cloud },
                        set: {
                            studio.configureCloud($0)
                            if $0 && !studio.cloud { feedback = "Key required." }
                        })
                )
                .disabled(studio.preview || studio.live)
                Text(
                    "Sends transcripts from both live sources to GPT-4.1 mini. Charges may apply. Typed text, audio and Assist stay local."
                ).foregroundStyle(.secondary)
            }
        }
    }
    var profile: some View {
        Group {
            Section("Conversation Assist") {
                Toggle("Suggest private replies", isOn: $studio.prefs.assist)
                Picker("Tone", selection: $studio.prefs.style) {
                    ForEach(["auto", "friendly", "playful", "polite", "brief"], id: \.self) {
                        Text($0.capitalized)
                    }
                }
                Picker("Proficiency", selection: $studio.prefs.level) {
                    ForEach(["adaptive", "beginner", "intermediate", "advanced"], id: \.self) {
                        Text($0.capitalized)
                    }
                }
                Toggle("Wait for a pause before follow-up questions", isOn: $studio.prefs.quiet)
                TextField("Interests", text: $interests, prompt: Text("Music, hiking, photography…"))
                    .onChange(of: interests) {
                        interests = String(interests.unicodeScalars.prefix(200))
                    }
                Text(
                    "Interests are stored locally in plain text. Adaptive mode uses phrases you say and your Easier or Harder choices for this session."
                ).foregroundStyle(.secondary)
            }
            if !studio.recent.isEmpty {
                Section("Recent suggestions") {
                    ForEach(Array(studio.recent.enumerated()), id: \.offset) { _, row in
                        VStack(alignment: .leading) {
                            Button(row.text) { studio.explain(row) }.buttonStyle(.link)
                            Text(row.meaning)
                            if studio.phrase == row.text { Text(studio.detail).foregroundStyle(.secondary) }
                        }
                    }
                }
            }
        }
    }

    var appearance: some View {
        Group {
            Section {
                Picker("Theme", selection: $studio.prefs.theme) {
                    ForEach(["System", "Light", "Dark"], id: \.self) { Text($0) }
                }.pickerStyle(.segmented)
                Toggle("Furigana, pinyin and Korean romanization", isOn: $studio.prefs.readings)
                Slider(value: $studio.prefs.font, in: 16...36, step: 1) {
                    Text("Caption size · \(Int(studio.prefs.font)) pt")
                }
            }
            Section {
                Text(
                    "Drag the top of floating captions to move them. Resize at an edge. When locked, clicks pass through to the game. Unlock from the heart in the menu bar."
                ).foregroundStyle(.secondary)
            }
        }
    }

    var chat: some View {
        Section("VRChat chatbox") {
            Toggle(
                "Send my translated speech",
                isOn: Binding(
                    get: { studio.osc },
                    set: { if $0 { studio.confirmOSC = true } else { studio.osc = false } })
            )
            .disabled(!studio.translating || studio.preview || !(1...65535).contains(studio.prefs.port))
            .alert("Send your translated speech to VRChat?", isPresented: $studio.confirmOSC) {
                Button("Enable for this session") { studio.osc = true }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text(
                    "Anyone who can see your chatbox may read it. Recognition can be wrong. Only live microphone translations are eligible."
                )
            }
            LabeledContent("Local UDP port") {
                TextField("Port", value: $studio.prefs.port, format: .number.grouping(.never))
                    .frame(width: 80).disabled(studio.osc)
            }
            if !(1...65535).contains(studio.prefs.port) {
                Text("Use a port from 1 to 65535.").foregroundStyle(.red)
            }
            Text(
                "Enable OSC in VRChat and use its receiving port. The default is 9000 on 127.0.0.1. UDP does not confirm delivery. Stopping audio disables sending."
            ).foregroundStyle(.secondary)
            Text(
                "Other people’s speech, typed text and suggested replies always stay out of the chatbox."
            ).foregroundStyle(.secondary)
        }
    }
}
