use crate::edit::validate;
use crate::model::{
    date, invalid, Error, Kind, Link, Person, Provenance, Status, Tree, Union, MAX_BYTES,
    MAX_RECORDS,
};
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
use std::fmt::Write;

const MONTHS: [&str; 12] = [
    "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
];

#[derive(Debug)]
struct Line<'a> {
    number: usize,
    level: usize,
    tag: &'a str,
    value: &'a str,
    xref: Option<&'a str>,
    raw: &'a str,
}

type Record<'a> = &'a [Line<'a>];

struct Mapping {
    retained: Vec<bool>,
}

impl Mapping {
    fn new(count: usize) -> Self {
        Self {
            retained: vec![false; count],
        }
    }

    fn mark(&mut self, line: &Line<'_>) {
        self.retained[line.number] = true;
    }

    fn date(&mut self, block: Record<'_>) -> String {
        direct(block, "DATE", 2)
            .and_then(|line| {
                let date = decode_date(line.value)?;
                self.mark(line);
                Some(date)
            })
            .unwrap_or_default()
    }
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Import {
    pub tree: Tree,
    pub disputed: usize,
    pub unmapped_lines: usize,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Export {
    pub text: String,
    pub omitted: usize,
}

pub fn import(text: &str, trust_proven_single_parent: bool) -> Result<Import, Error> {
    if text.len() > MAX_BYTES / 2 {
        return Err(invalid("GEDCOM source exceeds the 2 MiB import limit"));
    }
    let lines = parse(text)?;
    let records = records(&lines);
    let header = records
        .first()
        .filter(|record| record[0].tag == "HEAD")
        .ok_or_else(|| invalid("GEDCOM needs a HEAD record"))?;
    let (gedc, version) = blocks(header, "GEDC")
        .find_map(|(line, body)| direct(body, "VERS", 2).map(|version| (line, version)))
        .ok_or_else(|| invalid("Only FamilySearch GEDCOM 7.0.x is supported"))?;
    let version_value = version.value;
    if version_value != "7.0"
        && !version_value
            .strip_prefix("7.0.")
            .is_some_and(|v| !v.is_empty() && v.bytes().all(|b| b.is_ascii_digit()))
    {
        return Err(invalid("Only FamilySearch GEDCOM 7.0.x is supported"));
    }
    let trailer = records
        .last()
        .filter(|record| record[0].tag == "TRLR" && record.len() == 1)
        .ok_or_else(|| invalid("GEDCOM needs a final TRLR record"))?;
    let mut mapping = Mapping::new(lines.len());
    for line in [&header[0], gedc, version, &trailer[0]] {
        mapping.mark(line);
    }
    let mut partner_families = BTreeSet::new();
    let mut tree = Tree::empty("Imported family".into());
    let mut refs = BTreeMap::new();
    let mut people = BTreeMap::new();
    let mut xrefs = BTreeSet::new();
    for record in &records {
        let first = &record[0];
        if first.xref.is_some_and(|key| !xrefs.insert(key)) {
            return Err(invalid("Duplicate GEDCOM cross-reference"));
        }
        if first.tag == "INDI" {
            let key = first
                .xref
                .ok_or_else(|| invalid("GEDCOM individual is missing a cross-reference"))?;
            let id = format!("g-person-{}", tree.people.len());
            mapping.mark(first);
            let mut names = blocks(record, "NAME").filter_map(|(line, _)| {
                let name = clean_name(line.value);
                if name.is_empty() {
                    return None;
                }
                mapping.mark(line);
                Some(name)
            });
            let mut person = Person {
                id: id.clone(),
                name: names
                    .next()
                    .filter(|name| !name.is_empty())
                    .unwrap_or_else(|| format!("Unnamed person {}", tree.people.len() + 1)),
                aliases: names.collect(),
                provenance: imported(key, "GEDCOM individual record"),
                ..Person::default()
            };
            if let Some((event, birth)) = blocks(record, "BIRT").next() {
                person.birth = mapping.date(birth);
                if let Some(place) = direct(birth, "PLAC", 2).filter(|line| !line.value.is_empty())
                {
                    mapping.mark(place);
                    person.place = place.value.to_owned();
                }
                if !person.birth.is_empty() || !person.place.is_empty() {
                    mapping.mark(event);
                }
            }
            if let Some((event, death)) = blocks(record, "DEAT").next() {
                person.death = mapping.date(death);
                if !person.death.is_empty() {
                    mapping.mark(event);
                }
            }
            tree.people.push(person);
            refs.insert(key, id);
            people.insert(key, *record);
        }
    }
    let mut accepted = BTreeSet::new();
    for record in records.iter().filter(|record| record[0].tag == "FAM") {
        let key = record[0]
            .xref
            .ok_or_else(|| invalid("GEDCOM family is missing a cross-reference"))?;
        let partners: Vec<_> = record
            .iter()
            .filter(|line| {
                line.level == 1 && matches!(line.tag, "HUSB" | "WIFE") && line.value != "@VOID@"
            })
            .collect();
        if partners.len() > 2 {
            return Err(invalid(
                "GEDCOM family has more than two partner references",
            ));
        }
        let unique_partners: BTreeSet<_> = partners.iter().map(|line| line.value).collect();
        if unique_partners.len() != partners.len() {
            return Err(invalid(
                "Duplicate GEDCOM partner reference within a family",
            ));
        }
        let mut children = BTreeSet::new();
        for child in record
            .iter()
            .filter(|line| line.level == 1 && line.tag == "CHIL" && line.value != "@VOID@")
        {
            if !children.insert(child.value) {
                return Err(invalid("Duplicate GEDCOM child reference within a family"));
            }
            let person = people
                .get(child.value)
                .ok_or_else(|| invalid("Unresolved GEDCOM child reference"))?;
            let associations: Vec<_> = blocks(person, "FAMC")
                .filter(|(line, _)| line.value == key)
                .collect();
            if partners.is_empty() {
                continue;
            }
            mapping.mark(child);
            mapping.mark(&record[0]);
            let fields = if let [(association, fields)] = associations.as_slice() {
                mapping.mark(association);
                fields
            } else {
                &[] as Record<'_>
            };
            let kind = match field(fields, "PEDI", 2) {
                Some("BIRTH") => Kind::Biological,
                Some("ADOPTED") => Kind::Adoptive,
                Some("FOSTER") => Kind::Foster,
                _ => Kind::Unspecified,
            };
            let explicit = field(fields, "STAT", 2);
            if kind != Kind::Unspecified {
                mapping.mark(direct(fields, "PEDI", 2).expect("mapped pedigree marker"));
            }
            if matches!(explicit, Some("PROVEN" | "CHALLENGED" | "DISPROVEN")) {
                mapping.mark(direct(fields, "STAT", 2).expect("mapped status marker"));
            }
            for partner in &partners {
                mapping.mark(partner);
                partner_families.insert((partner.value, key));
                let parent = reference(&refs, partner.value)?;
                let child_id = reference(&refs, child.value)?;
                let status = match explicit {
                    Some("DISPROVEN") => Status::Rejected,
                    Some("PROVEN")
                        if trust_proven_single_parent
                            && partners.len() == 1
                            && kind != Kind::Unspecified
                            && accepted.insert((child_id.clone(), parent.clone(), kind)) =>
                    {
                        Status::Accepted
                    }
                    _ => Status::Disputed,
                };
                tree.links.push(Link {
                    id: format!("g-link-{}", tree.links.len()),
                    child: child_id,
                    parent,
                    kind,
                    status,
                    alternative: String::new(),
                    provenance: imported(
                        key,
                        &format!(
                            "FAM child-to-family mapping. PEDI: {}. STAT: {}.",
                            field(fields, "PEDI", 2).unwrap_or("unspecified"),
                            explicit.unwrap_or("unspecified")
                        ),
                    ),
                });
            }
        }
        if let (Some((event, marriage)), [left, right]) =
            (blocks(record, "MARR").next(), partners.as_slice())
        {
            for line in [&record[0], event, left, right] {
                mapping.mark(line);
            }
            partner_families.insert((left.value, key));
            partner_families.insert((right.value, key));
            tree.unions.push(Union {
                id: format!("g-union-{}", tree.unions.len()),
                left: reference(&refs, left.value)?,
                right: reference(&refs, right.value)?,
                status: Status::Accepted,
                provenance: imported(key, "GEDCOM MARR event"),
                date: mapping.date(marriage),
            });
        }
    }
    for (person, record) in &people {
        for (line, _) in blocks(record, "FAMS") {
            if partner_families.contains(&(*person, line.value)) {
                mapping.mark(line);
            }
        }
    }
    tree.gedcom_unmapped = lines
        .iter()
        .filter(|line| !mapping.retained[line.number])
        .map(|line| line.raw.to_owned())
        .collect();
    tree.gedcom_original = Some(text.to_owned());
    validate(&tree)?;
    Ok(Import {
        disputed: tree
            .links
            .iter()
            .filter(|link| link.status == Status::Disputed)
            .count(),
        unmapped_lines: tree.gedcom_unmapped.len(),
        tree,
    })
}

pub fn export(tree: &Tree, original: bool) -> Result<Export, Error> {
    validate(tree)?;
    if original {
        let text = tree
            .gedcom_original
            .clone()
            .ok_or_else(|| invalid("This tree has no imported GEDCOM original"))?;
        return Ok(Export { text, omitted: 0 });
    }
    let refs: BTreeMap<_, _> = tree
        .people
        .iter()
        .enumerate()
        .map(|(i, person)| (person.id.as_str(), format!("@I{}@", i + 1)))
        .collect();
    let mut files: BTreeMap<&str, Vec<String>> = BTreeMap::new();
    let mut families = Vec::new();
    let mut omitted = tree.gedcom_unmapped.len() + tree.facts.len();
    for link in &tree.links {
        let pedigree = match link.kind {
            Kind::Biological => "BIRTH",
            Kind::Adoptive => "ADOPTED",
            Kind::Foster => "FOSTER",
            Kind::Unspecified => "",
            _ => {
                omitted += 1;
                continue;
            }
        };
        let marker = match link.status {
            Status::Accepted => "PROVEN",
            Status::Disputed => "CHALLENGED",
            Status::Rejected => "DISPROVEN",
        };
        let key = format!("@F{}@", families.len() + 1);
        let child = refs[link.child.as_str()].as_str();
        let parent = refs[link.parent.as_str()].as_str();
        files
            .entry(parent)
            .or_default()
            .push(format!("1 FAMS {key}"));
        let lines = files.entry(child).or_default();
        lines.push(format!("1 FAMC {key}"));
        if !pedigree.is_empty() {
            lines.push(format!("2 PEDI {pedigree}"));
        }
        lines.push(format!("2 STAT {marker}"));
        families.push(format!("0 {key} FAM\n1 HUSB {parent}\n1 CHIL {child}\n"));
    }
    for union in &tree.unions {
        if union.status != Status::Accepted {
            omitted += 1;
            continue;
        }
        let key = format!("@F{}@", families.len() + 1);
        let left = refs[union.left.as_str()].as_str();
        let right = refs[union.right.as_str()].as_str();
        files.entry(left).or_default().push(format!("1 FAMS {key}"));
        files
            .entry(right)
            .or_default()
            .push(format!("1 FAMS {key}"));
        let mut record = format!("0 {key} FAM\n1 HUSB {left}\n1 WIFE {right}\n1 MARR\n");
        if !union.date.is_empty() {
            writeln!(record, "2 DATE {}", encode_date(&union.date)).expect("format string");
        }
        families.push(record);
    }
    let mut text = "0 HEAD\n1 GEDC\n2 VERS 7.0\n1 SOUR Kinweave\n".to_owned();
    for person in &tree.people {
        let key = refs[person.id.as_str()].as_str();
        writeln!(text, "0 {key} INDI").expect("format string");
        for name in std::iter::once(&person.name).chain(&person.aliases) {
            writeln!(text, "1 NAME {}", payload(&name.replace('/', " "))).expect("format string");
        }
        if !person.birth.is_empty() || !person.place.is_empty() {
            text.push_str("1 BIRT\n");
            if !person.birth.is_empty() {
                writeln!(text, "2 DATE {}", encode_date(&person.birth)).expect("format string");
            }
            if !person.place.is_empty() {
                writeln!(text, "2 PLAC {}", payload(&person.place)).expect("format string");
            }
        }
        if !person.death.is_empty() {
            writeln!(text, "1 DEAT\n2 DATE {}", encode_date(&person.death)).expect("format string");
        }
        if let Some(lines) = files.get(key) {
            for line in lines {
                writeln!(text, "{line}").expect("format string");
            }
        }
    }
    for record in families {
        text.push_str(&record);
    }
    text.push_str("0 TRLR\n");
    Ok(Export { text, omitted })
}

fn parse(text: &str) -> Result<Vec<Line<'_>>, Error> {
    let mut previous = 0;
    let mut lines = Vec::new();
    for raw in text.strip_prefix('\u{feff}').unwrap_or(text).lines() {
        if lines.len() == MAX_RECORDS || raw.len() > 4096 {
            return Err(invalid("GEDCOM exceeds line limits"));
        }
        let line_error = || invalid("Malformed GEDCOM line");
        let (level, rest) = raw.split_once(' ').ok_or_else(line_error)?;
        let level = level
            .parse::<usize>()
            .ok()
            .filter(|value| *value <= 30 && *value <= previous + 1)
            .ok_or_else(line_error)?;
        if lines.is_empty() && level != 0 {
            return Err(line_error());
        }
        let (first, rest) = rest.split_once(' ').unwrap_or((rest, ""));
        let (xref, tag, value) = if first.starts_with('@') {
            if level != 0 || first.len() < 3 || !first.ends_with('@') {
                return Err(line_error());
            }
            let (tag, value) = rest.split_once(' ').unwrap_or((rest, ""));
            (Some(first), tag, value)
        } else {
            (None, first, rest)
        };
        if tag.is_empty()
            || !tag
                .bytes()
                .all(|b| b.is_ascii_uppercase() || b.is_ascii_digit() || b == b'_')
        {
            return Err(line_error());
        }
        lines.push(Line {
            number: lines.len(),
            level,
            tag,
            value,
            xref,
            raw,
        });
        previous = level;
    }
    Ok(lines)
}

fn records<'a>(lines: &'a [Line<'a>]) -> Vec<Record<'a>> {
    let mut starts: Vec<_> = lines
        .iter()
        .enumerate()
        .filter_map(|(i, line)| (line.level == 0).then_some(i))
        .collect();
    starts.push(lines.len());
    starts
        .windows(2)
        .map(|pair| &lines[pair[0]..pair[1]])
        .collect()
}

fn blocks<'a>(
    record: Record<'a>,
    tag: &'a str,
) -> impl Iterator<Item = (&'a Line<'a>, Record<'a>)> {
    record
        .iter()
        .enumerate()
        .filter(move |(_, line)| line.tag == tag && line.level == 1)
        .map(move |(i, line)| {
            let rest = &record[i + 1..];
            let end = rest
                .iter()
                .position(|line| line.level <= 1)
                .unwrap_or(rest.len());
            (line, &rest[..end])
        })
}

fn direct<'a>(record: Record<'a>, tag: &str, level: usize) -> Option<&'a Line<'a>> {
    record
        .iter()
        .find(|line| line.level == level && line.tag == tag)
}

fn field<'a>(record: Record<'a>, tag: &str, level: usize) -> Option<&'a str> {
    direct(record, tag, level).map(|line| line.value)
}

