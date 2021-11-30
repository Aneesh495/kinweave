use crate::coefficient::projected_kinship;
use crate::edit::project;
use crate::model::{endpoint, invalid, Error, Mode, Status, Tree};
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};

const MAX_SCENARIOS: usize = 64;
const MAX_LINK_WORK: usize = 250_000;

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ScenarioSet {
    pub cases: Vec<Scenario>,
    pub invalid_cases: usize,
    pub attempted: usize,
    pub method: &'static str,
    pub truncated: bool,
    pub kinship_range: Option<KinshipRange>,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct KinshipRange {
    pub minimum_phi: f64,
    pub maximum_phi: f64,
    pub evaluated_distinct_cases: usize,
    pub exact_for_declared_alternatives: bool,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Scenario {
    pub assumed: Vec<String>,
    pub relationships: Vec<String>,
    pub path_search_truncated: bool,
    pub occurrences: usize,
    pub kinship_phi: Option<f64>,
}

pub fn scenarios(tree: &Tree, left: &str, right: &str, mode: Mode) -> Result<ScenarioSet, Error> {
    let base = project(tree, mode)?;
    endpoint(&base.ids, left)?;
    endpoint(&base.ids, right)?;
    let mut possible = BTreeMap::<&str, Vec<&str>>::new();
    for link in &tree.links {
        if link.status != Status::Rejected && mode.includes(link.kind) {
            possible.entry(&link.child).or_default().push(&link.parent);
        }
    }
    let mut visited = BTreeSet::new();
    let mut pending = vec![left, right];
    while let Some(person) = pending.pop() {
        if visited.insert(person) {
            if let Some(parents) = possible.get(person) {
                pending.extend(parents);
            }
        }
    }
    let mut groups: BTreeMap<(bool, &str), Vec<usize>> = BTreeMap::new();
    for (index, link) in tree.links.iter().enumerate() {
        if link.status != Status::Disputed
            || !mode.includes(link.kind)
            || !visited.contains(link.child.as_str())
        {
            continue;
        }
        let key = if link.alternative.is_empty() {
            (false, link.id.as_str())
        } else {
            (true, link.alternative.as_str())
        };
        groups.entry(key).or_default().push(index);
    }
    let budget =
        (MAX_LINK_WORK / (tree.links.len() + tree.people.len()).max(1)).clamp(1, MAX_SCENARIOS);
    let mut groups: Vec<_> = groups.into_values().collect();
    for group in &mut groups {
        group.sort_unstable_by_key(|i| tree.links[*i].id.as_str());
    }
    let count = groups.iter().fold(1_usize, |value, group| {
        value.saturating_mul(group.len() + 1)
    });
    let sampled = count > budget;
    let limit = count.min(budget);
    let mut cases: BTreeMap<Vec<usize>, Scenario> = BTreeMap::new();
    let mut invalid_cases = 0;
    let mut random = 7_874_932_471_662_219_381_u64;
    for attempt in 0..limit {
        let mut number = attempt;
        let mut active = Vec::new();
        for group in &groups {
            let options = group.len() + 1;
            let choice = if sampled && attempt > 0 {
                draw(&mut random, options)
            } else {
                number % options
            };
            number /= options;
            if choice != 0 {
                active.push(group[choice - 1]);
            }
        }
        if let Some(known) = cases.get_mut(&active) {
            known.occurrences += 1;
            continue;
        }
        let mut candidate = tree.clone();
        let mut assumed = Vec::with_capacity(active.len());
        for &index in &active {
            let link = &mut candidate.links[index];
            link.status = Status::Accepted;
            link.alternative.clear();
            assumed.push(link.id.clone());
        }
        let graph = match project(&candidate, mode) {
            Ok(graph) => graph,
            Err(_) => {
                invalid_cases += 1;
                continue;
            }
        };
        let kinship_phi = if mode == Mode::Biological {
            projected_kinship(&graph, left, right)
                .ok()
                .map(|value| value.phi)
        } else {
            None
        };
        let pair = graph.pair(left, right)?;
        let mut relationships: Vec<_> = pair.paths.into_iter().map(|path| path.relation).collect();
        relationships.extend(pair.primary);
        relationships.sort();
        relationships.dedup();
        if relationships.is_empty() {
            relationships.push("unknown".to_owned());
        }
        assumed.sort();
        cases.insert(
            active,
            Scenario {
                assumed,
                relationships,
                path_search_truncated: pair.truncated,
                occurrences: 1,
                kinship_phi,
            },
        );
    }
    if cases.is_empty() {
        return Err(invalid("No valid pedigree hypotheses"));
    }
    let mut cases: Vec<_> = cases.into_values().collect();
    cases.sort_by(|a, b| a.assumed.cmp(&b.assumed));
    let mut values = cases.iter().filter_map(|case| case.kinship_phi);
    let kinship_range = values.next().map(|first| {
        let (min, max, n) = values.fold((first, first, 1), |(min, max, n), value| {
            (min.min(value), max.max(value), n + 1)
        });
        KinshipRange {
            minimum_phi: min,
            maximum_phi: max,
            evaluated_distinct_cases: n,
            exact_for_declared_alternatives: !sampled && n == cases.len(),
        }
    });
    Ok(ScenarioSet {
        cases,
        invalid_cases,
        attempted: limit,
        method: if sampled {
            "boundedSample"
        } else {
            "enumeration"
        },
        truncated: sampled,
        kinship_range,
    })
}

fn draw(state: &mut u64, options: usize) -> usize {
    *state ^= *state >> 12;
    *state ^= *state << 25;
    *state ^= *state >> 27;
    let uniform = state.wrapping_mul(2_685_821_657_736_338_717);
    ((u128::from(uniform) * options as u128) >> 64) as usize
}
