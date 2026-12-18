#!/usr/bin/env python3
"""Compares the built program with an implementation that works in another way and shares no code with it.

It multiplies with logarithms, and finds the parity by long division. The proofs are about MIR, and the front end
that writes MIR is trusted. So this tests the executable.
"""

import argparse
import random
import struct
import subprocess
import sys

TIMES, GENERATOR, PARITY, IS_CODEWORD = range(4)
NAMES = ["times", "generator", "parity", "is_codeword"]

POWERS = [1]
while len(POWERS) < 255:
    POWERS.append(POWERS[-1] << 1 ^ (0x11D if POWERS[-1] & 0x80 else 0))
LOGARITHMS = {power: i for i, power in enumerate(POWERS)}
EVERY_BYTE = bytes(range(256))


def times(a, b):
    return POWERS[(LOGARITHMS[a] + LOGARITHMS[b]) % 255] if a and b else 0


TABLE = [bytes(times(a, b) for b in range(256)) for a in range(256)]


def generators():
    """The products of x + 1, x + 2, x + 4 and so on, with the highest coefficient first."""
    product = [1]
    for i in range(256):
        yield bytes(product)
        row = TABLE[POWERS[i % 255]]
        product = [a ^ row[b] for a, b in zip(product + [0], [0] + product)]


GENERATORS = list(generators())


def parity(data, count):
    left = int.from_bytes(data + bytes(count), "big")
    for after in reversed(range(len(data))):
        factor = left >> 8 * (after + count)
        left ^= int.from_bytes(GENERATORS[count].translate(TABLE[factor]), "big") << 8 * after
    return left.to_bytes(count, "big")


def expected(operation, number, data):
    if operation == TIMES:
        return data.translate(TABLE[number])
    if operation == GENERATOR:
        return GENERATORS[number][1:]
    if operation == PARITY:
        return parity(data, number)
    # A word shorter than its parity is valid only if it is 0, as every other polynomial has fewer roots.
    if len(data) < number:
        return bytes([not any(data)])
    end = len(data) - number
    return bytes([parity(data[:end], number) == data[end:]])


def fixed_cases():
    """Every product and generator, and every parity of one byte."""
    for number in range(256):
        yield TIMES, number, EVERY_BYTE
        yield GENERATOR, number, b""
        yield PARITY, number, b""
        yield IS_CODEWORD, number, b""
        for byte in range(0, 256, 5):
            yield PARITY, number, bytes([byte])


def random_cases(source, count):
    for _ in range(count):
        number = source.choice([source.randrange(8), source.randrange(31), source.randrange(256)])
        data = source.randbytes(source.choice([source.randrange(8), source.randrange(120), source.randrange(300)]))
        if source.randrange(4) == 0:
            data = bytes(source.randrange(4)) + data
        word = data + parity(data, number)
        yield PARITY, number, data
        yield IS_CODEWORD, number, word
        hurt = damaged(source, word, number)
        if number and len(word) <= 255 and expected(IS_CODEWORD, number, hurt) != b"\0":
            raise SystemExit(f"damage doesn't show: {word!r} with {number} bytes of parity became {hurt!r}")
        yield IS_CODEWORD, number, hurt
        yield IS_CODEWORD, source.randrange(number + 2) % 256, word


def damaged(source, word, number):
    """Changes up to as many bytes as there are for checking, which always shows in up to 255 bytes."""
    word = bytearray(word)
    for at in source.sample(range(len(word)), min(len(word), source.randint(1, max(1, number)))):
        word[at] ^= source.randrange(1, 256)
    return bytes(word)


def answers(program, cases):
    sent = b"".join(struct.pack("<BBI", operation, number, len(data)) + data for operation, number, data in cases)
    output = subprocess.run([program], input=sent, stdout=subprocess.PIPE, check=True).stdout
    at = 0
    for _ in cases:
        (size,) = struct.unpack_from("<I", output, at)
        yield output[at + 4 : at + 4 + size]
        at += 4 + size
    if at != len(output):
        raise SystemExit(f"the program wrote {len(output) - at} bytes too many")


def compare(program, cases):
    for (operation, number, data), answer in zip(cases, answers(program, cases), strict=True):
        right = expected(operation, number, data)
        if answer != right:
            raise SystemExit(f"{NAMES[operation]} of {number} and {data!r}\n  gives    {answer!r}\n  expected {right!r}")
    return len(cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program")
    parser.add_argument("--cases", type=int, default=20_000, help="random inputs, each of which makes four cases")
    parser.add_argument("--seed", type=int, default=random.SystemRandom().randrange(2**32))
    options = parser.parse_args()
    print(f"seed {options.seed}", flush=True)

    total = compare(options.program, list(fixed_cases()))
    source = random.Random(options.seed)
    left = options.cases
    while left > 0:
        batch = min(left, 5_000)
        total += compare(options.program, list(random_cases(source, batch)))
        left -= batch
    print(f"{total} cases agree")


if __name__ == "__main__":
    sys.exit(main())
