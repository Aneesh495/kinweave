use kinweave::coefficient::kinship;
use kinweave::edit::{duplicates, merge, project, resolve_alternative};
use kinweave::gedcom;
use kinweave::model::{invalid, Error, Mode, Tree, MAX_BYTES};
use kinweave::scenarios::scenarios;
use serde::Deserialize;
use serde_json::{json, Value};
use std::io::{self, Read, Write};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Endpoints {
    left: String,
    right: String,
}

#[derive(Deserialize)]
#[serde(
    tag = "op",
    rename_all = "camelCase",
    rename_all_fields = "camelCase",
    deny_unknown_fields
)]
enum Request {
    Inspect {
        tree: Tree,
        #[serde(default)]
        mode: Mode,
    },
    Pair {
        tree: Tree,
        left: String,
        right: String,
        #[serde(default)]
        mode: Mode,
    },
    Batch {
        tree: Tree,
        pairs: Vec<Endpoints>,
        #[serde(default)]
        mode: Mode,
    },
    Kinship {
        tree: Tree,
        left: String,
        right: String,
    },
    Scenarios {
        tree: Tree,
        left: String,
        right: String,
        #[serde(default)]
        mode: Mode,
    },
    ResolveAlternative {
        tree: Tree,
        chosen: String,
    },
    Duplicates {
        tree: Tree,
    },
    Merge {
        tree: Tree,
        keep: String,
        retire: String,
    },
    ImportGedcom {
        text: String,
        #[serde(default)]
        trust_proven_single_parent: bool,
    },
    ExportGedcom {
        tree: Tree,
        #[serde(default)]
        original: bool,
    },
}

fn run() -> Result<Value, Error> {
    let mut input = Vec::new();
    io::stdin()
        .take((MAX_BYTES + 1) as u64)
        .read_to_end(&mut input)
        .map_err(|_| invalid("Unable to read request"))?;
    if input.len() > MAX_BYTES {
        return Err(invalid("Request exceeds the 4 MiB limit"));
    }
    let request: Request = serde_json::from_slice(&input).map_err(|error| {
        Error(format!(
            "Malformed request at line {} column {}",
            error.line(),
            error.column()
        ))
    })?;
    Ok(match request {
        Request::Inspect { tree, mode } => {
            json!({ "generations": project(&tree, mode)?.generations() })
        }
        Request::Pair {
            tree,
            left,
            right,
            mode,
        } => {
            json!(project(&tree, mode)?.pair(&left, &right)?)
        }
        Request::Batch { tree, pairs, mode } => {
            if pairs.is_empty() || pairs.len() > 32 {
                return Err(invalid("Batch needs one to 32 pairs"));
            }
            let graph = project(&tree, mode)?;
            let results: Result<Vec<_>, Error> = pairs
                .iter()
                .map(|pair| graph.pair(&pair.left, &pair.right))
                .collect();
            json!(results?)
        }
        Request::Kinship { tree, left, right } => json!(kinship(&tree, &left, &right)?),
        Request::Scenarios {
            tree,
            left,
            right,
            mode,
        } => json!(scenarios(&tree, &left, &right, mode)?),
        Request::ResolveAlternative { tree, chosen } => json!(resolve_alternative(tree, &chosen)?),
        Request::Duplicates { tree } => json!(duplicates(&tree)?),
        Request::Merge { tree, keep, retire } => json!(merge(tree, &keep, &retire)?),
        Request::ImportGedcom {
            text,
            trust_proven_single_parent,
        } => json!(gedcom::import(&text, trust_proven_single_parent)?),
        Request::ExportGedcom { tree, original } => json!(gedcom::export(&tree, original)?),
    })
}

fn main() {
    let (value, success) = match run() {
        Ok(value) => (value, true),
        Err(error) => (json!({ "error": error.0 }), false),
    };
    let mut out = io::stdout().lock();
    if serde_json::to_writer(&mut out, &value).is_err() || out.write_all(b"\n").is_err() {
        std::process::exit(1);
    }
    if !success {
        std::process::exit(2);
    }
}
