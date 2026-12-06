"""Sample rows from an MNIST LibSVM file and write them as a dense CSV."""

import argparse
import bz2
import csv
import os
import random

NUM_FEATURES = 784


def read_lines(path: str) -> list[str]:
    opener = bz2.open if path.endswith(".bz2") else open
    with opener(path, "rt") as f:
        return [line.strip() for line in f if line.strip()]


def to_dense(line: str) -> list[float]:
    label, *pairs = line.split()
    values = [0.0] * NUM_FEATURES
    for pair in pairs:
        index, value = pair.split(":")
        values[int(index) - 1] = float(value)
    return [float(label), *values]


def main() -> None:
    parser = argparse.ArgumentParser(description="Sample MNIST rows into CSV.")
    parser.add_argument("--input", default="input/mnist.t.bz2")
    parser.add_argument("--output", default="build/mnist_test_10.csv")
    parser.add_argument("--rows", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    lines = read_lines(args.input)
    sample = random.Random(args.seed).sample(lines, min(args.rows, len(lines)))

    header = ["label", *[f"f{i}" for i in range(NUM_FEATURES)]]
    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    with open(args.output, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(to_dense(line) for line in sample)

    print(f"Wrote {len(sample)} rows to {args.output}")


if __name__ == "__main__":
    main()
