"""Deterministic split audit. All numbers are invented, with no neural signal."""
from random import Random
from math import dist


def audit():
    rng = Random(42)
    labels = [0, 1] * 40
    rng.shuffle(labels)
    rows = []
    for person, label in enumerate(labels):
        fingerprint = [rng.random() for _ in range(8)]
        for window in range(5):
            bands = [value + rng.uniform(-.01, .01) for value in fingerprint]
            rows.append((person, window, bands, label))

    def evaluate(held_out):
        train = [r for r in rows if not held_out(r)]
        test = [r for r in rows if held_out(r)]
        overlap = {r[0] for r in train} & {r[0] for r in test}
        # Only feature vectors enter the nearest-neighbor distance.
        correct = sum(min(train, key=lambda t: dist(t[2], r[2]))[3] == r[3] for r in test)
        return {"shared_people": len(overlap), "correct": correct, "windows": len(test)}

    return {"window": evaluate(lambda r: r[1] == 4),
            "participant": evaluate(lambda r: r[0] % 5 == 4)}


if __name__ == "__main__":
    for split, result in audit().items():
        print(split, result)
