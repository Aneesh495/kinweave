#[path = "../research/abstract-path-study/closed_form.rs"]
mod closed_form;
#[path = "../research/abstract-path-study/disjoint.rs"]
mod recurrence;

use closed_form::{complete_suffix_count, verify_complete_ordinal};
use recurrence::{conditioned_rank, conditioned_unrank, disjoint_length_polynomial};

#[test]
fn complete_suffix_counts_match_every_small_state_and_hard_root_cell() {
    let mut controls = 0;
    for n in 3..=12 {
        let edges: Vec<Vec<_>> = (0..n).map(|head| (0..head).collect()).collect();
        for a in 1..n {
            for b in 1..a {
                let expected = disjoint_length_polynomial(&edges, a, b).unwrap();
                for i in 0..=n {
                    for j in 0..=n {
                        let exact = expected.get(&(i, j)).copied().unwrap_or(0);
                        assert_eq!(complete_suffix_count(a, b, i, j), exact);
                        assert_eq!(complete_suffix_count(b, a, j, i), exact);
                        controls += 1;
                    }
                }
            }
        }
    }
    assert_eq!(controls, 26_389);
    let hard: Vec<Vec<_>> = (0..24).map(|head| (0..head).collect()).collect();
    let expected = disjoint_length_polynomial(&hard, 23, 22).unwrap();
    for ((i, j), mass) in expected {
        assert_eq!(complete_suffix_count(23, 22, i, j), mass);
    }
}

#[test]
fn independent_binomial_ordinals_verify_every_small_complete_word() {
    let mut checked = 0;
    for n in 3..=8 {
        let edges: Vec<Vec<_>> = (0..n).map(|head| (0..head).collect()).collect();
        let (a, b) = (n - 1, n - 2);
        for ((i, j), mass) in disjoint_length_polynomial(&edges, a, b).unwrap() {
            for rank in 0..mass {
                let moves = conditioned_unrank(&edges, a, b, i, j, rank).unwrap();
                assert_eq!(conditioned_rank(&edges, a, b, i, j, &moves), Some(rank));
                let certificate = verify_complete_ordinal(n, i, j, &moves, rank).unwrap();
                assert_eq!((certificate.population, certificate.rank), (mass, rank));
                assert!(verify_complete_ordinal(n, i, j, &moves, rank + 1).is_none());
                checked += 1;
            }
        }
    }
    assert_eq!(checked, 364);
    let edges: Vec<Vec<_>> = (0..24).map(|head| (0..head).collect()).collect();
    for rank in [0, 1, 199_536_480, 399_072_959] {
        let moves = conditioned_unrank(&edges, 23, 22, 8, 8, rank).unwrap();
        let certificate = verify_complete_ordinal(24, 8, 8, &moves, rank).unwrap();
        assert_eq!(certificate.population, 399_072_960);
        assert_eq!(certificate.rank, rank);
        assert!(verify_complete_ordinal(24, 8, 8, &moves, rank + 1).is_none());
        let mut altered = moves.clone();
        altered[0] = 23;
        assert!(verify_complete_ordinal(24, 8, 8, &altered, rank).is_none());
    }
    assert!(verify_complete_ordinal(25, 1, 1, &[0, 0], 0).is_none());
    assert!(verify_complete_ordinal(24, usize::MAX, 1, &[], 0).is_none());
}
