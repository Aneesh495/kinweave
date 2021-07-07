use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet};
use std::fmt;

pub const MAX_RECORDS: usize = 20_000;
pub const MAX_BYTES: usize = 4 * 1024 * 1024;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Error(pub String);

impl fmt::Display for Error {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter.write_str(&self.0)
    }
}

impl std::error::Error for Error {}

pub fn invalid(message: &str) -> Error {
    Error(message.to_owned())
}

#[derive(Clone, Copy, Debug, Deserialize, Serialize, PartialEq, Eq, PartialOrd, Ord)]
#[serde(rename_all = "camelCase")]
pub enum Kind {
    Biological,
    Adoptive,
    Legal,
    Foster,
    Step,
    Unspecified,
}

#[derive(Clone, Copy, Debug, Default, Deserialize, Serialize, PartialEq, Eq)]
#[serde(rename_all = "camelCase")]
pub enum Status {
    #[default]
    Accepted,
    Disputed,
    Rejected,
}

#[derive(Clone, Copy, Debug, Default, Deserialize, Serialize, PartialEq, Eq)]
#[serde(rename_all = "camelCase")]
pub enum Visibility {
    #[default]
    Private,
    Demo,
}

#[derive(Clone, Copy, Debug, Default, Deserialize, Serialize, PartialEq, Eq)]
#[serde(rename_all = "camelCase")]
pub enum Consent {
    #[default]
    Unrecorded,
    PermissionRecorded,
    Synthetic,
}

#[derive(Clone, Copy, Debug, Default, Deserialize, Serialize, PartialEq, Eq)]
#[serde(rename_all = "camelCase")]
pub enum Mode {
    #[default]
    Biological,
    Social,
}

impl Mode {
    pub fn includes(self, kind: Kind) -> bool {
        match self {
            Self::Biological => kind == Kind::Biological,
            Self::Social => !matches!(kind, Kind::Unspecified),
        }
    }
}

#[derive(Clone, Debug, Default, Deserialize, Serialize, PartialEq, Eq)]
#[serde(default, rename_all = "camelCase", deny_unknown_fields)]
pub struct Provenance {
    pub source: String,
    pub note: String,
    pub consent: Consent,
    pub visibility: Visibility,
}

#[derive(Clone, Debug, Default, Deserialize, Serialize, PartialEq, Eq)]
#[serde(default, rename_all = "camelCase", deny_unknown_fields)]
pub struct Person {
    pub id: String,
    pub name: String,
    pub aliases: Vec<String>,
    pub birth: String,
    pub death: String,
    pub place: String,
    pub provenance: Provenance,
}

#[derive(Clone, Debug, Deserialize, Serialize, PartialEq, Eq)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Link {
    pub id: String,
    pub child: String,
    pub parent: String,
    pub kind: Kind,
    #[serde(default)]
    pub status: Status,
    #[serde(default)]
    pub alternative: String,
    #[serde(default)]
    pub provenance: Provenance,
}

#[derive(Clone, Debug, Deserialize, Serialize, PartialEq, Eq)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Union {
    pub id: String,
    pub left: String,
    pub right: String,
    #[serde(default)]
    pub date: String,
    #[serde(default)]
    pub status: Status,
    #[serde(default)]
    pub provenance: Provenance,
}

#[derive(Clone, Debug, Deserialize, Serialize, PartialEq, Eq)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Fact {
    pub id: String,
    pub person: String,
    pub label: String,
    pub value: String,
    #[serde(default)]
    pub date: String,
    #[serde(default)]
    pub status: Status,
    #[serde(default)]
    pub provenance: Provenance,
}

#[derive(Clone, Debug, Deserialize, Serialize, PartialEq, Eq)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Tree {
    pub schema: u32,
    pub title: String,
    pub people: Vec<Person>,
    #[serde(default)]
    pub links: Vec<Link>,
    #[serde(default)]
    pub unions: Vec<Union>,
    #[serde(default)]
    pub facts: Vec<Fact>,
    #[serde(default)]
    pub gedcom_original: Option<String>,
    #[serde(default)]
    pub gedcom_unmapped: Vec<String>,
}

