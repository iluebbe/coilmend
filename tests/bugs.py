"""Bugs that the tests have to find, and later the proofs: a file, what it has once, and what to put there."""

BUGS = [
    ("field.rt", "^ 29", "^ 27"),
    ("field.rt", "a < 128", "a < 127"),
    ("field.rt", "0..8", "0..7"),
    ("code.rt", "let mut above = 1;", "let mut above = 0;"),
    ("code.rt", "        above = here;\n", "        above = generator[i];\n"),
    ("code.rt", "        root = field::double(root);\n    }\n    generator", "        root = field::double(root) ^ 1;\n    }\n    generator"),
    ("code.rt", "        root = field::double(root);\n    }\n    true", "    }\n    true"),
    ("code.rt", "byte ^ state[0]", "state[0]"),
    ("code.rt", "i + 1 < state.len()", "i + 2 < state.len()"),
    ("code.rt", "vec![0; generator.len()]", "vec![1; generator.len()]"),
]
