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

TIMES, GENERATOR, PARITY, IS_CODEWORD, FILL, INVERSE, MEND, MEND_TORN = range(8)
NAMES = ["times", "generator", "parity", "is_codeword", "fill", "inverse", "mend", "mend_torn"]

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
INVERSES = bytes([0] + [POWERS[-LOGARITHMS[a] % 255] for a in range(1, 256)])


def parity(data, count):
    left = int.from_bytes(data + bytes(count), "big")
    for after in reversed(range(len(data))):
        factor = left >> 8 * (after + count)
        left ^= int.from_bytes(GENERATORS[count].translate(TABLE[factor]), "big") << 8 * after
    return left.to_bytes(count, "big")


def filled(word, count):
    """Solves the equations that each root gives for the gaps, or gives None."""
    gaps = [len(word) - 1 - i for i, byte in enumerate(word) if byte is None]
    if len(word) > 255 or len(gaps) > count:
        return None
    rows = []
    for root in range(count):
        total = 0
        for after, byte in enumerate(reversed(word)):
            total ^= TABLE[POWERS[root * after % 255]][byte or 0]
        rows.append([POWERS[root * gap % 255] for gap in gaps] + [total])
    for column in range(len(gaps)):
        pivot = next(i for i in range(column, count) if rows[i][column])
        rows[column], rows[pivot] = rows[pivot], rows[column]
        inverse = INVERSES[rows[column][column]]
        rows[column] = [TABLE[inverse][it] for it in rows[column]]
        for i in range(count):
            if i != column and rows[i][column]:
                factor = TABLE[rows[i][column]]
                rows[i] = [a ^ factor[b] for a, b in zip(rows[i], rows[column])]
    if any(row[-1] for row in rows[len(gaps) :]):
        return None
    found = iter([row[-1] for row in rows])
    return bytes(next(found) if byte is None else byte for byte in word)


def value(polynomial, x):
    """Its value, where the lowest coefficient comes first."""
    total = 0
    for coefficient in reversed(polynomial):
        total = TABLE[x][total] ^ coefficient
    return total


def mended(word, count):
    """Finds the damage as decoders usually do, with the algorithms of Berlekamp, Massey, Chien and Forney."""
    if len(word) > 255:
        return None
    values = [value(word[::-1], POWERS[i % 255]) for i in range(count)]
    locator, before, size, since, last = [1], [1], 0, 1, 1
    for i in range(count):
        wrong = 0
        for j in range(min(size, len(locator) - 1) + 1):
            wrong ^= TABLE[locator[j]][values[i - j]]
        if not wrong:
            since += 1
            continue
        factor = TABLE[TABLE[wrong][INVERSES[last]]]
        moved = [0] * since + [factor[it] for it in before]
        width = max(len(locator), len(moved))
        grown = [a ^ b for a, b in zip(locator + [0] * (width - len(locator)), moved + [0] * (width - len(moved)))]
        if 2 * size <= i:
            before, size, since, last = locator, i + 1 - size, 1, wrong
        else:
            since += 1
        locator = grown
    while not locator[-1]:
        locator.pop()
    places = [place for place in range(len(word)) if not value(locator, POWERS[-place % 255])]
    if size * 2 > count or len(places) != size or len(locator) != size + 1:
        return None
    product = [0] * count
    for i, a in enumerate(values):
        for j, b in enumerate(locator[: count - i]):
            product[i + j] ^= TABLE[a][b]
    slope = [it if i % 2 == 0 else 0 for i, it in enumerate(locator[1:])]
    answer = bytearray(word)
    for place in places:
        x = POWERS[-place % 255]
        answer[-1 - place] ^= TABLE[TABLE[POWERS[place]][value(product, x)]][INVERSES[value(slope, x)]]
    if any(value(answer[::-1], POWERS[i % 255]) for i in range(count)):
        return None
    return bytes(answer)


def berlekamp(values):
    """The shortest feedback that gives these values, by the algorithm of Berlekamp and Massey, and its length."""
    locator, before, size, since, last = [1], [1], 0, 1, 1
    for i in range(len(values)):
        wrong = 0
        for j in range(min(size, len(locator) - 1) + 1):
            wrong ^= TABLE[locator[j]][values[i - j]]
        if not wrong:
            since += 1
            continue
        factor = TABLE[TABLE[wrong][INVERSES[last]]]
        moved = [0] * since + [factor[it] for it in before]
        width = max(len(locator), len(moved))
        grown = [a ^ b for a, b in zip(locator + [0] * (width - len(locator)), moved + [0] * (width - len(moved)))]
        if 2 * size <= i:
            before, size, since, last = locator, i + 1 - size, 1, wrong
        else:
            since += 1
        locator = grown
    while len(locator) > 1 and not locator[-1]:
        locator.pop()
    return locator, size


