import XCTest
@testable import RemiCompanionKit

final class PairingTests: XCTestCase {
    func testParseRemiPairScheme() {
        let pairing = RemiPairing.parse("remi://pair?host=192.168.1.10&port=8770&token=abc_123-XYZ")
        XCTAssertEqual(pairing, RemiPairing(host: "192.168.1.10", port: 8770, token: "abc_123-XYZ"))
        XCTAssertEqual(pairing?.baseURL?.absoluteString, "http://192.168.1.10:8770")
        XCTAssertEqual(pairing?.companionURL?.absoluteString, "http://192.168.1.10:8770/companion?token=abc_123-XYZ")
        XCTAssertEqual(pairing?.simURL?.absoluteString, "http://192.168.1.10:8770/sim?token=abc_123-XYZ")
    }

    func testParsePanelAndSimulatorLinks() {
        let companion = RemiPairing.parse("http://192.168.1.10:8770/companion?token=abc_123-XYZ")
        XCTAssertEqual(companion, RemiPairing(host: "192.168.1.10", port: 8770, token: "abc_123-XYZ"))

        let sim = RemiPairing.parse("  http://192.168.1.10:9000/sim?token=tajni  ")
        XCTAssertEqual(sim, RemiPairing(host: "192.168.1.10", port: 9000, token: "tajni"))

        let noPort = RemiPairing.parse("http://remi.local/companion?token=t")
        XCTAssertEqual(noPort, RemiPairing(host: "remi.local", port: 8770, token: "t"))
    }

    func testRejectsInvalidPayloads() {
        XCTAssertNil(RemiPairing.parse(""))
        XCTAssertNil(RemiPairing.parse("nije url"))
        XCTAssertNil(RemiPairing.parse("remi://pair?host=192.168.1.10&port=8770"))
        XCTAssertNil(RemiPairing.parse("remi://pair?host=192.168.1.10&port=notaport&token=t"))
        XCTAssertNil(RemiPairing.parse("remi://pair?host=192.168.1.10&port=70000&token=t"))
        XCTAssertNil(RemiPairing.parse("remi://pair?port=8770&token=t"))
        XCTAssertNil(RemiPairing.parse("http://192.168.1.10:8770/companion"))
    }

    func testTokenIsPercentEncodedInURL() {
        let pairing = RemiPairing(host: "192.168.1.10", port: 8770, token: "a b")
        XCTAssertEqual(pairing.companionURL?.absoluteString, "http://192.168.1.10:8770/companion?token=a%20b")
    }
}
