import XCTest
@testable import RemiCompanionKit

final class ModelsTests: XCTestCase {
    func testDecodeCompanionStateFixture() throws {
        let data = try Data(contentsOf: fixtureURL())
        let state = try JSONDecoder().decode(CompanionState.self, from: data)
        XCTAssertEqual(state.date, "2026-12-31")
        XCTAssertEqual(state.usage, Usage(seconds: 12.5, turns: 2, wakes: 1))
        XCTAssertEqual(state.secondsUsed, 12.5)
        XCTAssertEqual(state.turns, 2)
        XCTAssertEqual(state.wakes, 1)
        XCTAssertEqual(state.dailyLimitMin, 30)
        XCTAssertEqual(state.bedtime, Bedtime(start: "21:00", end: "07:00"))
        XCTAssertNil(state.blocked)
        XCTAssertEqual(state.recent.count, 1)
        XCTAssertEqual(state.recent.first?.user, "Zdravo Remi")
        XCTAssertEqual(state.recent.first?.assistant, "Ćao! Ja sam Remi.")
        XCTAssertEqual(state.pairing.host, "192.168.1.10")
        XCTAssertEqual(state.pairing.port, 8770)
        XCTAssertEqual(state.pairing.wsUrl, "ws://192.168.1.10:8770/ws")
        XCTAssertEqual(state.pairing.apiBase, "http://192.168.1.10:8770/v1")
        XCTAssertEqual(
            state.pairing.simUrl,
            "http://192.168.1.10:8770/sim?token=test-token-0123456789abcdef"
        )
        XCTAssertEqual(
            state.pairing.companionUrl,
            "http://192.168.1.10:8770/companion?token=test-token-0123456789abcdef"
        )
        XCTAssertTrue(state.robots.isEmpty)
    }

    func testDecodeNullableFieldsAndRobots() throws {
        let json = """
        {"date":"2026-12-31","usage":{"seconds":1.0,"turns":0,"wakes":0},
         "seconds_used":1.0,"turns":0,"wakes":0,"daily_limit_min":0,"remaining_min":null,
         "bedtime":{"start":"","end":""},"blocked":"bedtime","recent":[],
         "pairing":{"host":"h","port":8770,"token":"t","ws_url":"ws://h:8770/ws",
         "api_base":"http://h:8770/v1","qr":"remi://pair?host=h&port=8770&token=t",
         "portal_url":"http://192.168.4.1/?host=h&port=8770&token=t",
         "companion_url":"http://h:8770/companion?token=t","sim_url":"http://h:8770/sim?token=t"},
         "robots":[{"id":"1","remote":"('192.168.1.50', 54321)","connected_at":"2026-12-31T10:05:00+00:00"}]}
        """
        let state = try JSONDecoder().decode(CompanionState.self, from: Data(json.utf8))
        XCTAssertNil(state.remainingMin)
        XCTAssertEqual(state.blocked, "bedtime")
        XCTAssertEqual(state.robots.first?.id, "1")
        XCTAssertEqual(state.robots.first?.connectedAt, "2026-12-31T10:05:00+00:00")
    }

    func testParentalPatchEncodingUsesSnakeCaseAndOmitsNil() throws {
        let patch = ParentalSettingsPatch(dailyLimitMin: 15, bedtimeStart: "20:30", bedtimeEnd: nil)
        let data = try JSONEncoder().encode(patch)
        let object = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        XCTAssertEqual(object["daily_limit_min"] as? Int, 15)
        XCTAssertEqual(object["bedtime_start"] as? String, "20:30")
        XCTAssertNil(object["bedtime_end"])

        let decoded = try JSONDecoder().decode(
            ParentalSettingsPatch.self,
            from: Data("{\"bedtime_end\":\"06:30\"}".utf8)
        )
        XCTAssertNil(decoded.dailyLimitMin)
        XCTAssertEqual(decoded.bedtimeEnd, "06:30")
    }
}
