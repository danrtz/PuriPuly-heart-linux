import SwiftUI
import AVFoundation

let languages = ["en":"English","ja":"Japanese","zh":"Mandarin","ko":"Korean","fr":"French","es":"Spanish","de":"German","pt":"Portuguese","it":"Italian","nl":"Dutch","ru":"Russian","ar":"Arabic","tr":"Turkish","th":"Thai","id":"Indonesian","vi":"Vietnamese","hi":"Hindi","pl":"Polish","uk":"Ukrainian","sv":"Swedish"]
struct Preferences: Codable, Equatable {
    var me = "en"
    var peer = "ja"
    var outgoing = "ja"
    var incoming = "en"
    var size = "dialogue"
    var assist = false
    var quiet = true
    var readings = true
    var style = "auto"
    var level = "adaptive"
    var interests = ""
    var theme = "System"
    var font = 21.0
    var port = 9000
    var colorScheme: ColorScheme? { theme == "System" ? nil : theme == "Light" ? .light : .dark }
}

@MainActor @Observable final class Studio {
    var prefs = Preferences() {
        didSet {
            if !preview { UserDefaults.standard.set(try? JSONEncoder().encode(prefs), forKey:"preferences") }
            if oldValue.size != prefs.size && health != nil { restart() }
            else if oldValue.me != prefs.me || oldValue.peer != prefs.peer || oldValue.incoming != prefs.incoming || oldValue.outgoing != prefs.outgoing || oldValue.assist != prefs.assist ||
                       oldValue.interests != prefs.interests || oldValue.level != prefs.level || oldValue.quiet != prefs.quiet ||
                       oldValue.style != prefs.style {
                if oldValue.me != prefs.me || oldValue.outgoing != prefs.outgoing { osc = false }
                reconfigure()
            }
            if oldValue.port != prefs.port { osc = false }
        }
    }
    var steps = [String:Int]()
    var preview: Bool { CommandLine.arguments.contains("--showcase") }
    var welcome = !UserDefaults.standard.bool(forKey:"introduced")
    var showSettings = false
    var page = 0
    var translating = true {
        didSet {
            if !translating { osc = false }
            reconfigure()
        }
    }
    var requesting = false
    var confirmOSC = false
    var live = false
    var mic = true
    var playback = true
    var selected: AudioObjectID = 0
    var selectedPath: String?
    var sources: [PlaybackSource] = []
    var issue = ""
    var stage = ""
    var ready = false
    var sample = false
    var cloud = false
    var osc = false { didSet { invalidateOSC() } }
    var unlocked = true
    var floating = false
    var expanded = true
    var showAssist = true
    var history = [Line]()
    var options = [Phrase]()
    var recent = [Phrase]()
    var detail = ""
    var phrase = ""
    var draft = ""
    var pending = ""
    var typedPeer = true
    var micMeter: Float = 0
    var appMeter: Float = 0
    var route = ""
    var current: Line? { history.last }
    var effective: PlaybackSource? { sources.first { selected == 0 ? $0.isVRChat : ($0.id == selected && $0.path == selectedPath) } }
    var mode: String { cloud ? "Cloud translation" : prefs.size == "compact" ? "Local · 1.7B" : "Local · 4B" }
    let engine = Engine()
    let inputs = Inputs()
    private var epoch = UUID()
    private var oscID = UUID().uuidString
    private var oscTask: Task<Void,Never>?
    private var routeID = ""
    private var health: Task<Void,Never>?
    private var retries = 0
    private var lastPacket = Date()
    private var activeMic = Date()
    private var activeApp = Date()
    private var audibleApp = Date()
    private var warned = false
    private var lastAttempt = Date.distantPast
    private var sleeping = false
    private var lastSend = Date.distantPast
    private var lastSequence = 0
    private var secret = ""
    private var overlay: NSPanel?
    private var inferenceStarted: Date?

