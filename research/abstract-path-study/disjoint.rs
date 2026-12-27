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
    if edges.len() > 24
        || first == 0
        || second == 0
        || first == second
        || first >= edges.len()
        || second >= edges.len()
        || edges.iter().enumerate().any(|(head, row)| {
            row.iter().any(|&next| next >= head) || row.windows(2).any(|pair| pair[0] >= pair[1])
        })
    {
        return None;
    }
    Some(count(edges, first, second, &mut Memo::new()))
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