fn reference(refs: &BTreeMap<&str, String>, key: &str) -> Result<String, Error> {
    refs.get(key)
        .cloned()
        .ok_or_else(|| invalid("Unresolved GEDCOM individual reference"))
}

fn imported(key: &str, note: &str) -> Provenance {
    Provenance {
        source: format!("GEDCOM {key}"),
        note: note.to_owned(),
        ..Provenance::default()
    }
}

fn clean_name(value: &str) -> String {
    value
        .strip_prefix("@@")
        .map_or_else(|| value.to_owned(), |rest| format!("@{rest}"))
        .split('/')
        .flat_map(str::split_whitespace)
        .collect::<Vec<_>>()
        .join(" ")
}

fn payload(value: &str) -> String {
    let text = value.split_whitespace().collect::<Vec<_>>().join(" ");
    if text.starts_with('@') {
        format!("@{text}")
    } else {
        text
    }
}

fn decode_date(value: &str) -> Option<String> {
    let result = if let Some(range) = value.strip_prefix("BET ") {
        let (a, b) = range.split_once(" AND ")?;
        format!("{}/{}", decode_endpoint(a)?, decode_endpoint(b)?)
    } else {
        decode_endpoint(value)?
    };
    date(&result).ok()?;
    Some(result)
}

fn decode_endpoint(value: &str) -> Option<String> {
    let pieces: Vec<_> = value.split_whitespace().collect();
    let (year, month, day) = match *pieces.as_slice() {
        [year] => (year, None, None),
        [month, year] => (year, Some(month), None),
        [day, month, year] => (year, Some(month), Some(day)),
        _ => return None,
    };
    let mut output = format!("{:04}", year.parse::<u16>().ok()?);
    if let Some(month) = month {
        write!(
            output,
            "-{:02}",
            1 + MONTHS.iter().position(|name| *name == month)?
        )
        .ok()?;
    }
    if let Some(day) = day {
        write!(output, "-{:02}", day.parse::<u8>().ok()?).ok()?;
    }
    Some(output)
}

