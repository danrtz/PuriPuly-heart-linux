import AppKit
import Security

let validationDirectory: String? =
    CommandLine.arguments.contains("--validate-ui") ? ProcessInfo.processInfo.environment["PURI_QA_DIR"] : nil

struct Ruby: Codable, Hashable, Sendable {
    var text: String
    var reading: String
}

struct Phrase: Codable, Hashable, Sendable {
    var text: String
    var pronunciation: String
    var meaning: String
}

struct Event: Codable, Sendable {
    var kind: String
    var channel: String?
    var source: String?
    var target: String?
    var sourceLang: String?
    var targetLang: String?
    var origin: String?
    var first: [Ruby]?
    var second: [Ruby]?
    var asr: Int?
    var ms: Int?
    var message: String?
    var rows: [Phrase]?
    var recent: [Phrase]?
    var steps: [String: Int]?
    var phrase: String?
    var token: String?
    var seq: Int?
    var codes: [String]?
    var flag: Bool?
}

struct Line: Identifiable {
    let id = UUID()
    let time = Date()
    var data: Event
    var mine: Bool { data.channel == "self" }
}

enum Key {
    static var query: [String: Any] {
        [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: "app.puripuly.heart.macos", kSecAttrAccount as String: "openai",
        ]
    }
    static func get() -> String? {
        var item: CFTypeRef?
        var q = query
        q[kSecReturnData as String] = true
        guard SecItemCopyMatching(q as CFDictionary, &item) == errSecSuccess, let bytes = item as? Data else {
            return nil
        }
        return String(data: bytes, encoding: .utf8)
    }
    static func save(_ token: String) -> Bool {
        if token.isEmpty {
            let result = SecItemDelete(query as CFDictionary)
            return result == errSecSuccess || result == errSecItemNotFound
        }
        let secret = [kSecValueData as String: Data(token.utf8)]
        let status = SecItemUpdate(query as CFDictionary, secret as CFDictionary)
        if status == errSecItemNotFound {
            var q = query
            q[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
            return SecItemAdd(q.merging(secret) { _, v in v } as CFDictionary, nil) == errSecSuccess
        }
        return status == errSecSuccess
    }
}

enum Chatbox {
    static func message(_ event: Event, enabled: Bool, token: String) -> String? {
        guard enabled, !token.isEmpty, event.kind == "caption", event.channel == "self",
            event.origin == "live", event.token == token, let src = event.sourceLang,
            let dst = event.targetLang,
            !src.isEmpty, !dst.isEmpty, src != dst,
            let text = event.target?.trimmingCharacters(in: .whitespacesAndNewlines),
            !text.isEmpty, !text.contains("\0")
        else { return nil }
        return text
    }

    static func pages(_ input: String) -> [String] {
        var all = [String]()
        var rest = ""
        for c in input where String(c).utf16.count <= 144 {
            if rest.utf16.count + String(c).utf16.count > 144 {
                all.append(rest)
                rest = ""
            }
            rest.append(c)
        }
        if !rest.isEmpty { all.append(rest) }
        return all
    }

    static func packet(_ text: String) -> Data {
        var bytes = Data()
        for value in ["/chatbox/input", ",sTF", text] {
            bytes.append(contentsOf: value.utf8)
            repeat { bytes.append(0) } while !bytes.count.isMultiple(of: 4)
        }
        return bytes
    }

    static func send(_ text: String, port: UInt16) throws {
        let fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP)
        guard fd >= 0 else { throw HeartError("Cannot open the OSC socket.") }
        defer { close(fd) }
        var addr = sockaddr_in()
        addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = port.bigEndian
        addr.sin_addr.s_addr = inet_addr("127.0.0.1")
        let data = packet(text)
        let sent = withUnsafePointer(to: &addr) { p in
            p.withMemoryRebound(to: sockaddr.self, capacity: 1) { sa in
                data.withUnsafeBytes {
                    sendto(fd, $0.baseAddress, data.count, 0, sa, socklen_t(MemoryLayout<sockaddr_in>.size))
                }
            }
        }
        if sent != data.count { throw HeartError("OSC datagram failed.") }
    }
}

@MainActor final class Engine {
    var receive: ((Event) -> Void)?
    var exit: (() -> Void)?
    private var process: Process?
    private var input: FileHandle?
    private var writer = DispatchQueue(label: "PuriPuly.write")
    private var runID = UUID()
    private(set) var started = false
    var pid: Int32? { process?.processIdentifier }

    func start(size: String, desktop: Bool = false) throws {
        stop()
        signal(SIGPIPE, SIG_IGN)
        let id = runID
        let root = Bundle.main.resourceURL!.appending(path: "Engine")
        let p = Process()
        p.executableURL = root.appending(path: "runtime/bin/python3.14")
        p.arguments = ["-I", "-B", "-u", root.appending(path: desktop ? "display.py" : "heart.py").path]
        p.environment = [
            "PURI_SIZE": size, "HOME": NSHomeDirectory(), "PATH": "/usr/bin:/bin",
            "LC_CTYPE": "UTF-8", "TMPDIR": NSTemporaryDirectory(), "HF_HUB_DISABLE_TELEMETRY": "1",
        ]
        let pipe = Pipe()
        let out = Pipe()
        p.standardInput = pipe
        p.standardOutput = out
        p.currentDirectoryURL = root
        p.standardError = FileHandle.nullDevice
        if let dir = validationDirectory {
            p.environment?["PURI_QA_DIR"] = dir
            p.standardError = FileHandle.standardError
        }
        p.terminationHandler = { [weak self] _ in
            Task { @MainActor in
                guard let self, self.runID == id else { return }
                self.started = false
                self.exit?()
            }
        }
        try p.run()
        started = true
        process = p
        input = pipe.fileHandleForWriting
        writer = DispatchQueue(label: "PuriPuly.write")
        let handle = out.fileHandleForReading
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            var pending = Data()
            let decoder = JSONDecoder()
            while true {
                let bytes = handle.availableData
                if bytes.isEmpty { break }
                pending.append(bytes)
                while let newline = pending.firstIndex(of: 10) {
                    let line = pending[..<newline]
                    if let event = try? decoder.decode(Event.self, from: line) {
                        Task { @MainActor [weak self] in
                            guard let self, runID == id else { return }
                            receive?(event)
                        }
                    }
                    pending.removeSubrange(...newline)
                }
            }
        }
    }

    func send(_ value: [String: Any]) {
        guard let input, let data = try? JSONSerialization.data(withJSONObject: value) else { return }
        writer.async { try? input.write(contentsOf: data + [10]) }
    }

    func forward(_ event: Event) {
        var body = event
        body.token = nil
        guard let input, let data = try? JSONEncoder().encode(body) else { return }
        writer.async { try? input.write(contentsOf: data + [10]) }
    }

    func disconnect() {
        runID = UUID()
        try? input?.close()
        input = nil
        started = false
    }

    func stop() {
        runID = UUID()
        let old = process
        if let old, old.isRunning {
            old.terminate()
            DispatchQueue.global().asyncAfter(deadline: .now() + 2) {
                if old.isRunning { kill(old.processIdentifier, SIGKILL) }
            }
        }
        input = nil
        process = nil
        started = false
    }
}
