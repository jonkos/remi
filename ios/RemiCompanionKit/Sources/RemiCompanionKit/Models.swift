import Foundation

// Modeli za `/api/companion/state` i `/api/companion/settings` (Remi OS Protocol v1).
// JSON imena su snake_case; Swift property nazivi su camelCase (CodingKeys mapira).
// Usklađeno sa `remi-os/remi_os/wizard/routes.py::_parental_payload`.

public struct Usage: Codable, Equatable, Sendable {
    public let seconds: Double
    public let turns: Int
    public let wakes: Int
}

public struct Bedtime: Codable, Equatable, Sendable {
    public let start: String
    public let end: String
}

public struct RecentTurn: Codable, Equatable, Sendable {
    public let ts: String
    public let user: String
    public let assistant: String
}

public struct PairingInfo: Codable, Equatable, Sendable {
    public let host: String
    public let port: Int
    public let token: String
    public let wsUrl: String
    public let apiBase: String
    public let qr: String
    public let portalUrl: String
    public let companionUrl: String
    public let simUrl: String

    enum CodingKeys: String, CodingKey {
        case host, port, token, qr
        case wsUrl = "ws_url"
        case apiBase = "api_base"
        case portalUrl = "portal_url"
        case companionUrl = "companion_url"
        case simUrl = "sim_url"
    }
}

public struct ConnectedRobot: Codable, Equatable, Sendable {
    public let id: String
    public let remote: String
    public let connectedAt: String

    enum CodingKeys: String, CodingKey {
        case id, remote
        case connectedAt = "connected_at"
    }
}

/// Odgovor `GET /api/companion/state` (Bearer token).
public struct CompanionState: Codable, Equatable, Sendable {
    public let date: String
    public let usage: Usage
    public let secondsUsed: Double
    public let turns: Int
    public let wakes: Int
    public let dailyLimitMin: Int
    public let remainingMin: Double?
    public let bedtime: Bedtime
    public let blocked: String?
    public let recent: [RecentTurn]
    public let pairing: PairingInfo
    public let robots: [ConnectedRobot]

    enum CodingKeys: String, CodingKey {
        case date, usage, turns, wakes, bedtime, blocked, recent, pairing, robots
        case secondsUsed = "seconds_used"
        case dailyLimitMin = "daily_limit_min"
        case remainingMin = "remaining_min"
    }
}

/// Parcijalna izmena roditeljskih podešavanja (`POST /api/companion/settings`).
public struct ParentalSettingsPatch: Codable, Equatable, Sendable {
    public var dailyLimitMin: Int?
    public var bedtimeStart: String?
    public var bedtimeEnd: String?

    public init(dailyLimitMin: Int? = nil, bedtimeStart: String? = nil, bedtimeEnd: String? = nil) {
        self.dailyLimitMin = dailyLimitMin
        self.bedtimeStart = bedtimeStart
        self.bedtimeEnd = bedtimeEnd
    }

    enum CodingKeys: String, CodingKey {
        case dailyLimitMin = "daily_limit_min"
        case bedtimeStart = "bedtime_start"
        case bedtimeEnd = "bedtime_end"
    }
}

public struct ParentalSettings: Codable, Equatable, Sendable {
    public let dailyLimitMin: Int
    public let bedtimeStart: String
    public let bedtimeEnd: String

    enum CodingKeys: String, CodingKey {
        case dailyLimitMin = "daily_limit_min"
        case bedtimeStart = "bedtime_start"
        case bedtimeEnd = "bedtime_end"
    }
}

/// Odgovor `POST /api/companion/settings`: `{"ok": true, "parental": {...}}`.
public struct ParentalPatchResponse: Codable, Equatable, Sendable {
    public let ok: Bool
    public let parental: ParentalSettings
}