impl Tree {
    pub fn empty(title: String) -> Self {
        Self {
            schema: 1,
            title,
            people: Vec::new(),
            links: Vec::new(),
            unions: Vec::new(),
            facts: Vec::new(),
            gedcom_original: None,
            gedcom_unmapped: Vec::new(),
        }
    }

    pub fn index(&self) -> BTreeMap<&str, usize> {
        self.people
            .iter()
            .enumerate()
            .map(|(index, person)| (person.id.as_str(), index))
            .collect()
    }

    pub fn validate(&self) -> Result<(), Error> {
        if self.schema != 1 {
            return Err(invalid("Unsupported tree schema"));
        }
        if self.people.len() + self.links.len() + self.unions.len() + self.facts.len() > MAX_RECORDS
        {
            return Err(invalid("Tree exceeds the 20,000 record limit"));
        }
        plain(&self.title, 160)?;
        if self
            .gedcom_original
            .as_ref()
            .is_some_and(|s| s.len() > MAX_BYTES / 2)
            || self.gedcom_unmapped.len() > MAX_RECORDS
        {
            return Err(invalid("Imported records exceed preservation limits"));
        }
        let mut seen = BTreeSet::new();
        for person in &self.people {
            unique(&mut seen, &person.id)?;
            plain(&person.name, 160)?;
            if person.name.trim().is_empty() {
                return Err(invalid("Each person needs a display name"));
            }
            if person.aliases.len() > 40 {
                return Err(invalid("Too many aliases on one person"));
            }
            for alias in &person.aliases {
                plain(alias, 160)?;
            }
            plain(&person.place, 200)?;
            if let (Some(birth), Some(death)) = (date(&person.birth)?, date(&person.death)?) {
                if birth.0 > death.1 {
                    return Err(invalid("A birth interval is after the death interval"));
                }
            }
            provenance(&person.provenance)?;
        }
        let index = self.index();
        let mut edges = BTreeSet::new();
        let mut genetic_count = vec![0; self.people.len()];
        let mut alternatives = BTreeMap::new();
        for link in &self.links {
            unique(&mut seen, &link.id)?;
            let child = endpoint(&index, &link.child)?;
            let parent = endpoint(&index, &link.parent)?;
            if child == parent && link.status != Status::Rejected {
                return Err(invalid(
                    "A parent link cannot refer to the same person twice",
                ));
            }
            provenance(&link.provenance)?;
            plain(&link.alternative, 100)?;
            if !link.alternative.is_empty() && link.status == Status::Accepted {
                return Err(invalid(
                    "Accept a parent alternative by clearing its hypothesis group",
                ));
            }
            if !link.alternative.is_empty() {
                let group_child = alternatives
                    .entry(link.alternative.as_str())
                    .or_insert(child);
                if *group_child != child {
                    return Err(invalid("A parent hypothesis group must refer to one child"));
                }
            }
            if link.status != Status::Accepted {
                continue;
            }
            if !edges.insert((child, parent, link.kind)) {
                return Err(invalid("Duplicate accepted parent record"));
            }
            if matches!(link.kind, Kind::Biological | Kind::Legal | Kind::Adoptive) {
                let child_birth = date(&self.people[child].birth)?;
                let parent_birth = date(&self.people[parent].birth)?;
                if let (Some(a), Some(b)) = (parent_birth, child_birth) {
                    if a.0 >= b.1 {
                        return Err(invalid("An accepted parent cannot be born after the child"));
                    }
                }
            }
            if link.kind == Kind::Biological {
                genetic_count[child] += 1;
                if genetic_count[child] > 2 {
                    return Err(invalid(
                        "A person may have at most two accepted biological parents",
                    ));
                }
            }
        }
        let mut couples = BTreeSet::new();
        for union in &self.unions {
            unique(&mut seen, &union.id)?;
            let left = endpoint(&index, &union.left)?;
            let right = endpoint(&index, &union.right)?;
            if left == right && union.status != Status::Rejected {
                return Err(invalid("A union must join two different people"));
            }
            date(&union.date)?;
            provenance(&union.provenance)?;
            if union.status == Status::Accepted
                && !couples.insert((left.min(right), left.max(right)))
            {
                return Err(invalid("Duplicate accepted union"));
            }
        }
        for fact in &self.facts {
            unique(&mut seen, &fact.id)?;
            endpoint(&index, &fact.person)?;
            date(&fact.date)?;
            plain(&fact.label, 100)?;
            plain(&fact.value, 4000)?;
            provenance(&fact.provenance)?;
        }
        Ok(())
    }
}

