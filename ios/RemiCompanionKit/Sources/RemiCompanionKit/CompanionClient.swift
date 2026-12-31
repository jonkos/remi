import Foundation

/// Greške mreže/dekodiranja za companion API.
public enum CompanionError: Error, LocalizedError, Equatable {
    case invalidURL
    case badStatus(Int)
    case transport(String)
    case decoding(String)

    public var errorDescription: String? {
        switch self {
        case .invalidURL:
            return "Neispravan URL servera."
        case .badStatus(let code):
            return "Server je vratio HTTP \(code)."
        case .transport(let message):
            return "Mrežna greška: \(message)"
        case .decoding(let message):
            return "Neispravan odgovor servera: \(message)"
        }
    }
}

/// Mali klijent za companion API (LAN, Bearer token).
///
/// Rute (vidi `docs/PROTOCOL.md`, sekcija 4.1):
/// - `GET  /api/companion/state`
/// - `POST /api/companion/settings`
public struct CompanionClient {
    public let baseURL: URL
    public let token: String
    private let session: URLSession

    public init(baseURL: URL, token: String, session: URLSession = .shared) {
        self.baseURL = baseURL
        self.token = token
        self.session = session
    }

    public init?(pairing: RemiPairing, session: URLSession = .shared) {
        guard let base = pairing.baseURL else { return nil }
        self.init(baseURL: base, token: pairing.token, session: session)
    }

    /// URL za dati API path (bez tokena u URL-u; token ide u Authorization header).
    public func endpoint(_ path: String) -> URL? {
        var components = URLComponents(url: baseURL, resolvingAgainstBaseURL: false)
        components?.path = "/" + path.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        return components?.url
    }

    /// `GET /api/companion/state` kao URLRequest (Bearer token).
    public func stateRequest() -> URLRequest? {
        guard let url = endpoint("api/companion/state") else { return nil }
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        return request
    }

    /// `POST /api/companion/settings` kao URLRequest (JSON telo, Bearer token).
    public func settingsRequest(_ patch: ParentalSettingsPatch) throws -> URLRequest {
        guard let url = endpoint("api/companion/settings") else { throw CompanionError.invalidURL }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONEncoder().encode(patch)
        return request
    }

    /// Učitaj trenutno stanje (upotreba, limiti, poslednji razgovori, uparivanje, roboti).
    public func fetchState() async throws -> CompanionState {
        guard let request = stateRequest() else { throw CompanionError.invalidURL }
        let (data, response) = try await perform(request)
        return try decode(CompanionState.self, from: data, response: response)
    }

    /// Izmeni roditeljska podešavanja (parcijalno: samo poslata polja).
    public func updateSettings(_ patch: ParentalSettingsPatch) async throws -> ParentalPatchResponse {
        let request = try settingsRequest(patch)
        let (data, response) = try await perform(request)
        return try decode(ParentalPatchResponse.self, from: data, response: response)
    }

    private func perform(_ request: URLRequest) async throws -> (Data, URLResponse) {
        do {
            return try await session.data(for: request)
        } catch {
            throw CompanionError.transport(error.localizedDescription)
        }
    }

    private func decode<T: Decodable>(_ type: T.Type, from data: Data, response: URLResponse) throws -> T {
        if let http = response as? HTTPURLResponse, !(200...299).contains(http.statusCode) {
            throw CompanionError.badStatus(http.statusCode)
        }
        do {
            return try JSONDecoder().decode(type, from: data)
        } catch {
            throw CompanionError.decoding(String(describing: error))
        }
    }
}
