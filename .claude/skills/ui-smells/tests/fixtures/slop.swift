import SwiftUI
struct StatusView: View {
    var body: some View {
        Image(systemName: "circle.fill").symbolEffect(.pulse) // expect: pulse-dot
        Text("Recording").foregroundStyle(Color.purple) // expect: purple-hex
        LinearGradient(colors: [.blue, .teal], startPoint: .topLeading, endPoint: .bottomTrailing) // expect: diagonal-gradient
        Text("Notes").background(.ultraThinMaterial) // expect: glass
        Circle().opacity(0.5).animation(.easeInOut.repeatForever(), value: on) // expect: unmotivated-motion
    }
}
