# RadioSilence reproducibility run (Hour 118). Run from the repo root:
#   .\reproduce.ps1            run every step
#   .\reproduce.ps1 -From 12   resume at step 12 (step numbers are printed as it runs)
param([int]$From = 1)

$steps = @(
  "-I code/check_hour46.py data/census_archive.csv", "-I code/run_dev_census.py", "-I code/run_live_census.py",
  "code/archive_vs_reality.py", "code/prevalence_table.py", "code/h2_ci.py", "code/source_check.py",
  "code/make_features.py", "code/k3_h1_test.py",
  "code/fit_main_model.py", "code/fit_main_model.py secondary", "code/fit_main_model.py stage", "code/fit_main_model.py main test",
  "code/fit_fixed_effects.py", "code/loeo.py", "code/plot_loeo.py", "code/robustness.py",
  "code/survival_km.py", "code/logrank.py", "code/h5_limits.py", "code/make_figs_2_3.py",
  "code/score_test.py", "code/error_analysis.py", "code/posthoc_false_alarms.py",
  "code/make_fig4.py", "code/make_fig_h3.py", "code/make_fig6.py",
  "code/fit_vg.py", "code/vg_evaluate.py", "code/make_fig_vg.py"
)
# run_dev_census.py exits with code 2 by design when some dev comparisons are unresolved; its tables are still written.
$okCodes = @{ "-I code/run_dev_census.py" = @(0, 2) }

$t0 = Get-Date
if ($From -le 3 -and (Test-Path data\census_live.csv)) { Remove-Item data\census_live.csv }   # run_live_census.py won't overwrite it; git keeps the committed copy for comparison
for ($i = $From - 1; $i -lt $steps.Count; $i++) {
  $s = $steps[$i]
  $t = Get-Date
  Write-Host ("`n=== [{0}/{1}] python {2}" -f ($i + 1), $steps.Count, $s) -ForegroundColor Cyan
  python @($s -split " ")
  $allowed = if ($okCodes.ContainsKey($s)) { $okCodes[$s] } else { @(0) }
  if ($allowed -notcontains $LASTEXITCODE) {
    Write-Host ("FAILED at step {0}: {1} (exit code {2})" -f ($i + 1), $s, $LASTEXITCODE) -ForegroundColor Red
    Write-Host ("Fix it in your real folder, then resume here with: .\reproduce.ps1 -From {0}" -f ($i + 1))
    break
  }
  Write-Host ("    done in {0:n1} min" -f ((Get-Date) - $t).TotalMinutes)
}
Write-Host ("`nTotal: {0:n1} min" -f ((Get-Date) - $t0).TotalMinutes) -ForegroundColor Green