    func start() {
        if health != nil { return }
        if !preview {
            if let data = UserDefaults.standard.data(forKey:"preferences"),
               let saved = try? JSONDecoder().decode(Preferences.self,from:data) { prefs = saved }
        } else {
            welcome = true
            prefs.assist = true
            prefs.theme = "Light"
        }
        engine.receive = { [weak self] in self?.handle($0) }
        engine.exit = { [weak self] in self?.failed() }
        refresh()
        restart()
        health = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for:.seconds(2))
                guard let self, !Task.isCancelled else { return }
                tick()
            }
        }
        let center = NSWorkspace.shared.notificationCenter
        center.addObserver(forName:NSWorkspace.willSleepNotification,object:nil,queue:.main) { [weak self] _ in
            Task { @MainActor in self?.sleep() }
        }
        center.addObserver(forName:NSWorkspace.didWakeNotification,object:nil,queue:.main) { [weak self] _ in
            Task { @MainActor in self?.wake() }
        }
        NotificationCenter.default.addObserver(forName:NSApplication.willTerminateNotification,object:nil,queue:.main) { [weak self] _ in
            MainActor.assumeIsolated { self?.shutdown() }
        }
    }

    func pairLanguages() {
        var settings = prefs
        settings.outgoing = prefs.peer
        settings.incoming = prefs.me
        prefs = settings
    }

    func finishWelcome() {
        if welcome && !UserDefaults.standard.bool(forKey:"introduced") { pairLanguages() }
        welcome = false
        if !preview { UserDefaults.standard.set(true,forKey:"introduced") }
    }

    func shutdown() { health?.cancel(); inputs.stop(); engine.stop() }
    func sleep() {
        sleeping = true
        stop()
        engine.stop()
        ready = false
    }
    func wake() {
        if !sleeping { return }
        sleeping = false
        restart()
        issue = "Mac woke up. Start again when you’re ready to use audio."
    }

    func retry() { retries = 0; issue = ""; restart() }

    func restart() {
        ready = false
        pending = ""
        inferenceStarted = nil
        stage = "Starting the engine…"
        options = []
        recent = []
        sample = false
        lastPacket = Date()
        lastSequence = 0
        invalidateOSC()
        do { try engine.start(size:prefs.size) }
        catch { issue = "The bundled engine could not start. \(error.localizedDescription)"; stage = "" }
    }

    func failed() {
        guard !sleeping else { return }
        retries += 1
        if retries <= 3 {
            issue = "The local engine stopped. Reconnecting…"
            restart()
        } else {
            stop()
            engine.stop()
            ready = false
            stage = ""
            issue = "The engine could not recover. Restart it in Settings."
        }
    }

    func configureCloud(_ on: Bool) {
        secret = on ? Key.get() ?? "" : ""
        cloud = on && !secret.isEmpty
        if on && !cloud { issue = "Save your API key in Keychain first." }
        reconfigure()
    }

    func reconfigure() {
        recent = []
        options = []
        detail = ""
        pending = ""
        invalidateOSC()
        guard ready else { return }
        engine.send(["cmd":"configure","translate":translating,"assist":prefs.assist && translating,"me":prefs.me,"peer":prefs.peer,
                     "profile":["level":prefs.level,"style":prefs.style,"quiet_followup":prefs.quiet,
                                "interests":String(prefs.interests.prefix(200))] as [String:Any],
                     "outgoing":prefs.outgoing,"incoming":prefs.incoming,"steps":steps,"secret":secret,"cloud":cloud])
    }

    func invalidateOSC() {
        oscTask?.cancel()
        oscID = UUID().uuidString
    }

    func sendIfEligible(_ e: Event) {
        guard live, mic, translating, !preview, let port = UInt16(exactly:prefs.port), port > 0,
              let text = Chatbox.message(e,enabled:osc,token:oscID) else { return }
        oscTask?.cancel()
        let id = oscID
        oscTask = Task {
            for page in Chatbox.pages(text) {
                let wait = 1.55 + lastSend.timeIntervalSinceNow
                if wait > 0 { try? await Task.sleep(for:.seconds(wait)) }
                guard !Task.isCancelled, osc, id == oscID, live else { return }
                do { try Chatbox.send(page,port:port); lastSend = Date() }
                catch { issue = error.localizedDescription }
            }
        }
    }

    func handle(_ event: Event) {
        lastPacket = Date()
        switch event.kind {
        case "ready":
            ready = true
            stage = ""
            if issue.contains("Reconnecting") { issue = "Engine reconnected." }
            reconfigure()
        case "stage": stage = event.message ?? ""; inferenceStarted = inferenceStarted ?? Date()
        case "idle": stage = ""; pending = ""; sample = false; inferenceStarted = nil
        case "original": pending = event.source ?? ""
        case "notice": issue = event.message ?? ""
        case "failure": failed()
        case "clear": options = []; detail = ""; phrase = ""
        case "expired": options = []; recent = []; detail = ""
        case "levels":
            steps = event.steps ?? [:]
        case "caption":
            guard let seq = event.seq, seq > lastSequence else { return }
            lastSequence = seq
            retries = 0
            pending = ""
            history.append(Line(data:event))
            if history.count > 200 { history.removeFirst() }
            sendIfEligible(event)
        case "replies":
            guard prefs.assist, event.seq == lastSequence else { return }
            options = event.rows ?? []
            recent = event.recent ?? []
        case "explanation":
            if phrase == event.phrase { detail = event.message ?? "" }
        default: break
        }
    }

    func explain(_ p: Phrase) {
        phrase = p.text
        detail = "Looking up this phrase…"
        engine.send(["cmd":"explain","text":p.text])
    }
    func adjust(_ delta: Int) { engine.send(["cmd":"adjust","delta":delta]) }
    func clear() { history = []; reconfigure() }
    func type(_ text:String, peer:Bool) {
        let cleaned = String(text.trimmingCharacters(in:.whitespacesAndNewlines).prefix(800))
        guard ready, !cleaned.isEmpty else { return }
        engine.send(["cmd":"text","text":cleaned,"channel":peer ? "peer":"self"])
        draft = ""
        stage = translating ? "Translating…" : "Processing…"
    }

    func fixture(_ lang:String) {
        guard !live, ready, !sample else { return }
        sample = true
        stage = "Reading the sample…"
        if prefs.me != "en" || prefs.peer != "ja" || prefs.incoming != "en" || prefs.outgoing != "ja" {
            issue = "Samples use English and Japanese. Select that language pair first."
            sample = false
            stage = ""
            return
        }
        translating = true
        do {
            let audio = try AVAudioFile(forReading:Bundle.main.resourceURL!.appending(path:"Samples/\(lang).wav"))
            guard let b = AVAudioPCMBuffer(pcmFormat: audio.processingFormat, frameCapacity: AVAudioFrameCount(audio.length)) else { throw HeartError("Missing fixture.") }
            try audio.read(into:b)
            guard let f = b.floatChannelData?[0] else { throw HeartError("Could not read fixture.") }
            var data = Data(bytes:f,count:Int(b.frameLength)*4)
            data.append(Data(count:32768))
            for i in stride(from:0,to:data.count,by:8192) {
                engine.send(["cmd":"audio","origin":"fixture","channel":lang == "en" ? "self":"peer",
                             "pcm":data[i..<min(i+8192,data.count)].base64EncodedString()])
            }
        } catch { issue = error.localizedDescription; sample = false; stage = "" }
    }

    func refresh() {
        let list = PlaybackSource.active()
        if sources != list { sources = list }
    }
    func tick() {
        guard !sleeping else { return }
        refresh()
        if engine.started {
            if Date().timeIntervalSince(lastPacket) > 40 || (inferenceStarted?.timeIntervalSinceNow ?? 0) < -50 { failed() }
            else { engine.send(["cmd":"ping"]) }
        }
        guard live, ready else { return }
        let missingMic = mic && (!inputs.micRunning || Date().timeIntervalSince(activeMic) > 5)
        let missingTap = playback && effective != nil && (!inputs.playbackRunning || Date().timeIntervalSince(activeApp) > 6)
        if playback && inputs.playbackRunning && !warned && Date().timeIntervalSince(audibleApp) > 12 {
            issue = "Playback is silent. Check the source and System Audio Recording access in Privacy & Security."
            warned = true
        }
        if routeID != signature || ((missingMic || missingTap) && Date().timeIntervalSince(lastAttempt) > 7) { connect() }
    }

    var signature: String {
        let device = PlaybackSource.property(1,kAudioHardwarePropertyDefaultInputDevice)
        let out = PlaybackSource.property(1,kAudioHardwarePropertyDefaultOutputDevice)
        return "\(mic)-\(device)-\(playback)-\(effective?.id ?? 0)-\(out)"
    }

    func toggleLane(mine: Bool) async {
        guard !requesting, ready, !preview, !sample else { return }
        requesting = true
        defer { requesting = false }
        let nextMic = mine ? !(live && mic) : live && mic
        let nextApp = mine ? live && playback : !(live && playback)
        if nextMic, !(await AVCaptureDevice.requestAccess(for:.audio)) {
            issue = "Microphone access is off. Allow access in Privacy & Security."
            return
        }
        guard !sleeping else { return }
        if !nextMic && !nextApp { stop(); return }
        issue = ""
        if !nextMic { osc = false }
        mic = nextMic
        playback = nextApp
        live = true
        refresh()
        connect()
    }

    func begin() async {
        guard ready, !preview, !live, mic || playback else { return }
        issue = ""
        if mic, !(await AVCaptureDevice.requestAccess(for:.audio)) {
            issue = "Microphone access is off. Allow access in Privacy & Security or turn off the microphone."
            return
        }
        guard !sleeping else { return }
        live = true
        refresh()
        connect()
    }

    func connect() {
        inputs.stop()
        epoch = UUID()
        routeID = signature
        lastAttempt = Date()
        micMeter = 0
        appMeter = 0
        route = ""
        activeMic = Date()
        activeApp = Date()
        audibleApp = Date()
        warned = false
        reconfigure()
        if mic {
            do { try inputs.microphone(feed(true)) } catch { issue = error.localizedDescription }
        }
        if playback {
            guard let chosen = effective else { route = "Waiting for playback"; return }
            do { try inputs.playback(chosen,feed(false)); route = chosen.name }
            catch { issue = error.localizedDescription }
        }
    }

    func feed(_ mine: Bool) -> PCMFeed {
        let id = epoch
        return PCMFeed { [weak self] bytes, level in
            Task { @MainActor [weak self] in
                guard let self, self.live, self.epoch == id, self.ready else { return }
                if mine { self.micMeter = level; self.activeMic = Date() }
                else { self.appMeter = level; self.activeApp = Date(); if level > 0.00001 { self.audibleApp = Date() } }
                self.engine.send(["cmd":"audio","origin":"live","channel":mine ? "self":"peer",
                                  "token":mine && self.osc ? self.oscID:"",
                                  "pcm":bytes.base64EncodedString()])
            }
        }
    }

    func stop() {
        live = false
        osc = false
        inputs.stop()
        epoch = UUID()
        micMeter = 0
        appMeter = 0
        route = ""
        reconfigure()
    }

    func showPanel() {
        if floating { overlay?.orderOut(nil); floating = false; return }
        if overlay == nil {
            let panel = NSPanel(contentRect:NSRect(x:0,y:0,width:820,height:308),styleMask:[.borderless,.resizable,.nonactivatingPanel],backing:.buffered,defer:false)
            panel.isFloatingPanel = true
            panel.level = .floating
            panel.collectionBehavior = [.canJoinAllSpaces,.fullScreenAuxiliary]
            panel.isMovableByWindowBackground = true
            panel.isOpaque = false
            panel.backgroundColor = .clear
            panel.hasShadow = true
            panel.contentMinSize = NSSize(width:340,height:140)
            panel.contentView = NSHostingView(rootView: Floating(studio:self))
            panel.center()
            panel.setFrameAutosaveName("PuriPuly Captions")
            overlay = panel
        }
        overlay?.orderFrontRegardless()
        floating = true
    }
    func lock() {
        unlocked.toggle()
        overlay?.ignoresMouseEvents = !unlocked
        overlay?.isMovableByWindowBackground = unlocked
    }
}
