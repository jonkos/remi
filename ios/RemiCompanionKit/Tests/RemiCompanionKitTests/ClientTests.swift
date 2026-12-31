import XCTest
@testable import RemiCompanionKit

final class ClientTests: XCTestCase {
    override func tearDown() {
        StubURLProtocol.handler = nil
        super.tearDown()
    }

    func testFetchStateSendsBearerTokenAndDecodes() async throws {
        let fixture = try Data(contentsOf: fixtureURL())
        var seenAuth: String?
        var seenPath: String?
        var seenMethod: String?
        StubURLProtocol.handler = { request in
            seenAuth = request.value(forHTTPHeaderField: "Authorization")
            seenPath = request.url?.path
            seenMethod = request.httpMethod
            return (httpResponse(request), fixture)
        }
        let pairing = RemiPairing(
            host: "192.168.1.10",
            port: 8770,
            token: "test-token-0123456789abcdef"
        )
        let client = try XCTUnwrap(CompanionClient(pairing: pairing, session: makeStubSession()))
        let state = try await client.fetchState()
        XCTAssertEqual(seenAuth, "Bearer test-token-0123456789abcdef")
        XCTAssertEqual(seenPath, "/api/companion/state")
        XCTAssertEqual(seenMethod, "GET")
        XCTAssertEqual(state.dailyLimitMin, 30)
        XCTAssertEqual(
            state.pairing.simUrl,
            "http://192.168.1.10:8770/sim?token=test-token-0123456789abcdef"
        )
    }

    func testUpdateSettingsPostsJSONAndDecodesResponse() async throws {
        var seenAuth: String?
        var seenPath: String?
        var seenMethod: String?
        var seenContentType: String?
        StubURLProtocol.handler = { request in
            seenAuth = request.value(forHTTPHeaderField: "Authorization")
            seenPath = request.url?.path
            seenMethod = request.httpMethod
            seenContentType = request.value(forHTTPHeaderField: "Content-Type")
            let body = Data(
                "{\"ok\":true,\"parental\":{\"daily_limit_min\":15,\"bedtime_start\":\"20:30\",\"bedtime_end\":\"06:30\"}}".utf8
            )
            return (httpResponse(request), body)
        }
        let pairing = RemiPairing(host: "192.168.1.10", port: 8770, token: "tok")
        let client = try XCTUnwrap(CompanionClient(pairing: pairing, session: makeStubSession()))
        let response = try await client.updateSettings(ParentalSettingsPatch(dailyLimitMin: 15))
        XCTAssertEqual(seenMethod, "POST")
        XCTAssertEqual(seenPath, "/api/companion/settings")
        XCTAssertEqual(seenAuth, "Bearer tok")
        XCTAssertEqual(seenContentType, "application/json")
        XCTAssertTrue(response.ok)
        XCTAssertEqual(response.parental.dailyLimitMin, 15)
        XCTAssertEqual(response.parental.bedtimeStart, "20:30")
    }

    func testBadStatusMapsToError() async throws {
        StubURLProtocol.handler = { request in
            (httpResponse(request, status: 401), Data("{}".utf8))
        }
        let pairing = RemiPairing(host: "192.168.1.10", port: 8770, token: "pogresan")
        let client = try XCTUnwrap(CompanionClient(pairing: pairing, session: makeStubSession()))
        do {
            _ = try await client.fetchState()
            XCTFail("Trebalo je da baci gresku")
        } catch let error as CompanionError {
            XCTAssertEqual(error, .badStatus(401))
        }
    }

    func testSettingsRequestBodyIsJSON() throws {
        let pairing = RemiPairing(host: "192.168.1.10", port: 8770, token: "tok")
        let client = try XCTUnwrap(CompanionClient(pairing: pairing))
        let request = try client.settingsRequest(
            ParentalSettingsPatch(dailyLimitMin: 15, bedtimeStart: "20:30")
        )
        let body = try XCTUnwrap(request.httpBody)
        let object = try XCTUnwrap(JSONSerialization.jsonObject(with: body) as? [String: Any])
        XCTAssertEqual(object["daily_limit_min"] as? Int, 15)
        XCTAssertEqual(object["bedtime_start"] as? String, "20:30")
        XCTAssertNil(object["bedtime_end"])
        XCTAssertEqual(request.value(forHTTPHeaderField: "Authorization"), "Bearer tok")
        XCTAssertEqual(request.url?.path, "/api/companion/settings")
    }
}
