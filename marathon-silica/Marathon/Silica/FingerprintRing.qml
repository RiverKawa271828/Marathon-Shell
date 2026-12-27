import QtQuick
import QtQuick.Shapes

// The outline stays inside the physical sensor bounds. Only the glow
// extends past them, so callers can keep using panel coordinates.
Rectangle {
    id: ring

    height: width
    radius: width / 2
    color: "transparent"
    border.width: Math.max(4, Math.round(width * 0.055))

    Shape {
        anchors.centerIn: parent
        width: ring.width * 1.32
        height: width
        z: -1
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            strokeColor: "transparent"
            fillGradient: RadialGradient {
                centerX: ring.width * 0.66
                centerY: centerX
                centerRadius: centerX
                focalX: centerX
                focalY: centerY

                GradientStop {
                    position: 0.52
                    color: "transparent"
                }
                GradientStop {
                    position: 0.72
                    color: Qt.alpha(ring.border.color, 0.52)
                }
                GradientStop {
                    position: 0.84
                    color: Qt.alpha(ring.border.color, 0.22)
                }
                GradientStop {
                    position: 1
                    color: "transparent"
                }
            }
            PathAngleArc {
                centerX: ring.width * 0.66
                centerY: centerX
                radiusX: centerX
                radiusY: radiusX
                sweepAngle: 360
            }
        }
    }
}
