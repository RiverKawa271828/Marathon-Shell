import QtQuick
import QtQuick.Shapes

// The outline stays inside the physical sensor bounds. Only the glow
// extends past them, so callers can keep using panel coordinates.
Rectangle {
    id: ring

    height: width
    radius: width / 2
    color: "transparent"
    border.width: Math.max(3, Math.round(width * 0.037))

    Shape {
        anchors.centerIn: parent
        width: ring.width * 1.22
        height: width
        z: -1
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            strokeColor: "transparent"
            fillGradient: RadialGradient {
                centerX: ring.width * 0.61
                centerY: centerX
                centerRadius: centerX
                focalX: centerX
                focalY: centerY

                GradientStop {
                    position: 0.62
                    color: "transparent"
                }
                GradientStop {
                    position: 0.79
                    color: Qt.alpha(ring.border.color, 0.32)
                }
                GradientStop {
                    position: 0.88
                    color: Qt.alpha(ring.border.color, 0.12)
                }
                GradientStop {
                    position: 1
                    color: "transparent"
                }
            }
            PathAngleArc {
                centerX: ring.width * 0.61
                centerY: centerX
                radiusX: centerX
                radiusY: radiusX
                sweepAngle: 360
            }
        }
    }
}
