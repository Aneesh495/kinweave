//! Offline executable for built-in artificial complete descending labels.
//! It has no real record, graph-file, network or production API adapter.

mod closed_form;
mod disjoint;

use closed_form::verify_complete_ordinal;
use disjoint::{conditioned_rank, conditioned_unrank, disjoint_length_polynomial};
use std::collections::BTreeMap;
use std::fmt::Write;
use std::time::Instant;

fn number(value: &str) -> Result<usize, &'static str> {
    value.parse().map_err(|_| "Expected a nonnegative integer")
}

fn complete(labels: usize) -> Result<Vec<Vec<usize>>, &'static str> {
    if !(3..=24).contains(&labels) {
        return Err("Expected 3..24 artificial labels");
    }
    Ok((0..labels).map(|head| (0..head).collect()).collect())
}

fn run(args: &[String]) -> Result<String, &'static str> {
    let operation = args.first().ok_or("Expected counts, rank, unrank, certify or benchmark")?;
    let labels = number(args.get(1).ok_or("Expected artificial label count")?)?;
    let edges = complete(labels)?;
    let (a, b) = (labels - 1, labels - 2);
    match operation.as_str() {
        "counts" if args.len() == 2 => {
            let polynomial = disjoint_length_polynomial(&edges, a, b).ok_or("Invalid fixture")?;
            let mut out = format!("total={}\n", polynomial.values().sum::<u64>());
            for ((i, j), mass) in polynomial {
                writeln!(&mut out, "{i},{j},{mass}").expect("String writer succeeds");
            }
            Ok(out)
        }
        "benchmark" if args.len() == 2 && labels <= 12 => {
            // Independent literal assignment of each unused abstract label
            // to neither, first, or second path in a complete descending set.
            let started = Instant::now();
            let actual = disjoint_length_polynomial(&edges, a, b).ok_or("Invalid fixture")?;
            let dynamic_ns = started.elapsed().as_nanos();
            let started = Instant::now();
            let mut literal = BTreeMap::<(usize, usize), u64>::new();
            let trials = 3_u64.pow((labels - 3) as u32);
            for mut word in 0..trials {
                let (mut i, mut j) = (1, 1);
                for _ in 0..labels - 3 {
                    match word % 3 {
                        1 => i += 1,
                        2 => j += 1,
                        _ => {}
                    }
                    word /= 3;
                }
                *literal.entry((i, j)).or_default() += 1;
            }
            let literal_ns = started.elapsed().as_nanos();
            if actual != literal {
                return Err("Literal benchmark disagrees with recurrence");
            }
            Ok(format!(
                "labels={labels} total={trials} cells={}\ndynamic_ns={dynamic_ns} literal_ns={literal_ns}\n",
                actual.len()
            ))
        }
        "unrank" if args.len() == 5 => {
            let (i, j) = (number(&args[2])?, number(&args[3])?);
            let rank: u64 = args[4].parse().map_err(|_| "Expected a nonnegative ordinal")?;
            let moves = conditioned_unrank(&edges, a, b, i, j, rank).ok_or("Ordinal absent")?;
            let text = moves
                .iter()
                .map(usize::to_string)
                .collect::<Vec<_>>()
                .join(" ");
            Ok(format!("moves={text}\n"))
        }
        "certify" if args.len() >= 5 => {
            let (i, j) = (number(&args[2])?, number(&args[3])?);
            let claimed: u64 = args[4].parse().map_err(|_| "Expected a nonnegative ordinal")?;
            let moves = args[5..]
                .iter()
                .map(|value| number(value))
                .collect::<Result<Vec<_>, _>>()?;
            let certificate = verify_complete_ordinal(labels, i, j, &moves, claimed)
                .ok_or("Independent certificate rejected")?;
            Ok(format!(
                "population={}\nrank={}\nverified=true\n",
                certificate.population, certificate.rank
            ))
        }
        "rank" if args.len() >= 4 => {
            let (i, j) = (number(&args[2])?, number(&args[3])?);
            if i.checked_add(j).ok_or("Invalid lengths")? != args.len() - 4 {
                return Err("Move count differs from the two lengths");
            }
            let moves = args[4..]
                .iter()
                .map(|value| number(value))
                .collect::<Result<Vec<_>, _>>()?;
            let rank = conditioned_rank(&edges, a, b, i, j, &moves).ok_or("Interleaving absent")?;
            Ok(format!("rank={rank}\n"))
        }
        _ => Err("Expected counts, unrank, rank, certify or benchmark with valid dimensions"),
    }
}

fn main() {
    match run(&std::env::args().skip(1).collect::<Vec<_>>()) {
        Ok(text) => print!("{text}"),
        Err(message) => {
            eprintln!("Artificial path study: {message}");
            std::process::exit(2);
        }
    }
}
