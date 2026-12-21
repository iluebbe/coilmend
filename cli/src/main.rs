//! Runs many cases in one process, for tests/differential.py.
//!
//! A case is an operation's byte, a byte that goes with it, a length of four bytes, lowest first, and that many
//! bytes. An answer is a length and the bytes.

use std::io::{self, Read, Write};

use coilmend::{code, field, gaps, mend};

fn run(operation: u8, number: u8, data: &[u8]) -> Vec<u8> {
    match operation {
        0 => data.iter().map(|&other| field::times(number, other)).collect(),
        1 => code::generator(number),
        2 => code::parity(data, number),
        3 => vec![code::is_codeword(data, number) as u8],
        4 => {
            // Each byte follows one that says whether it is there.
            let word: Vec<Option<u8>> = data.chunks(2).map(|it| (it[0] != 0).then_some(it[1])).collect();
            gaps::fill(&word, number).map_or(vec![0], |filled| [vec![1], filled].concat())
        }
        // Whether there is a codeword that is near, and then that.
        6 => mend::mend(data, number).map_or(vec![0], |mended| [vec![1], mended].concat()),
        5 => data.iter().map(|&it| field::inverse(it)).collect(),
        // As for filling, and then as for mending.
        7 => {
            let word: Vec<Option<u8>> = data.chunks(2).map(|it| (it[0] != 0).then_some(it[1])).collect();
            mend::mend_torn(&word, number).map_or(vec![0], |mended| [vec![1], mended].concat())
        }
        _ => panic!("unknown operation"),
    }
}

fn main() {
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input).unwrap();

    let mut output: Vec<u8> = Vec::new();
    let mut at = 0;
    while at < input.len() {
        let size = [input[at + 2], input[at + 3], input[at + 4], input[at + 5]];
        let start = at + 6;
        let end = start + u32::from_le_bytes(size) as usize;
        let answer = run(input[at], input[at + 1], &input[start..end]);
        output.extend_from_slice(&(answer.len() as u32).to_le_bytes());
        output.extend_from_slice(&answer);
        at = end;
    }
    io::stdout().write_all(&output).unwrap();
}
