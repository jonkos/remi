// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "RemiCompanionKit",
    platforms: [
        .iOS(.v16),
        .macOS(.v13),
    ],
    products: [
        .library(name: "RemiCompanionKit", targets: ["RemiCompanionKit"]),
    ],
    targets: [
        .target(name: "RemiCompanionKit"),
        .testTarget(
            name: "RemiCompanionKitTests",
            dependencies: ["RemiCompanionKit"]
        ),
    ]
)
