use crate::model::{endpoint, invalid, Error, Kind, Mode, Status, Tree};
use serde::Serialize;
use std::cell::RefCell;
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use std::rc::Rc;

const MAX_DEPTH: usize = 24;
const MAX_ENUMERATED: usize = 24_000;
const MAX_COMPARISONS: usize = 72_000;
const MAX_RESULTS: usize = 128;

pub struct Graph<'a> {
    pub(crate) tree: &'a Tree,
    pub(crate) ids: BTreeMap<&'a str, usize>,
    pub(crate) parents: Vec<Vec<usize>>,
    children: Vec<Vec<usize>>,
    kinds: BTreeMap<(usize, usize), BTreeSet<Kind>>,
    pub(crate) order: Vec<usize>,
    mode: Mode,
    ancestry_cache: RefCell<BTreeMap<usize, Rc<Vec<bool>>>>,
}

#[derive(Clone, Debug, Serialize, PartialEq, Eq)]
#[serde(rename_all = "camelCase")]
pub struct Path {
    pub ancestor: String,
    pub left: Vec<String>,
    pub right: Vec<String>,
    pub relation: String,
    pub degree: Option<usize>,
    pub removed: usize,
    pub shared_branch_parentage: Option<&'static str>,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Pair {
    pub left: String,
    pub right: String,
    pub mode: Mode,
    pub lcas: Vec<String>,
    pub primary: Option<String>,
    pub paths: Vec<Path>,
    pub couples: Vec<[String; 2]>,
    pub parallel_first_cousin_branches: usize,
    pub affinity: Option<String>,
    pub common_ancestors: usize,
    pub truncated: bool,
    pub disputed_ancestral_links: usize,
}

impl<'a> Graph<'a> {
    pub fn new(tree: &'a Tree, mode: Mode) -> Result<Self, Error> {
        tree.validate()?;
        Self::from_validated(tree, mode)
    }

    pub(crate) fn from_validated(tree: &'a Tree, mode: Mode) -> Result<Self, Error> {
        let ids = tree.index();
        let mut parents = vec![Vec::new(); ids.len()];
        let mut children = vec![Vec::new(); ids.len()];
        let mut kinds: BTreeMap<_, BTreeSet<_>> = BTreeMap::new();
        for link in &tree.links {
            if link.status == Status::Accepted && mode.includes(link.kind) {
                let child = ids[link.child.as_str()];
                let parent = ids[link.parent.as_str()];
                parents[child].push(parent);
                kinds.entry((child, parent)).or_default().insert(link.kind);
            }
        }
        for (child, edges) in parents.iter_mut().enumerate() {
            edges.sort_unstable_by_key(|node| tree.people[*node].id.as_str());
            edges.dedup();
            for &parent in edges.iter() {
                children[parent].push(child);
            }
        }
        let mut remaining: Vec<_> = parents.iter().map(Vec::len).collect();
        let mut queue: VecDeque<_> = ids
            .values()
            .copied()
            .filter(|i| remaining[*i] == 0)
            .collect();
        let mut order = Vec::with_capacity(ids.len());
        while let Some(person) = queue.pop_front() {
            order.push(person);
            for &child in &children[person] {
                remaining[child] -= 1;
                if remaining[child] == 0 {
                    queue.push_back(child);
                }
            }
        }
        if order.len() != ids.len() {
            return Err(invalid(match mode {
                Mode::Biological => "Accepted biological parent links contain a cycle",
                Mode::Social => "Accepted social parent links contain a cycle",
            }));
        }
        Ok(Self {
            tree,
            ids,
            parents,
            children,
            kinds,
            order,
            mode,
            ancestry_cache: RefCell::new(BTreeMap::new()),
        })
    }

    pub fn generations(&self) -> BTreeMap<&str, usize> {
        let mut depth = vec![0; self.ids.len()];
        for &node in &self.order {
            for &child in &self.children[node] {
                depth[child] = depth[child].max(depth[node] + 1);
            }
        }
        self.ids
            .iter()
            .map(|(&id, &index)| (id, depth[index]))
            .collect()
    }

