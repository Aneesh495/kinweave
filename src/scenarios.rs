use crate::edit::validate;
use crate::graph::Graph;
use crate::model::{invalid, Error, Mode, Status, Tree};
use serde::Serialize;
use std::collections::BTreeMap;

const MAX_SCENARIOS: usize = 64;
const MAX_LINK_WORK: usize = 250_000;

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ScenarioSet {
    pub cases: Vec<Scenario>,
    pub invalid_cases: usize,
    pub truncated: bool,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Scenario {
    pub assumed: Vec<String>,
    pub relationships: Vec<String>,
    pub path_search_truncated: bool,
}

pub fn scenarios(tree: &Tree, left: &str, right: &str, mode: Mode) -> Result<ScenarioSet, Error> {
    validate(tree)?;
    let mut groups: BTreeMap<(bool, &str), Vec<Option<usize>>> = BTreeMap::new();
    for (index, link) in tree.links.iter().enumerate() {
        if link.status != Status::Disputed || !mode.includes(link.kind) {
            continue;
        }
        let key = if link.alternative.is_empty() {
            (false, link.id.as_str())
        } else {
            (true, link.alternative.as_str())
        };
        groups
            .entry(key)
            .or_insert_with(|| vec![None])
            .push(Some(index));
    }
    let budget =
        (MAX_LINK_WORK / (tree.links.len() + tree.people.len()).max(1)).clamp(1, MAX_SCENARIOS);
    let groups: Vec<_> = groups.into_values().collect();
    let count = groups
        .iter()
        .fold(1_usize, |value, group| value.saturating_mul(group.len()));
    if count > budget {
        return Ok(ScenarioSet {
            cases: Vec::new(),
            invalid_cases: 0,
            truncated: true,
        });
    }
    let mut cases = Vec::new();
    let mut invalid_cases = 0;
    for mut number in 0..count {
        let mut candidate = tree.clone();
        let mut assumed = Vec::new();
        for group in &groups {
            if let Some(index) = group[number % group.len()] {
                let link = &mut candidate.links[index];
                link.status = Status::Accepted;
                link.alternative.clear();
                assumed.push(link.id.clone());
            }
            number /= group.len();
        }
        if validate(&candidate).is_err() {
            invalid_cases += 1;
            continue;
        }
        let pair = Graph::from_validated(&candidate, mode)?.pair(left, right)?;
        let mut relationships: Vec<_> = pair.paths.into_iter().map(|path| path.relation).collect();
        relationships.extend(pair.primary);
        relationships.sort();
        relationships.dedup();
        if relationships.is_empty() {
            relationships.push("unknown".to_owned());
        }
        cases.push(Scenario {
            assumed,
            relationships,
            path_search_truncated: pair.truncated,
        });
    }
    if cases.is_empty() {
        return Err(invalid("No valid pedigree hypotheses"));
    }
    Ok(ScenarioSet {
        cases,
        invalid_cases,
        truncated: false,
    })
}
