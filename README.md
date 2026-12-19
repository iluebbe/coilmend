# coilmend

Reed-Solomon codes over bytes, as QR codes use them, written in [Rattle](https://github.com/anthropics/rattle), with contracts that say exactly what each function returns.

It adds bytes to a message, so that damage to it shows and can be mended. This version mends damage whose places are known. It can't find those places yet.

> [!WARNING]
> **Rattle proves every contract here, but Rattle itself is an unaudited research preview with known holes.** Its front end is trusted and not verified, and these specifications have had no independent review.

| Function | Promises |
|---|---|
| `code::parity` | As many bytes as asked for, which make the message a codeword when they follow it |
| `code::is_codeword` | Whether a word is a codeword |
| `gaps::fill` | The only codeword with the bytes that aren't missing, or `None` if there is none, or more than `count` are missing |
| `code::generator`, `code::remainder` | The two halves of `parity`, to keep the generator for many messages |
| `field::times`, `field::double`, `field::inverse` | Products in the field of 256 elements |

A word is a polynomial whose coefficients are its bytes, the highest first. It is a [codeword](coilmend/specs/Code.antt) with `count` bytes of parity if 1, 2, 4 and so on, up to 2 to the power of `count - 1`, are its roots. The field is that of QR codes: bytes are polynomials modulo x^8 + x^4 + x^3 + x^2 + 1.

A codeword may have up to 255 bytes, parity included. Then changing up to `count` of them always shows ([`damage-shows`](coilmend/proofs/DistanceLaws.antt)). In a longer word some damage to two bytes doesn't show.

## To do

- [x] Prove that the specifications fit together: the message with its `parity` is a codeword ([`parity-valid`](coilmend/specs/Lemmas/Code.antt)), by the [laws of the field](coilmend/specs/Lemmas/Field.antt)
- [x] Prove that codewords of up to 255 bytes differ in more than `count` places ([`distance`](coilmend/proofs/DistanceLaws.antt)), and so that no other bytes would do as the parity ([`parity-only`](coilmend/proofs/DistanceLaws.antt))
- [x] Prove that `fill` gives a codeword that fits ([`fill-sound`](coilmend/proofs/GapsLaws.antt)), and finds it whenever there is one ([`fill-complete`](coilmend/proofs/GapsLaws.antt)), in up to 255 bytes
- [x] Prove the contracts of all functions ([`Goals`](coilmend/proofs/Goals.antt))
- [x] Plant the bugs of [`bugs.py`](tests/bugs.py), and require that the proofs refuse each ([`refused.py`](tests/refused.py))
- [ ] Find damage whose places aren't known, and mend it
- [ ] Publish the compiler as a release, with [`pack_toolchain.sh`](ci/pack_toolchain.sh). Its hash is in [`toolchain/pin.env`](toolchain/pin.env), but for now you have to build it yourself.

## Checks

`ci/verify.sh` runs the first four. GitHub's machines are too small for Rattle while a repository is private, so [`prove_locally.sh`](ci/prove_locally.sh) runs it on your own, and can show the result at the commit. [`logic.py`](tests/logic.py) needs no Rattle: it takes the contracts out, tests what is left as ordinary Rust, and plants bugs that the tests have to find.

1. [`check_policy.py`](ci/check_policy.py) refuses build files that skip proofs, assume axioms or call foreign code, and proofs that nothing checks.
2. `bazel build //...` checks the proofs.
3. `bazel test //...` compares with published QR codes.
4. [`differential.py`](tests/differential.py) compares the executable with Python that multiplies with logarithms, divides in one go, and fills gaps by solving equations. It tries every product and every generator. The proofs don't replace this, since Rattle's front end is trusted and not verified.
5. [`refused.py`](tests/refused.py) plants bugs in the source, and fails unless the proofs refuse each. `prove_locally.sh` and GitHub run it after the others, in their own copy, since it changes files.

## Building

You need x86-64 Linux with AVX2 and 16 GiB of memory, and Rattle at the commit in `toolchain/pin.env`.

```sh
ci/install_toolchain.sh ~/rattle   # writes user.bazelrc
ci/verify.sh
```

Without a release, [bootstrap the compiler](https://github.com/anthropics/rattle/blob/main/rattle/README.md#building-from-source) first, which takes hours and 32 GiB of memory.

## License

[Apache License 2.0](LICENSE), the same as Rattle.
