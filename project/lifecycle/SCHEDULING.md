# ShopFast lifecycle scheduling

## Recommended schedule

- Run a **dry-run every night**.
- Run an **execute on the first day of each month**.
- Do not run execute if the preceding dry-run is not expected or is outside the maintenance window.
- The `--as-of` value must represent the simulated/current date; it is never based on a clock-change command.

## Paths

Commands run from the root of the repository. In the examples below, replace `C:\path\to\Datera` with the folder where the repository is cloned, and `.venv` with the Python environment where `project/requirements.txt` is installed.

## Linux / macOS cron

From the repository, the equivalent schedules are:

```cron
0 2 * * * cd /chemin/du/repo && .venv/bin/python project/lifecycle/lifecycle.py --mode dry-run --as-of $(date +\%F)
0 3 1 * * cd /chemin/du/repo && .venv/bin/python project/lifecycle/lifecycle.py --mode execute --as-of $(date +\%F)
```

- `0 2 * * *`: nightly at 02:00.
- `0 3 1 * *`: first day of the month at 03:00.
- `$(date +\%F)`: passes the actual date as `YYYY-MM-DD`.
- Cron requires `\%` when escaping the percent sign in a crontab entry.

## Windows Task Scheduler

PowerShell can create a task that computes the current date dynamically:

```powershell
$repo = 'C:\path\to\Datera'
$python = "$repo\.venv\Scripts\python.exe"
$script = "$repo\project\lifecycle\lifecycle.py"

$action = New-ScheduledTaskAction `
  -Execute $python `
  -Argument "$script --mode dry-run --as-of $((Get-Date -Format yyyy-MM-dd))" `
  -WorkingDirectory $repo

$trigger = New-ScheduledTaskTrigger -Daily -At 02:00
Register-ScheduledTask `
  -TaskName 'ShopFast lifecycle dry-run' `
  -Action $action `
  -Trigger $trigger
```

`schtasks` also works, but with a fixed date, so only for a test:

```powershell
schtasks /Create /SC DAILY /ST 02:00 /TN "ShopFast lifecycle dry-run" /TR "C:\chemin\repo\.venv\Scripts\python.exe C:\chemin\repo\project\lifecycle\lifecycle.py --mode dry-run --as-of 2026-12-01"
```

For production, a fixed date must be replaced by a PowerShell wrapper that passes `Get-Date -Format yyyy-MM-dd`.

## Execute schedule (Windows)

A monthly Task Scheduler trigger can run:

```powershell
$repo = 'C:\path\to\Datera'
$python = "$repo\.venv\Scripts\python.exe"
$script = "$repo\project\lifecycle\lifecycle.py"

$action = New-ScheduledTaskAction `
  -Execute $python `
  -Argument "$script --mode execute --as-of $((Get-Date -Format yyyy-MM-dd))" `
  -WorkingDirectory $repo

$trigger = New-ScheduledTaskTrigger `
  -Weekly `
  -WeeksInterval 4 `
  -DaysOfWeek Monday `
  -At 03:00

Register-ScheduledTask `
  -TaskName 'ShopFast lifecycle execute' `
  -Action $action `
  -Trigger $trigger
```

`New-ScheduledTaskTrigger` has no monthly option, so this example runs every four weeks. To run exactly on the 1st of each month, open the task in the Task Scheduler window and set the trigger to `Monthly`, day `1`, at `03:00`.

## Idempotence

A same-day execute rerun must affect 0 additional rows. The job uses archive `NOT EXISTS` checks and deletes already removed raw/analytics rows only when they still exist. Run verification:

```powershell
$env:PGPASSWORD='shopfast_admin'
python project/lifecycle/lifecycle.py --mode execute --as-of 2029-12-01
python project/lifecycle/lifecycle.py --mode execute --as-of 2029-12-01
```

Then inspect the latest run:

```sql
SELECT rule_id, table_name, rows_candidate, rows_affected
FROM governance.lifecycle_log
WHERE run_id = (SELECT max(run_id) FROM governance.lifecycle_run)
ORDER BY log_id;
```
