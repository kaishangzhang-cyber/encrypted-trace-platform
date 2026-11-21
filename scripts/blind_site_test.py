"""Deterministic blind comparison using archived simulated client traces."""
import csv
from collections import Counter
from pathlib import Path
from statistics import mean, median, pstdev

ROOT = Path(__file__).resolve().parents[1]


def features(path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    sizes = [int(r["size"]) for r in rows if r["direction"] == "D"]
    times = [int(r["ts_ns"]) for r in rows]
    return len(rows), mean(sizes) / 1024, median(b - a for a, b in zip(times, times[1:])) / 1e6


def run_blind_test():
    root = ROOT / "dataset"
    if not root.is_dir():
        root = ROOT
    train, blind, truth = [], [], {}
    for folder in sorted(root.glob("site_[0-9][0-9]")):
        files = sorted(folder.glob("conn_*.csv"))
        if len(files) != 20:
            raise ValueError(f"{folder.name}: expected 20 client traces, got {len(files)}")
        for i, path in enumerate(files):
            vector = features(path)
            if i < 15:
                train.append((folder.name, vector))
            else:
                key = f"T{len(blind) + 1:02d}"
                blind.append((key, vector))
                truth[key] = folder.name
    labels = sorted({label for label, _ in train})
    if len(labels) != 5:
        raise ValueError("Expected five sites")
    centers = {label: tuple(map(mean, zip(*(v for name, v in train if name == label)))) for label in labels}
    scale = tuple(pstdev(col) or 1 for col in zip(*(v for _, v in train)))
    results = []
    for name, dims in [("All three features", (0, 1, 2)), ("Timing only", (2,))]:
        predictions = [
            (key, min(labels, key=lambda label: sum(
                ((v[i] - centers[label][i]) / scale[i]) ** 2 for i in dims)), v)
            for key, v in blind
        ]
        results.append((name, [(key, predicted, truth[key], vector)
                               for key, predicted, vector in predictions]))
    return len(train), labels, results


def main():
    training_count, labels, results = run_blind_test()
    print(f"Training connections: {training_count}; blind connections: {len(results[0][1])}")
    for name, predictions in results:
        matrix = Counter((actual, predicted) for _, predicted, actual, _ in predictions)
        correct = sum(matrix[label, label] for label in labels)
        print(f"\n{name}: {correct}/{len(predictions)} ({correct / len(predictions):.0%})")
        print("actual \\ predicted:", *labels)
        for label in labels:
            print(label, *(matrix[label, p] for p in labels), sep="\t")
        for match in (True, False):
            example = next(((k, p, a, v) for k, p, a, v in predictions if (a == p) == match), None)
            if example:
                k, p, actual, (n, size, gap) = example
                print(f"{'Correct' if match else 'Incorrect'} {k}: predicted={p}, actual={actual}, "
                      f"frames={n}, response={size:.3f} KiB, median gap={gap:.3f} ms")
            else:
                print(f"No {'correct' if match else 'incorrect'} predictions in this split.")


if __name__ == "__main__":
    main()