    pub fn pair(&self, left: &str, right: &str) -> Result<Pair, Error> {
        let a = endpoint(&self.ids, left)?;
        let b = endpoint(&self.ids, right)?;
        let left_nodes = self.ancestors(a);
        let right_nodes = self.ancestors(b);
        let shared: Vec<_> = left_nodes
            .iter()
            .zip(right_nodes.iter())
            .map(|(x, y)| *x && *y)
            .collect();
        let lcas = self
            .ids
            .values()
            .copied()
            .filter(|i| shared[*i] && self.children[*i].iter().all(|child| !shared[*child]))
            .map(|i| self.id(i).to_owned())
            .collect();
        let disputed_ancestral_links = self
            .tree
            .links
            .iter()
            .filter(|link| {
                let child = self.ids[link.child.as_str()];
                link.status == Status::Disputed
                    && (self.mode.includes(link.kind)
                        || link.kind == crate::model::Kind::Unspecified)
                    && (left_nodes[child] || right_nodes[child])
            })
            .count();
        let mut paths = Vec::new();
        let mut truncated = false;
        if a == b {
            paths.push(self.make_path(&[a], &[a], a));
        } else if shared.iter().any(|value| *value) {
            let useful = self.can_reach_shared(&shared);
            let (left_paths, left_cut) = self.paths(a, &shared, &useful);
            let (right_paths, right_cut) = self.paths(b, &shared, &useful);
            truncated = left_cut || right_cut;
            let mut comparisons = 0;
            let mut eligible: Vec<_> = left_paths
                .keys()
                .copied()
                .filter(|id| right_paths.contains_key(id))
                .collect();
            eligible.sort_by_key(|i| self.id(*i));
            'ancestors: for ancestor in eligible {
                let left_choices = &left_paths[&ancestor];
                let right_choices = &right_paths[&ancestor];
                let flipped = left > right;
                let (outer, inner) = if flipped {
                    (right_choices, left_choices)
                } else {
                    (left_choices, right_choices)
                };
                for x in outer {
                    for y in inner {
                        comparisons += 1;
                        if comparisons > MAX_COMPARISONS || paths.len() == MAX_RESULTS {
                            truncated = true;
                            break 'ancestors;
                        }
                        if x[..x.len() - 1]
                            .iter()
                            .all(|node| !y[..y.len() - 1].contains(node))
                        {
                            let (left, right) = if flipped { (y, x) } else { (x, y) };
                            paths.push(self.make_path(left, right, ancestor));
                        }
                    }
                }
            }
        }
        paths.sort_by(|a, b| {
            let key = |path: &Path| {
                (
                    path.left.len() + path.right.len(),
                    path.left.len().max(path.right.len()),
                )
            };
            key(a)
                .cmp(&key(b))
                .then_with(|| a.ancestor.cmp(&b.ancestor))
                .then_with(|| canonical(a).cmp(&canonical(b)))
        });
        let couples = self.shared_couples(&paths);
        let parallel_first_cousin_branches = paths
            .iter()
            .filter(|path| {
                path.degree == Some(1)
                    && path.removed == 0
                    && path.shared_branch_parentage == Some("twoShared")
            })
            .map(|path| (&path.left[1], &path.right[1]))
            .collect::<BTreeSet<_>>()
            .len();
        let affinity = self.affinity(a, b);
        let primary = paths
            .first()
            .map(|path| path.relation.clone())
            .or_else(|| affinity.clone());
        Ok(Pair {
            left: left.into(),
            right: right.into(),
            mode: self.mode,
            lcas,
            primary,
            paths,
            couples,
            parallel_first_cousin_branches,
            affinity,
            common_ancestors: shared.iter().filter(|s| **s).count(),
            truncated,
            disputed_ancestral_links,
        })
    }

    pub(crate) fn ancestors(&self, start: usize) -> Rc<Vec<bool>> {
        if let Some(cached) = self.ancestry_cache.borrow().get(&start) {
            return Rc::clone(cached);
        }
        let mut seen = vec![false; self.ids.len()];
        let mut stack = vec![start];
        seen[start] = true;
        while let Some(node) = stack.pop() {
            for &parent in &self.parents[node] {
                if !seen[parent] {
                    seen[parent] = true;
                    stack.push(parent);
                }
            }
        }
        let seen = Rc::new(seen);
        let mut cache = self.ancestry_cache.borrow_mut();
        if cache.len() < 48 {
            cache.insert(start, Rc::clone(&seen));
        }
        seen
    }

    fn can_reach_shared(&self, shared: &[bool]) -> Vec<bool> {
        let mut reachable = shared.to_vec();
        for &node in &self.order {
            if reachable[node] {
                for &child in &self.children[node] {
                    reachable[child] = true;
                }
            }
        }
        reachable
    }

    fn paths(
        &self,
        start: usize,
        shared: &[bool],
        useful: &[bool],
    ) -> (BTreeMap<usize, Vec<Vec<usize>>>, bool) {
        let mut map: BTreeMap<_, Vec<_>> = BTreeMap::new();
        let mut stack = vec![vec![start]];
        let mut truncated = false;
        let mut work = 0;
        while let Some(path) = stack.pop() {
            work += 1;
            if work > MAX_ENUMERATED {
                truncated = true;
                break;
            }
            let node = path[path.len() - 1];
            for &parent in self.parents[node].iter().rev().filter(|p| useful[**p]) {
                if path.len() > MAX_DEPTH || stack.len() + work >= MAX_ENUMERATED {
                    truncated = true;
                    break;
                }
                let mut extended = path.clone();
                extended.push(parent);
                stack.push(extended);
            }
            if shared[node] {
                map.entry(node).or_default().push(path);
            }
        }
        (map, truncated)
    }

    fn make_path(&self, left: &[usize], right: &[usize], ancestor: usize) -> Path {
        let a = left.len() - 1;
        let b = right.len() - 1;
        let parentage = if a > 0 && b > 0 {
            let x = &self.parents[left[a - 1]];
            let y = &self.parents[right[b - 1]];
            let shared = x.iter().filter(|p| y.contains(p)).count();
            Some(match (shared, x.len(), y.len()) {
                (2, 2, 2) => "twoShared",
                (1, 2, 2) => "oneOfTwoShared",
                _ => "unresolved",
            })
        } else {
            None
        };
        let (degree, removed) = if a >= 2 && b >= 2 {
            (Some(a.min(b) - 1), a.abs_diff(b))
        } else {
            (None, 0)
        };
        let prefix = if parentage == Some("oneOfTwoShared") && self.mode == Mode::Biological {
            "half "
        } else {
            ""
        };
        let relation = match (a, b) {
            (0, 0) => "self".into(),
            (0, 1) => self.direct_name(right[0], left[0], "parent"),
            (1, 0) => self.direct_name(left[0], right[0], "child"),
            (0, n) => generation(n, "parent"),
            (n, 0) => generation(n, "child"),
            (1, 1) if parentage == Some("twoShared") && self.mode == Mode::Biological => {
                "full sibling".into()
            }
            (1, 1) => format!("{prefix}sibling"),
            (1, n) => collateral(n, prefix, "aunt or uncle"),
            (n, 1) => collateral(n, prefix, "nibling"),
            _ => {
                let first = format!(
                    "{prefix}{} cousin",
                    ordinal(degree.expect("collateral depth"))
                );
                if removed == 0 {
                    first
                } else {
                    format!("{first}, {removed} removed")
                }
            }
        };
        Path {
            ancestor: self.id(ancestor).into(),
            left: left.iter().map(|i| self.id(*i).into()).collect(),
            right: right.iter().map(|i| self.id(*i).into()).collect(),
            relation,
            degree,
            removed,
            shared_branch_parentage: parentage,
        }
    }

    fn direct_name(&self, child: usize, parent: usize, label: &str) -> String {
        let evidence = &self.kinds[&(child, parent)];
        if evidence.contains(&Kind::Biological) || evidence.len() != 1 {
            return label.to_owned();
        }
        match evidence.first() {
            Some(Kind::Adoptive) => format!("adoptive {label}"),
            Some(Kind::Legal) => format!("legal {label}"),
            Some(Kind::Step) => format!("step-{label}"),
            Some(Kind::Foster) => format!("foster {label}"),
            _ => label.to_owned(),
        }
    }

    fn affinity(&self, a: usize, b: usize) -> Option<String> {
        if a == b {
            return None;
        }
        let mut spouses = BTreeSet::new();
        for union in self
            .tree
            .unions
            .iter()
            .filter(|union| union.status == Status::Accepted)
        {
            let x = self.ids[union.left.as_str()];
            let y = self.ids[union.right.as_str()];
            spouses.insert((x, y));
            spouses.insert((y, x));
        }
        if spouses.contains(&(a, b)) {
            return Some("spouse or recorded partner".into());
        }
        if self.mode == Mode::Social {
            if self.parents[b].iter().any(|p| spouses.contains(&(a, *p))) {
                return Some("partner of a parent (inferred step relation)".into());
            }
            if self.parents[a].iter().any(|p| spouses.contains(&(b, *p))) {
                return Some("partner's child (inferred step relation)".into());
            }
            if self.parents.iter().enumerate().any(|(p, parents)| {
                (spouses.contains(&(a, p)) && parents.contains(&b))
                    || (spouses.contains(&(b, p)) && parents.contains(&a))
                    || (parents.contains(&a) && spouses.contains(&(p, b)))
                    || (parents.contains(&b) && spouses.contains(&(p, a)))
            }) {
                return Some("parent or child in-law".into());
            }
        }
        None
    }

    fn shared_couples(&self, paths: &[Path]) -> Vec<[String; 2]> {
        let pairs: BTreeSet<_> = paths
            .iter()
            .filter(|path| path.shared_branch_parentage == Some("twoShared"))
            .filter_map(|path| {
                let parent_set = &self.parents[self.ids[path.left[path.left.len() - 2].as_str()]];
                let mut pair = [
                    self.id(parent_set[0]).to_owned(),
                    self.id(parent_set[1]).to_owned(),
                ];
                pair.sort();
                let both_displayed = pair.iter().all(|ancestor| {
                    paths.iter().any(|other| {
                        other.ancestor == *ancestor
                            && other.left.split_last().map(|(_, branch)| branch)
                                == path.left.split_last().map(|(_, branch)| branch)
                            && other.right.split_last().map(|(_, branch)| branch)
                                == path.right.split_last().map(|(_, branch)| branch)
                    })
                });
                both_displayed.then_some(pair)
            })
            .collect();
        pairs.into_iter().collect()
    }

    fn id(&self, index: usize) -> &str {
        &self.tree.people[index].id
    }
}

fn canonical(path: &Path) -> (&[String], &[String]) {
    let left = path.left.as_slice();
    let right = path.right.as_slice();
    (left.min(right), left.max(right))
}

fn ordinal(n: usize) -> String {
    let suffix = if (11..=13).contains(&(n % 100)) {
        "th"
    } else {
        match n % 10 {
            1 => "st",
            2 => "nd",
            3 => "rd",
            _ => "th",
        }
    };
    format!("{n}{suffix}")
}

fn generation(depth: usize, name: &str) -> String {
    match depth {
        1 => name.to_owned(),
        2 => format!("grand{name}"),
        n => format!("{}{name}", "great-".repeat(n - 2) + "grand"),
    }
}

fn collateral(other_depth: usize, prefix: &str, name: &str) -> String {
    format!(
        "{prefix}{}{name}",
        "great-".repeat(other_depth.saturating_sub(2))
    )
}
