from pathlib import Path

def replace_once(path, old, new):
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"{path}: expected one occurrence, found {n}: {old[:100]!r}")
    p.write_text(s.replace(old, new, 1), encoding="utf-8")

# Retain PR #646's new prewarm command while carrying forward PR #572's
# --save-cache option and its explicit clap conflicts.
replace_once(
    "apps/larp/src/main.rs",
    """        jobs: Option<usize>,
    },
    /// Pre-compile cached shaders and listed D3D12 pipelines headlessly before launching the game.""",
    """        jobs: Option<usize>,
        /// Save translated DXIL shaders in the runtime shader cache.
        #[arg(long, conflicts_with_all = ["validate", "pipelines", "list"])]
        save_cache: bool,
    },
    /// Pre-compile cached shaders and listed D3D12 pipelines headlessly before launching the game."""
)
replace_once(
    "apps/larp/src/main.rs",
    """            list,
            jobs,
        } => {""",
    """            list,
            jobs,
            save_cache,
        } => {"""
)
replace_once(
    "apps/larp/src/main.rs",
    "translate::run(paths, validate, pipelines, list, jobs)",
    "translate::run(paths, validate, pipelines, list, jobs, save_cache)"
)
# The AMD v1.1.6 baseline deliberately keeps the Agility SDK version fixed.
# The newer main branch's dynamic agility::choose() call has no implementation
# in the AMD baseline module, so retain the AMD startup path.
replace_once(
    "apps/larp/src/main.rs",
    "    agility::choose();\n",
    ""
)

# Keep both PRs' CLI tests in the existing #646 test module.
test = """
    #[test]
    fn translate_save_cache_conflicts_with_report_flags() {
        assert!(Cli::try_parse_from(["larp", "translate", "--save-cache", "foo"]).is_ok());
        assert!(
            Cli::try_parse_from(["larp", "translate", "--save-cache", "--jobs", "4", "foo"]).is_ok()
        );
        for flag in ["--validate", "--pipelines", "--list"] {
            assert!(
                Cli::try_parse_from(["larp", "translate", "--save-cache", flag, "foo"]).is_err(),
                "--save-cache must conflict with {flag}"
            );
        }
    }
"""
p = Path("apps/larp/src/main.rs")
s = p.read_text(encoding="utf-8")
pos = s.rfind("\n}")
if pos < 0 or "#[cfg(test)]" not in s[pos-1000:]:
    raise SystemExit("apps/larp/src/main.rs: could not locate the #646 test module closing brace")
s = s[:pos] + test + s[pos:]
p.write_text(s, encoding="utf-8")

# Keep #646's headless-host export and #572's offline shader-cache API.
with Path("crates/larp-gpu/src/lib.rs").open("a", encoding="utf-8") as p:
    p.write("""
/// Probes the host GPU descriptor heap limit and wave size so offline
/// pre-warming produces the exact same cache keys as `larp run`.
pub fn probe_shader_cache_host() {
    descriptor::host::probe_view_limit();
}

/// Translates `container` into the configured shader cache if not already cached.
pub fn warm_shader(container: &[u8]) -> Result<(), String> {
    shader_cache::host_shader(container).map(|_| ())
}

/// Shaders found in the cache and translated since the start.
pub fn shader_cache_counts() -> (u64, u64) {
    shader_cache::counts()
}
""")

# Merge #572's opt-in multi-drop budget into #646's hot-pipeline prewarm implementation.
replace_once(
    "crates/larp-gpu/src/pipeline/make.rs",
    """        if !p.lasting()
            && !p.dropped_once.load(Ordering::Relaxed)
            && let Some(budget) = pipeline_wait_budget()
        {
            wait_budgeted(p, frame, budget);
            if p.made.get().is_none() {
                // This pipeline has now lost a draw to the budget once;
                // the next ask waits in full (below), so an unknown
                // one-time draw can only be lost once, never forever.
                p.dropped_once.store(true, Ordering::Relaxed);
            }""",
    """        let allow_budget =
            !p.lasting() && (pipeline_wait_multi_drop() || !p.dropped_once.load(Ordering::Relaxed));
        if allow_budget && let Some(budget) = pipeline_wait_budget() {
            wait_budgeted(p, frame, budget);
            if p.made.get().is_none() && !pipeline_wait_multi_drop() {
                // This pipeline has now lost a draw to the budget once;
                // the next ask waits in full (below), so an unknown
                // one-time draw can only be lost once, never forever.
                p.dropped_once.store(true, Ordering::Relaxed);
            }"""
)
helper = """/// Whether repeated per-frame budget drops are allowed for non-lasting pipelines.
fn pipeline_wait_multi_drop() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    *ON.get_or_init(|| {
        let on = parse_multi_drop(std::env::var("LARP_PIPELINE_WAIT_MULTI_DROP").ok().as_deref());
        if on {
            tracing::info!(
                "pipelines: non-lasting graphics pipelines keep per-frame wait budget across frames (LARP_PIPELINE_WAIT_MULTI_DROP=1)"
            );
        }
        on
    })
}

fn parse_multi_drop(raw: Option<&str>) -> bool {
    raw.is_some_and(|v| matches!(v.trim().to_ascii_lowercase().as_str(), "1" | "true" | "on"))
}

"""
replace_once(
    "crates/larp-gpu/src/pipeline/make.rs",
    "/// Whether a draw or dispatch whose pipeline is being made waits for it,",
    helper + "/// Whether a draw or dispatch whose pipeline is being made waits for it,"
)
multi_test = """
    #[test]
    fn parse_multi_drop_handles_opt_in_values() {
        assert!(!parse_multi_drop(None));
        assert!(!parse_multi_drop(Some("")));
        assert!(!parse_multi_drop(Some("0")));
        assert!(!parse_multi_drop(Some("false")));
        assert!(parse_multi_drop(Some("1")));
        assert!(parse_multi_drop(Some(" true ")));
        assert!(parse_multi_drop(Some("ON")));
    }

"""
replace_once(
    "crates/larp-gpu/src/pipeline/make.rs",
    "    #[test]\n    fn parse_hot_max_handles_defaults_keywords_numbers_and_invalid_inputs() {",
    multi_test + "    #[test]\n    fn parse_hot_max_handles_defaults_keywords_numbers_and_invalid_inputs() {"
)