def mended_torn(word, count):
    """Takes the gaps out of the values with Forney's syndromes, finds the wrong bytes from what is left, and then fills
    both in. Gives the codeword only if it differs in few enough of the bytes that are there."""
    if len(word) > 255:
        return None
    gaps = [len(word) - 1 - i for i, byte in enumerate(word) if byte is None]
    if len(gaps) > count:
        return None
    zeroed = bytes(0 if byte is None else byte for byte in word)
    values = [value(zeroed[::-1], POWERS[i % 255]) for i in range(count)]
    erasures = [1]
    for place in gaps:
        erasures = [a ^ TABLE[POWERS[place]][b] for a, b in zip(erasures + [0], [0] + erasures)]
    forney = []
    for i in range(len(gaps), count):
        total = 0
        for m, coefficient in enumerate(erasures):
            total ^= TABLE[coefficient][values[i - m]]
        forney.append(total)
    locator, size = berlekamp(forney)
    places = [place for place in range(len(word)) if not value(locator, POWERS[-place % 255])]
    if 2 * size + len(gaps) > count or len(places) != size or len(locator) != size + 1:
        return None
    errata = set(gaps) | set(places)
    found = filled([None if len(word) - 1 - i in errata else byte for i, byte in enumerate(word)], count)
    if found is None:
        return None
    misses = sum(byte is not None and byte != other for byte, other in zip(word, found))
    return found if 2 * misses + len(gaps) <= count else None


def expected(operation, number, data):
    if operation == TIMES:
        return data.translate(TABLE[number])
    if operation == GENERATOR:
        return GENERATORS[number][1:]
    if operation == PARITY:
        return parity(data, number)
    if operation == INVERSE:
        return data.translate(INVERSES)
    if operation == MEND:
        answer = mended(data, number)
        return b"\0" if answer is None else b"\1" + answer
    if operation == FILL:
        answer = filled([byte if is_there else None for is_there, byte in zip(data[::2], data[1::2])], number)
        return b"\0" if answer is None else b"\1" + answer
    if operation == MEND_TORN:
        answer = mended_torn([byte if is_there else None for is_there, byte in zip(data[::2], data[1::2])], number)
        return b"\0" if answer is None else b"\1" + answer
    # A word shorter than its parity is valid only if it is 0, as every other polynomial has fewer roots.
    if len(data) < number:
        return bytes([not any(data)])
    end = len(data) - number
    return bytes([parity(data[:end], number) == data[end:]])


def fixed_cases():
    """Every product and generator, and every parity of one byte."""
    yield INVERSE, 0, EVERY_BYTE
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
        if source.randrange(4) == 0:
            yield torn(source)
            yield hurt_word(source)
            yield torn_and_hurt(source)


def hurt_word(source):
    """A codeword with wrong bytes, sometimes as many as can be mended, and sometimes more or something else."""
    number = source.choice([source.randrange(8), source.randrange(31), source.randrange(31), source.randrange(80)])
    size = source.choice([source.randrange(12), source.randrange(60), 255 - number, 256 - number])
    data = source.randbytes(size)
    word = bytearray(data + parity(data, number))
    most = number // 2
    wrong = source.choice([0, most, most, most + 1, source.randint(0, most), source.randrange(len(word) + 1)])
    places = source.sample(range(len(word)), min(len(word), wrong))
    for at in places:
        word[at] ^= source.randrange(1, 256)
    if len(word) <= 255 and len(places) <= most and mended(bytes(word), number) != data + parity(data, number):
        raise SystemExit(f"the other implementation doesn't mend {bytes(word)!r} with {number} bytes of parity")
    return MEND, number, bytes(word)


def torn(source):
    """A codeword with gaps, sometimes one more than can be filled, and sometimes with other damage."""
    number = source.choice([source.randrange(5), source.randrange(31)])
    size = source.choice([source.randrange(12), source.randrange(60), 255 - number, 256 - number])
    data = source.randbytes(size)
    word = bytearray(data + parity(data, number))
    gaps = source.sample(range(len(word)), min(len(word), source.choice([number, number + 1, source.randint(0, number)])))
    if source.randrange(4) == 0 and word:
        word[source.randrange(len(word))] ^= source.randrange(1, 256)
    pairs = [(0, source.randrange(256)) if i in set(gaps) else (1, byte) for i, byte in enumerate(word)]
    return FILL, number, bytes(it for pair in pairs for it in pair)


def torn_and_hurt(source):
    """A codeword with gaps and wrong bytes, sometimes as many as can be mended, and sometimes more or something else."""
    number = source.choice([source.randrange(8), source.randrange(31), source.randrange(31), source.randrange(80)])
    size = source.choice([source.randrange(12), source.randrange(60), 255 - number, 256 - number])
    data = source.randbytes(size)
    whole = data + parity(data, number)
    word = bytearray(whole)
    places = list(range(len(word)))
    source.shuffle(places)
    gaps = min(len(word), source.choice([0, source.randint(0, number), number, number + 1]))
    most = max(0, number - gaps) // 2
    wrong = min(len(word) - gaps, source.choice([0, most, most, most + 1, source.randint(0, most + 1)]))
    for at in places[gaps : gaps + wrong]:
        word[at] ^= source.randrange(1, 256)
    torn_word = [None if i in set(places[:gaps]) else byte for i, byte in enumerate(word)]
    if len(word) <= 255 and 2 * wrong + gaps <= number and mended_torn(torn_word, number) != whole:
        raise SystemExit(f"the other implementation doesn't mend {torn_word!r} with {number} bytes of parity")
    pairs = [(0, source.randrange(256)) if byte is None else (1, byte) for byte in torn_word]
    return MEND_TORN, number, bytes(it for pair in pairs for it in pair)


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
    parser.add_argument("--cases", type=int, default=20_000, help="random inputs, each of which makes four cases, and at times three more")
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