fn encode_date(value: &str) -> String {
    if let Some((a, b)) = value.split_once('/') {
        format!("BET {} AND {}", encode_endpoint(a), encode_endpoint(b))
    } else {
        encode_endpoint(value)
    }
}

fn encode_endpoint(value: &str) -> String {
    let fields: Vec<_> = value.split('-').collect();
    let month = |s: &str| MONTHS[s.parse::<usize>().expect("validated month") - 1];
    match *fields.as_slice() {
        [y, m, d] => format!("{} {} {y}", d.trim_start_matches('0'), month(m)),
        [y, m] => format!("{} {y}", month(m)),
        _ => value.to_owned(),
    }
}

#[cfg(test)]
mod family_partner_tests {
    use super::*;

    #[test]
    fn repeated_partner_reference_is_not_two_disputed_parents() {
        let header = "0 HEAD\n1 GEDC\n2 VERS 7.0\n0 @I1@ INDI\n1 NAME One\n0 @I2@ INDI\n1 NAME Two\n0 @I3@ INDI\n1 NAME Three\n0 @F1@ FAM\n";
        let duplicate = format!("{header}1 HUSB @I1@\n1 WIFE @I1@\n1 CHIL @I3@\n0 TRLR\n");
        assert!(import(&duplicate, false).is_err());
        let valid = format!("{header}1 HUSB @I1@\n1 WIFE @I2@\n1 CHIL @I3@\n0 TRLR\n");
        assert_eq!(import(&valid, false).unwrap().tree.links.len(), 2);
    }
}
