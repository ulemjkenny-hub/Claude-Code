"""Draw a 0..1 grid over a picture, to read off crop, cut, focus and box values."""
import sys
import cv2


def main():
    src, out = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "grid.jpg"
    a = cv2.imread(src, cv2.IMREAD_COLOR)
    if a is None:
        sys.exit(f"cannot read {src}")
    k = 1400 / max(a.shape[:2])
    a = cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    h, w = a.shape[:2]
    for i in range(1, 20):
        big = i % 2 == 0
        for p, q, at in (((int(w * i / 20), 0), (int(w * i / 20), h), (int(w * i / 20) + 3, 16)), ((0, int(h * i / 20)), (w, int(h * i / 20)), (3, int(h * i / 20) - 4))):
            cv2.line(a, p, q, (0, 255, 255) if big else (0, 160, 160), 1, cv2.LINE_AA)
            if big:
                for c, t in (((0, 0, 0), 4), ((0, 255, 255), 1)):
                    cv2.putText(a, f"{i / 20:.1f}", at, cv2.FONT_HERSHEY_SIMPLEX, .5, c, t, cv2.LINE_AA)
    cv2.imwrite(out, a)
    print(f"{out}: x runs left to right, y runs top to bottom, both 0 to 1")


if __name__ == "__main__":
    main()