fn plain(value: &str, max: usize) -> Result<(), Error> {
    if value.len() > max
        || value
            .chars()
            .any(|c| c.is_control() && c != '\n' && c != '\t')
    {
        return Err(invalid(
            "A text field exceeds its size or contains a control character",
        ));
    }
    Ok(())
}

fn provenance(value: &Provenance) -> Result<(), Error> {
    if value.visibility == Visibility::Demo && value.consent != Consent::Synthetic {
        return Err(invalid(
            "The demo visibility is reserved for synthetic records",
        ));
    }
    plain(&value.source, 200)?;
    plain(&value.note, 4000)
}

fn unique<'a>(seen: &mut BTreeSet<&'a str>, id: &'a str) -> Result<(), Error> {
    if id.is_empty()
        || id.len() > 80
        || !id
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"_.:-".contains(&b))
    {
        return Err(invalid("Invalid record ID"));
    }
    if !seen.insert(id) {
        return Err(invalid("Duplicate record ID"));
    }
    Ok(())
}

pub fn endpoint(index: &BTreeMap<&str, usize>, id: &str) -> Result<usize, Error> {
    index
        .get(id)
        .copied()
        .ok_or_else(|| invalid("Unknown person reference"))
}

#[derive(Clone, Copy, PartialOrd, Ord, PartialEq, Eq)]
pub struct Day(u16, u8, u8);

pub type DateInterval = (Day, Day);

pub fn date(value: &str) -> Result<Option<DateInterval>, Error> {
    if value.is_empty() {
        return Ok(None);
    }
    if let Some((first, last)) = value.split_once('/') {
        let a = date_endpoint(first)?.0;
        let b = date_endpoint(last)?.1;
        if a > b {
            return Err(invalid("Partial date range is reversed"));
        }
        return Ok(Some((a, b)));
    }
    date_endpoint(value).map(Some)
}

fn date_endpoint(value: &str) -> Result<DateInterval, Error> {
    if ![4, 7, 10].contains(&value.len()) {
        return Err(invalid(
            "Use YYYY, YYYY-MM, YYYY-MM-DD or a slash-separated range",
        ));
    }
    let mut parts = value.split('-');
    let error = || invalid("Invalid partial calendar date");
    let year = parts
        .next()
        .filter(|s| s.len() == 4)
        .and_then(|s| digits::<u16>(s))
        .ok_or_else(error)?;
    if year == 0 {
        return Err(error());
    }
    let Some(month) = parts.next() else {
        return Ok((Day(year, 1, 1), Day(year, 12, 31)));
    };
    let month = (month.len() == 2)
        .then(|| digits::<u8>(month))
        .flatten()
        .filter(|m| (1..=12).contains(m))
        .ok_or_else(error)?;
    let max_day = match month {
        2 if year % 4 == 0 && (year % 100 != 0 || year % 400 == 0) => 29,
        2 => 28,
        4 | 6 | 9 | 11 => 30,
        _ => 31,
    };
    if let Some(day) = parts.next() {
        let day = (day.len() == 2)
            .then(|| digits::<u8>(day))
            .flatten()
            .filter(|d| (1..=max_day).contains(d))
            .ok_or_else(error)?;
        if parts.next().is_some() {
            return Err(error());
        }
        return Ok((Day(year, month, day), Day(year, month, day)));
    }
    Ok((Day(year, month, 1), Day(year, month, max_day)))
}

fn digits<T: std::str::FromStr>(text: &str) -> Option<T> {
    text.bytes()
        .all(|b| b.is_ascii_digit())
        .then(|| text.parse().ok())
        .flatten()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn checks_partial_gregorian_dates() {
        for valid in ["", "2024", "2024-02", "2024-02-29", "2020-12/2021"] {
            assert!(date(valid).is_ok(), "{valid}");
        }
        for invalid in [
            "0000",
            "1900-02-29",
            "2024-04-31",
            "2024-00",
            "2020/2019",
            "2024-02-01-",
        ] {
            assert!(date(invalid).is_err(), "{invalid}");
        }
    }
}
