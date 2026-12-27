//! Bounded combinatorial study of two descending paths on artificial labels.
//! No application records, production graph types, or external input.

use std::collections::BTreeMap;

/// Coefficients indexed by the two directed path lengths, in order.
pub type LengthPolynomial = BTreeMap<(usize, usize), u64>;
type Memo = BTreeMap<(usize, usize), LengthPolynomial>;

/// Strictly descending labelled DAG with terminal zero. Rows must be sorted
/// ascending and contain no duplicate edges. The two starts are distinct,
/// nonzero labels. Count ordered paths sharing only terminal zero.
///
/// Advancing the larger head is sufficient: all discarded vertices are
/// larger than both current heads, so no future descending path can revisit
/// them. An equal head is forbidden except for the common terminal.
pub fn disjoint_length_polynomial(
    edges: &[Vec<usize>],
    first: usize,
    second: usize,
) -> Option<LengthPolynomial> {
    if !valid_domain(edges, first, second) {
        return None;
    }
    Some(count(edges, first, second, &mut Memo::new()))
}

fn valid_domain(edges: &[Vec<usize>], first: usize, second: usize) -> bool {
    edges.len() <= 24
        && first != 0
        && second != 0
        && first != second
        && first < edges.len()
        && second < edges.len()
        && edges.iter().enumerate().all(|(head, row)| {
            row.iter().all(|&next| next < head) && row.windows(2).all(|pair| pair[0] < pair[1])
        })
}

fn count(edges: &[Vec<usize>], a: usize, b: usize, memo: &mut Memo) -> LengthPolynomial {
    if let Some(value) = memo.get(&(a, b)) {
        return value.clone();
    }
    let mut result = LengthPolynomial::new();
    if a == 0 && b == 0 {
        result.insert((0, 0), 1);
    } else if a != b {
        let advance_first = a > b;
        let (head, other) = if advance_first { (a, b) } else { (b, a) };
        for &next in &edges[head] {
            if next == other && other != 0 {
                continue;
            }
            let tails = if advance_first {
                count(edges, next, b, memo)
            } else {
                count(edges, a, next, memo)
            };
            for ((i, j), mass) in tails {
                let lengths = if advance_first {
                    (i + 1, j)
                } else {
                    (i, j + 1)
                };
                // A descending path is identified by a subset of at most
                // 23 labels; the pair count is below 2^46 at this cap.
                *result.entry(lengths).or_default() += mass;
            }
        }
    }
    memo.insert((a, b), result.clone());
    result
}

/// Interleaved ordinal in a single bivariate coefficient. Each move is the
/// next artificial label of whichever current head is larger.
pub fn conditioned_unrank(
    edges: &[Vec<usize>],
    a: usize,
    b: usize,
    first_len: usize,
    second_len: usize,
    mut ordinal: u64,
) -> Option<Vec<usize>> {
    if !valid_domain(edges, a, b) {
        return None;
    }
    let mut memo = Memo::new();
    let total = count(edges, a, b, &mut memo);
    if ordinal >= *total.get(&(first_len, second_len))? {
        return None;
    }
    let (mut a, mut b, mut i, mut j) = (a, b, first_len, second_len);
    let mut out = Vec::new();
    while a != 0 || b != 0 {
        let advance = a > b;
        let (head, other) = if advance { (a, b) } else { (b, a) };
        let (ni, nj) = if advance {
            (i.checked_sub(1)?, j)
        } else {
            (i, j.checked_sub(1)?)
        };
        let mut chosen = None;
        for &next in &edges[head] {
            if next == other && other != 0 {
                continue;
            }
            let (na, nb) = if advance { (next, b) } else { (a, next) };
            let mass = count(edges, na, nb, &mut memo)
                .get(&(ni, nj))
                .copied()
                .unwrap_or(0);
            if ordinal < mass {
                chosen = Some((na, nb, next));
                break;
            }
            ordinal -= mass;
        }
        let (na, nb, next) = chosen?;
        out.push(next);
        (a, b, i, j) = (na, nb, ni, nj);
    }
    (i == 0 && j == 0 && ordinal == 0).then_some(out)
}

pub fn conditioned_rank(
    edges: &[Vec<usize>],
    a: usize,
    b: usize,
    first_len: usize,
    second_len: usize,
    moves: &[usize],
) -> Option<u64> {
    if !valid_domain(edges, a, b) || moves.len() != first_len.checked_add(second_len)? {
        return None;
    }
    let mut memo = Memo::new();
    let total = count(edges, a, b, &mut memo);
    let population = *total.get(&(first_len, second_len))?;
    let (mut a, mut b, mut i, mut j) = (a, b, first_len, second_len);
    let mut ordinal = 0;
    for &requested in moves {
        if a == 0 && b == 0 {
            return None;
        }
        let advance = a > b;
        let (head, other) = if advance { (a, b) } else { (b, a) };
        let (ni, nj) = if advance {
            (i.checked_sub(1)?, j)
        } else {
            (i, j.checked_sub(1)?)
        };
        let mut chosen = None;
        for &next in &edges[head] {
            if next == other && other != 0 {
                continue;
            }
            let (na, nb) = if advance { (next, b) } else { (a, next) };
            let mass = count(edges, na, nb, &mut memo)
                .get(&(ni, nj))
                .copied()
                .unwrap_or(0);
            if next < requested {
                ordinal += mass;
            } else if next == requested {
                if mass != 0 {
                    chosen = Some((na, nb));
                }
                break;
            } else {
                break;
            }
        }
        let (na, nb) = chosen?;
        (a, b, i, j) = (na, nb, ni, nj);
    }
    (a == 0 && b == 0 && i == 0 && j == 0 && ordinal < population).then_some(ordinal)
}
