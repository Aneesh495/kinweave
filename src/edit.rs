use crate::graph::Graph;
use crate::model::{endpoint, invalid, Error, Kind, Mode, Status, Tree};
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Duplicate {
    left: String,
    right: String,
    name_match: bool,
    same_birth_text: bool,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Merge {
    tree: Tree,
    moved: usize,
    retired_duplicate_records: usize,
}

pub fn project(tree: &Tree, mode: Mode) -> Result<Graph<'_>, Error> {
    tree.validate()?;
    let biological = Graph::from_validated(tree, Mode::Biological)?;
    let social = Graph::from_validated(tree, Mode::Social)?;
    Ok(match mode {
        Mode::Biological => biological,
        Mode::Social => social,
    })
}

pub fn validate(tree: &Tree) -> Result<(), Error> {
    project(tree, Mode::Biological).map(|_| ())
}

pub fn duplicates(tree: &Tree) -> Result<Vec<Duplicate>, Error> {
    tree.validate()?;
    let mut by_name: BTreeMap<String, BTreeSet<usize>> = BTreeMap::new();
    for (index, person) in tree.people.iter().enumerate() {
        for name in std::iter::once(&person.name).chain(&person.aliases) {
            let normalized: String = name
                .chars()
                .filter(|c| c.is_alphanumeric())
                .flat_map(char::to_lowercase)
                .collect();
            if normalized.len() >= 3 {
                by_name.entry(normalized).or_default().insert(index);
            }
        }
    }
    let mut pairs = BTreeSet::new();
    'groups: for indexes in by_name.values() {
        for (position, &left) in indexes.iter().enumerate() {
            for &right in indexes.iter().skip(position + 1) {
                pairs.insert((left, right));
                if pairs.len() == 100 {
                    break 'groups;
                }
            }
        }
    }
    Ok(pairs
        .into_iter()
        .map(|(left, right)| {
            let a = &tree.people[left];
            let b = &tree.people[right];
            Duplicate {
                left: a.id.clone(),
                right: b.id.clone(),
                name_match: true,
                same_birth_text: !a.birth.is_empty() && a.birth == b.birth,
            }
        })
        .collect())
}

pub fn resolve_alternative(mut tree: Tree, chosen: &str) -> Result<Tree, Error> {
    validate(&tree)?;
    let selected = tree
        .links
        .iter()
        .find(|link| link.id == chosen)
        .filter(|link| link.status == Status::Disputed && !link.alternative.is_empty())
        .ok_or_else(|| invalid("Select a disputed claim in a parent alternative group"))?;
    if selected.kind == Kind::Unspecified {
        return Err(invalid(
            "Specify the parentage type before resolving this claim",
        ));
    }
    let group = selected.alternative.clone();
    for link in &mut tree.links {
        if link.alternative != group || link.status != Status::Disputed {
            continue;
        }
        if link.id == chosen {
            link.status = Status::Accepted;
            link.alternative.clear();
        } else {
            link.status = Status::Rejected;
        }
    }
    validate(&tree)?;
    Ok(tree)
}

pub fn merge(mut tree: Tree, keep: &str, retire: &str) -> Result<Merge, Error> {
    validate(&tree)?;
    if keep == retire {
        return Err(invalid("Choose two distinct people to merge"));
    }
    let ids = tree.index();
    let kept = endpoint(&ids, keep)?;
    let retired = endpoint(&ids, retire)?;
    let other = tree.people[retired].clone();
    let person = &mut tree.people[kept];
    for (value, additional) in [
        (&mut person.birth, other.birth),
        (&mut person.death, other.death),
        (&mut person.place, other.place),
    ] {
        if value.is_empty() {
            *value = additional;
        } else if !additional.is_empty() && *value != additional {
            return Err(invalid(
                "Resolve conflicting birth, death or place fields before merging",
            ));
        }
    }
    person.aliases.extend(other.aliases);
    person.aliases.push(other.name.clone());
    person.aliases.retain(|alias| alias != &person.name);
    person.aliases.sort();
    person.aliases.dedup();
    tree.people.remove(retired);
    if !other.provenance.source.is_empty() || !other.provenance.note.is_empty() {
        let mut used: BTreeSet<_> = tree.people.iter().map(|p| p.id.as_str()).collect();
        used.extend(tree.links.iter().map(|p| p.id.as_str()));
        used.extend(tree.unions.iter().map(|p| p.id.as_str()));
        used.extend(tree.facts.iter().map(|p| p.id.as_str()));
        let id = (0..=used.len())
            .map(|i| format!("merged-fact-{i}"))
            .find(|id| !used.contains(id.as_str()))
            .expect("unused key");
        tree.facts.push(crate::model::Fact {
            id,
            person: keep.to_owned(),
            label: "Merged person record".into(),
            value: other.name,
            date: String::new(),
            status: Status::Accepted,
            provenance: other.provenance,
        });
    }
    let mut moved = 0;
    let replace = |id: &mut String, moved: &mut usize| {
        if id == retire {
            *id = keep.to_owned();
            *moved += 1;
        }
    };
    let mut retired_duplicate_records = 0;
    let mut links = BTreeSet::new();
    for link in &mut tree.links {
        replace(&mut link.child, &mut moved);
        replace(&mut link.parent, &mut moved);
        if link.child == link.parent && link.status != Status::Rejected {
            return Err(invalid("Merge would create a self-parent link"));
        }
        if link.status == Status::Accepted
            && !links.insert((link.child.clone(), link.parent.clone(), link.kind))
        {
            link.status = Status::Rejected;
            retired_duplicate_records += 1;
        }
    }
    let mut couples = BTreeSet::new();
    for union in &mut tree.unions {
        replace(&mut union.left, &mut moved);
        replace(&mut union.right, &mut moved);
        if union.left == union.right && union.status != Status::Rejected {
            return Err(invalid("Merge would create a self-union"));
        }
        if union.status == Status::Accepted
            && !couples.insert((
                union.left.as_str().min(union.right.as_str()).to_owned(),
                union.left.as_str().max(union.right.as_str()).to_owned(),
            ))
        {
            union.status = Status::Rejected;
            retired_duplicate_records += 1;
        }
    }
    for fact in &mut tree.facts {
        replace(&mut fact.person, &mut moved);
    }
    validate(&tree)?;
    Ok(Merge {
        tree,
        moved,
        retired_duplicate_records,
    })
}
