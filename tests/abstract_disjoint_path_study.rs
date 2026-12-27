#[path = "../research/abstract-path-study/disjoint.rs"]
mod study;

use study::{disjoint_length_polynomial, LengthPolynomial};

fn literal_paths(edges: &[Vec<usize>], head: usize) -> Vec<Vec<usize>> {
    if head == 0 {
        return vec![vec![0]];
    }
    let mut paths = Vec::new();
    for &next in &edges[head] {
        for mut tail in literal_paths(edges, next) {
            tail.insert(0, head);
            paths.push(tail);
        }
    }
    paths
}

fn literal(edges: &[Vec<usize>], a: usize, b: usize) -> LengthPolynomial {
    let mut result = LengthPolynomial::new();
    for first in literal_paths(edges, a) {
        for second in literal_paths(edges, b) {
            if first[..first.len() - 1]
                .iter()
                .all(|v| !second[..second.len() - 1].contains(v))
            {
                *result
                    .entry((first.len() - 1, second.len() - 1))
                    .or_default() += 1;
            }
        }
    }
    result
}

#[test]
fn abstract_path_pairs_match_6344_literal_controls() {
    let mut controls = 0;
    let mut graphs = 0;
    let mut mass = 0;
    for n in 3..=5 {
        let possible: Vec<_> = (1..n).flat_map(|u| (0..u).map(move |v| (u, v))).collect();
        for mask in 0..(1 << possible.len()) {
            let mut edges = vec![Vec::new(); n];
            for (bit, &(u, v)) in possible.iter().enumerate() {
                if mask & (1 << bit) != 0 {
                    edges[u].push(v);
                }
            }
            graphs += 1;
            for a in 1..n {
                for b in 1..a {
                    let expected = literal(&edges, a, b);
                    assert_eq!(
                        disjoint_length_polynomial(&edges, a, b),
                        Some(expected.clone())
                    );
                    let swapped = expected.iter().map(|(&(i, j), &v)| ((j, i), v)).collect();
                    assert_eq!(disjoint_length_polynomial(&edges, b, a), Some(swapped));
                    mass += expected.values().sum::<u64>();
                    controls += 1;
                }
            }
        }
    }
    assert_eq!((graphs, controls, mass), (1096, 6344, 3594));
}

#[test]
fn complete_24_label_study_has_exact_length_mass() {
    // Each of the 21 nonterminal, non-start labels is unused, on the
    // first path, or on the second path. Their decreasing order is fixed.
    let edges: Vec<Vec<_>> = (0..24).map(|head| (0..head).collect()).collect();
    let actual = disjoint_length_polynomial(&edges, 23, 22).unwrap();
    assert_eq!(actual.values().sum::<u64>(), 3_u64.pow(21));
    assert_eq!(actual.get(&(1, 1)), Some(&1));
    assert_eq!(actual.get(&(22, 1)), Some(&1));
    assert_eq!(actual.get(&(1, 22)), Some(&1));
    assert!(!actual.contains_key(&(22, 2)));
    assert!(disjoint_length_polynomial(&edges, 23, 23).is_none());
    assert!(disjoint_length_polynomial(&edges, 0, 1).is_none());
    assert!(disjoint_length_polynomial(&[vec![], vec![0, 0], vec![0]], 1, 2).is_none());
    assert!(disjoint_length_polynomial(&[vec![], vec![1], vec![0]], 1, 2).is_none());
    assert!(disjoint_length_polynomial(&[vec![], vec![0], vec![1, 0]], 1, 2).is_none());
    let disconnected = vec![vec![], vec![], vec![0]];
    assert_eq!(
        disjoint_length_polynomial(&disconnected, 2, 1),
        Some(LengthPolynomial::new())
    );
}
