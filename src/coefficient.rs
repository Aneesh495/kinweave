use crate::graph::Graph;
use crate::model::{endpoint, invalid, Error, Mode, Tree};
use serde::Serialize;

const MAX_ANCESTORS: usize = 1_000;

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Coefficient {
    pub phi: f64,
    pub left_inbreeding: f64,
    pub right_inbreeding: f64,
    pub modeled_people: usize,
    pub unknown_parent_slots: usize,
}

pub fn kinship(tree: &Tree, left: &str, right: &str) -> Result<Coefficient, Error> {
    let graph = Graph::new(tree, Mode::Biological)?;
    projected_kinship(&graph, left, right)
}

pub(crate) fn projected_kinship(
    graph: &Graph<'_>,
    left: &str,
    right: &str,
) -> Result<Coefficient, Error> {
    let a = endpoint(&graph.ids, left)?;
    let b = endpoint(&graph.ids, right)?;
    let left_nodes = graph.ancestors(a);
    let right_nodes = graph.ancestors(b);
    let relevant: Vec<_> = graph
        .order
        .iter()
        .copied()
        .filter(|i| left_nodes[*i] || right_nodes[*i])
        .collect();
    if relevant.len() > MAX_ANCESTORS {
        return Err(invalid(
            "Kinship calculation exceeds the 1,000 ancestor limit",
        ));
    }
    let mut positions = vec![0; graph.ids.len()];
    for (position, &index) in relevant.iter().enumerate() {
        positions[index] = position;
    }
    let mut triangle = Vec::with_capacity(relevant.len() * (relevant.len() + 1) / 2);
    let mut unknown = 0;
    for (row, &person) in relevant.iter().enumerate() {
        let parents: Vec<_> = graph.parents[person]
            .iter()
            .map(|i| positions[*i])
            .collect();
        unknown += 2 - parents.len();
        for column in 0..row {
            let inherited = parents
                .iter()
                .map(|parent| lookup(&triangle, *parent, column))
                .sum::<f64>();
            triangle.push(inherited / 2.0);
        }
        let inbreeding = match parents.as_slice() {
            &[p, q] => lookup(&triangle, p, q),
            _ => 0.0,
        };
        triangle.push((1.0 + inbreeding) / 2.0);
    }
    let (a, b) = (positions[a], positions[b]);
    Ok(Coefficient {
        phi: lookup(&triangle, a, b),
        left_inbreeding: 2.0 * lookup(&triangle, a, a) - 1.0,
        right_inbreeding: 2.0 * lookup(&triangle, b, b) - 1.0,
        modeled_people: relevant.len(),
        unknown_parent_slots: unknown,
    })
}

fn lookup(table: &[f64], a: usize, b: usize) -> f64 {
    let row = a.max(b);
    table[row * (row + 1) / 2 + a.min(b)]
}
