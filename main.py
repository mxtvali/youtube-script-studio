"""Точка входа пайплайна."""
import sys

import pass1_map


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python main.py <youtube_url>")
        sys.exit(1)
    url = sys.argv[1]
    print(f"[Проход 1] Картирую видео: {url}")
    data = pass1_map.run(url)
    print(data["overview"])
    for m in data["hot_moments"]:
        print(f"  [{m['start']}-{m['end']}] {', '.join(m['tags'])} -> {m['why']}")


if __name__ == "__main__":
    main()
