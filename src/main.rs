use kinweave::coefficient::kinship;
use kinweave::edit::{duplicates, merge, validate};
use kinweave::gedcom;
use kinweave::graph::Graph;
use kinweave::model::{invalid, Error, Mode, Tree, MAX_BYTES};
use kinweave::scenarios::scenarios;
use serde::Deserialize;
use serde_json::{json, Value};
use std::io::{self, Read, Write};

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
            validate(&tree)?;
            json!({ "generations": Graph::new(&tree, mode)?.generations() })
        }
        Request::Pair {
            tree,
            left,
            right,
            mode,
        } => {
            validate(&tree)?;
            json!(Graph::new(&tree, mode)?.pair(&left, &right)?)
        }
        Request::Kinship { tree, left, right } => json!(kinship(&tree, &left, &right)?),
        Request::Scenarios {
            tree,
            left,
            right,
            mode,
        } => json!(scenarios(&tree, &left, &right, mode)?),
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
