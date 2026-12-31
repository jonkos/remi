import Foundation

/// Podaci za uparivanje iz QR koda ili linka iz Remi OS wizard-a.
///
/// Prihvata:
/// - `remi://pair?host=192.168.1.10&port=8770&token=...` (mašinski QR)
/// - `http://192.168.1.10:8770/companion?token=...` (panel na telefonu)
/// - `http://192.168.1.10:8770/sim?token=...` (simulator robota)
public struct RemiPairing: Equatable, Sendable {
    public let host: String
    public let port: Int
    public let token: String

    public init(host: String, port: Int, token: String) {
        self.host = host
        self.port = port
        self.token = token
    }

    /// Parsira QR payload/URL. Vraća `nil` ako nema tokena ili su host/port neispravni.
    public static func parse(_ raw: String) -> RemiPairing? {
        let string = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !string.isEmpty, let components = URLComponents(string: string) else { return nil }
        var values: [String: String] = [:]
        for item in components.queryItems ?? [] {
            if let value = item.value {
                values[item.name] = value
            }
        }
        guard let token = values["token"], !token.isEmpty else { return nil }

        if (components.scheme ?? "").lowercased() == "remi" {
            guard let host = values["host"], !host.isEmpty,
                  let portValue = values["port"], let port = Int(portValue),
                  (1...65535).contains(port) else { return nil }
            return RemiPairing(host: host, port: port, token: token)
        }

        guard let host = components.host, !host.isEmpty else { return nil }
        let port = components.port ?? 8770
        guard (1...65535).contains(port) else { return nil }
        return RemiPairing(host: host, port: port, token: token)
    }

    /// Bazni URL servera (`http://host:port`), bez tokena.
    public var baseURL: URL? {
        var components = URLComponents()
        components.scheme = "http"
        components.host = host
        components.port = port
        return components.url
    }

    /// URL za roditeljski panel sa tokenom (`/companion?token=...`).
    public var companionURL: URL? {
        url(path: "/companion")
    }

    /// URL za simulator robota sa tokenom (`/sim?token=...`).
    public var simURL: URL? {
        url(path: "/sim")
    }

    /// URL na serveru sa tokenom kao query parametrom.
    public func url(path: String) -> URL? {
        var components = URLComponents()
        components.scheme = "http"
        components.host = host
        components.port = port
        components.path = path.hasPrefix("/") ? path : "/" + path
        components.queryItems = [URLQueryItem(name: "token", value: token)]
        return components.url
    }
}
