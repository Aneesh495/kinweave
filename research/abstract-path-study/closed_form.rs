//! Independent closed-form certificate for complete artificial descending labels.
//! No general graph, production records, external routing, or data adapters.

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct OrdinalCertificate {
    pub population: u64,
    pub rank: u64,
}

fn choose(n: usize, k: usize) -> u64 {
    if k > n {
        return 0;
    }
    let k = k.min(n - k);
    (1..=k).fold(1, |mass, i| mass * (n - k + i) as u64 / i as u64)
}

// Count disjoint suffix pairs directly by choosing the smaller head's
// internal labels first, then the larger head's from the remaining labels.
pub fn complete_suffix_count(a: usize, b: usize, i: usize, j: usize) -> u64 {
    if a >= 24 || b >= 24 {
        return 0;
    }
    if a == 0 && b == 0 {
        return u64::from(i == 0 && j == 0);
    }
    if a == b {
        return 0;
    }
    if a < b {
        return complete_suffix_count(b, a, j, i);
    }
    if b == 0 {
        return if j == 0 && i != 0 {
            choose(a - 1, i - 1)
        } else {
            0
        };
    }
    if i == 0 || j == 0 || j > b {
        return 0;
    }
    choose(b - 1, j - 1) * choose(a - 2 - (j - 1), i - 1)
}

/// Independently verify a claimed ordinal in a complete built-in fixture.
/// Each earlier next-label block is counted via binomial arithmetic,
/// rather than the path-pair recurrence or its memo table.
pub fn verify_complete_ordinal(
    labels: usize,
    first_len: usize,
    second_len: usize,
    moves: &[usize],
    claimed: u64,
) -> Option<OrdinalCertificate> {
    if !(3..=24).contains(&labels) || first_len.checked_add(second_len)? != moves.len() {
        return None;
    }
    let (mut a, mut b) = (labels - 1, labels - 2);
    let (mut i, mut j) = (first_len, second_len);
    let population = complete_suffix_count(a, b, i, j);
    if claimed >= population {
        return None;
    }
    let mut rank = 0_u64;
    for &requested in moves {
        let advance_first = a > b;
        let (head, other) = if advance_first { (a, b) } else { (b, a) };
        if requested >= head || (requested == other && other != 0) {
            return None;
        }
        let (ni, nj) = if advance_first {
            (i.checked_sub(1)?, j)
        } else {
            (i, j.checked_sub(1)?)
        };
        for next in 0..requested {
            if next == other && other != 0 {
                continue;
            }
            rank += if advance_first {
                complete_suffix_count(next, b, ni, nj)
            } else {
                complete_suffix_count(a, next, ni, nj)
            };
        }
        if advance_first {
            a = requested;
        } else {
            b = requested;
        }
        (i, j) = (ni, nj);
        if complete_suffix_count(a, b, i, j) == 0 {
            return None;
        }
    }
    (a == 0 && b == 0 && i == 0 && j == 0 && rank == claimed).then_some(OrdinalCertificate {
        population,
        rank,
    })
}
